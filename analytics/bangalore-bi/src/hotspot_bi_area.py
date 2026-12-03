"""
BI area and nearby BIs at every eBird hotspot.

Definition used (professor's): a BI is a connected group of green pixels (NDVI >= 0.4, 8-connectivity).
A BI can be ANY size here -- no 0.5-acre / 4-acre limits.

For every hotspot lat/long this script reports:
  Inside BI           the hotspot point lies on a green pixel -> area, center lat/lon, and 10 boundary points of THAT BI
  Nearest BI          the point is not green (e.g. on water, a road or a building); the nearest BI
                      within SEARCH_RADIUS_M is reported with distance, center lat/lon, and 10 boundary points
  No BI nearby        no green pixel within SEARCH_RADIUS_M
  Outside raster      the hotspot is outside the NDVI raster, so nothing can be said

For EVERY hotspot inside the raster, it ALSO identifies all nearby BIs within SEARCH_RADIUS_M (default 500 m),
including their distance, area, central lat/lon, and 10 boundary (lat, lon) points.

Two versions of the BI are computed, because plain connectivity merges green patches that are only
joined by a thin strip (the known limitation):
  plain        exactly the professor's definition
  bridge-fix   thin 1-pixel bridges removed first (erosion + dilation, 1 iteration)

Run:
  python hotspot_bi_area.py
  python hotspot_bi_area.py --hotspot "Ferns Residency"
  python hotspot_bi_area.py --lat 13.057896 --lon 77.639652
"""
import argparse
import os
import numpy as np
import pandas as pd
import rasterio
from affine import Affine
from pyproj import Transformer
from rasterio.features import shapes
from rasterio.warp import calculate_default_transform, reproject, Resampling
from scipy import ndimage
from shapely.geometry import shape
from shapely.ops import unary_union

from detect_bis import (BOUNDARY_POINT_COLS, bi_boundary_coords, boundary_point_dict,
                        format_boundary_points)

NDVI_TIF       = "Bangalore_NDVI.tif"
HOTSPOT_XLSX   = "Bengaluru_Hotspot_Annual_Summary_2026.xlsx"
HOTSPOT_SHEET  = "Annual Summary"
OUT_XLSX       = "Bengaluru_Hotspot_BI_Area_2026.xlsx"
OUT_CSV        = "Bengaluru_Hotspot_BI_Area_2026.csv"
OUT_NEARBY_CSV = "Bengaluru_Hotspot_Nearby_BIs_2026.csv"
NDVI_THRESHOLD = 0.4
SEARCH_RADIUS_M = 500          # how far to look for nearby BIs around each hotspot
UTM_CRS        = "EPSG:32643"
SQM_PER_ACRE   = 4046.8564224
STRUCT8        = np.ones((3, 3))


def load_utm(path):
    with rasterio.open(path) as src:
        ndvi = src.read(1).astype("float32")
        if src.nodata is not None and not np.isnan(src.nodata):
            ndvi[ndvi == src.nodata] = np.nan
        t, w, h = calculate_default_transform(src.crs, UTM_CRS, src.width, src.height, *src.bounds)
        out = np.full((h, w), np.nan, dtype="float32")
        reproject(ndvi, out, src_transform=src.transform, src_crs=src.crs, dst_transform=t,
                  dst_crs=UTM_CRS, resampling=Resampling.bilinear)
        bounds = src.bounds
    return out, t, bounds


def label_components(mask):
    lab, n = ndimage.label(mask, structure=STRUCT8)
    counts = np.bincount(lab.ravel(), minlength=n + 1)
    return lab, counts


def bi_class(area_acres):
    if area_acres < 0.5:
        return "small patch (<0.5 acre)"
    return "microBI (0.5-4 acres)" if area_acres <= 4 else "macroBI (>4 acres)"


def _patch_geometry(lab, objects, label_id, t):
    slc = objects[label_id - 1]
    sub = (lab[slc] == label_id).astype("uint8")
    st = t * Affine.translation(slc[1].start, slc[0].start)
    parts = [shape(g) for g, _ in shapes(sub, mask=sub == 1, transform=st, connectivity=8)]
    return parts[0] if len(parts) == 1 else unary_union(parts)


def build_label_metadata(lab, counts, ndvi, t, needed_labels, to_wgs):
    """Compute area, mean NDVI, central lat/lon, and 10 boundary points once per needed BI label."""
    needed = sorted({int(l) for l in needed_labels if l > 0})
    if not needed:
        return {}
    objects = ndimage.find_objects(lab)
    means = dict(zip(needed, ndimage.mean(ndvi, lab, index=needed)))
    pix_area = abs(t.a) * abs(t.e)
    meta = {}
    for l in needed:
        px = int(counts[l])
        area = round(px * pix_area / SQM_PER_ACRE, 3)
        geom = _patch_geometry(lab, objects, l, t)
        c_lat, c_lon, pts = bi_boundary_coords(geom, to_wgs)
        meta[l] = {
            "label": l,
            "pixels": px,
            "area_acres": area,
            "mean_ndvi": round(float(means[l]), 3),
            "class": bi_class(area),
            "center_lat": c_lat,
            "center_lon": c_lon,
            "pts": pts,
            **boundary_point_dict(pts),
        }
    return meta


def locate_with_nearby(lab, counts, t, rows, cols, inside_extent, search_radius_m=SEARCH_RADIUS_M):
    """
    For each hotspot (row, col), find its primary BI match AND every distinct BI within `search_radius_m`.
    Returns list of dicts: {'match', 'dist_m', 'label', 'nearby': [(dist_m, label), ...]}.
    """
    px_x, px_y = abs(t.a), abs(t.e)
    rx = int(np.ceil(search_radius_m / px_x))
    ry = int(np.ceil(search_radius_m / px_y))
    H, W = lab.shape
    results = []

    for r, c, ie in zip(rows, cols, inside_extent):
        if not ie or not (0 <= r < H and 0 <= c < W):
            results.append({"match": "Outside raster", "dist_m": np.nan, "label": 0, "nearby": []})
            continue

        r0, r1 = max(r - ry, 0), min(r + ry + 1, H)
        c0, c1 = max(c - rx, 0), min(c + rx + 1, W)
        win = lab[r0:r1, c0:c1]

        if not win.any():
            results.append({"match": "No BI nearby", "dist_m": np.nan, "label": 0, "nearby": []})
            continue

        dy = (np.arange(r0, r1)[:, None] - r) * px_y
        dx = (np.arange(c0, c1)[None, :] - c) * px_x
        dist_grid = np.hypot(dy, dx)
        in_rad = (win > 0) & (dist_grid <= search_radius_m)

        if not in_rad.any():
            results.append({"match": "No BI nearby", "dist_m": np.nan, "label": 0, "nearby": []})
            continue

        labels_in = win[in_rad]
        dists_in = dist_grid[in_rad]
        # Minimum distance per unique BI label in window
        min_d = {}
        for lbl, d in zip(labels_in.tolist(), dists_in.tolist()):
            if lbl not in min_d or d < min_d[lbl]:
                min_d[lbl] = d

        if lab[r, c] > 0:
            primary_lbl = int(lab[r, c])
            min_d[primary_lbl] = 0.0
            match_type = "Inside BI"
            primary_dist = 0.0
        else:
            primary_lbl = min(min_d, key=lambda l: (min_d[l], -counts[l]))
            match_type = "Nearest BI"
            primary_dist = round(float(min_d[primary_lbl]), 1)

        nearby = sorted(
            [(round(float(d), 1), int(l)) for l, d in min_d.items()],
            key=lambda x: (x[0], -counts[x[1]]),
        )
        results.append({
            "match": match_type,
            "dist_m": primary_dist,
            "label": primary_lbl,
            "nearby": nearby,
        })
    return results


def analyze_hotspots(hs, ndvi, t, bounds, search_radius_m=SEARCH_RADIUS_M):
    """Run plain and bridge-fix BI + nearby-BI analysis for any DataFrame with Latitude & Longitude."""
    to_utm = Transformer.from_crs("EPSG:4326", UTM_CRS, always_xy=True)
    to_wgs = Transformer.from_crs(UTM_CRS, "EPSG:4326", always_xy=True)
    x, y = to_utm.transform(hs["Longitude"].values, hs["Latitude"].values)
    cols, rows = np.floor(~t * (np.asarray(x), np.asarray(y))).astype(int)
    inside_extent = (
        (hs["Longitude"] >= bounds.left) & (hs["Longitude"] <= bounds.right) &
        (hs["Latitude"] >= bounds.bottom) & (hs["Latitude"] <= bounds.top)
    ).values

    valid = np.isfinite(ndvi)
    green = valid & (ndvi >= NDVI_THRESHOLD)
    variants = {
        "plain": green,
        "bridgefix": ndimage.binary_dilation(ndimage.binary_erosion(green, STRUCT8), STRUCT8),
    }

    base_cols = [c for c in ("District", "Hotspot ID", "Hotspot Name", "Latitude", "Longitude") if c in hs.columns]
    out = hs[base_cols].copy()
    nearby_rows = []

    for name, mask in variants.items():
        print(f"Labelling BIs & finding nearby patches ({name}) ...")
        lab, counts = label_components(mask)
        locs = locate_with_nearby(lab, counts, t, rows, cols, inside_extent, search_radius_m=search_radius_m)

        needed = {lbl for loc in locs for _, lbl in loc["nearby"]}
        meta = build_label_metadata(lab, counts, ndvi, t, needed, to_wgs)

        sfx = "" if name == "plain" else " (bridge-fix)"
        v_label = "plain" if name == "plain" else "bridge-fix"

        matches, dists, areas, pixels, ndvis, classes, labels_col = [], [], [], [], [], [], []
        c_lats, c_lons, b_pts = [], [], []
        nb_counts, nb_summaries = [], []
        other_lbls, other_dists, other_areas, other_lats, other_lons = [], [], [], [], []

        for idx_row, loc in enumerate(locs):
            l = loc["label"]
            matches.append(loc["match"])
            dists.append(loc["dist_m"])
            if l > 0:
                m = meta[l]
                areas.append(m["area_acres"])
                pixels.append(m["pixels"])
                ndvis.append(m["mean_ndvi"])
                classes.append(m["class"])
                labels_col.append(l)
                c_lats.append(m["center_lat"])
                c_lons.append(m["center_lon"])
                b_pts.append(m["boundary_points_10"])
            else:
                areas.append(np.nan); pixels.append(np.nan); ndvis.append(np.nan)
                classes.append(""); labels_col.append(np.nan)
                c_lats.append(np.nan); c_lons.append(np.nan); b_pts.append("")

            nb = loc["nearby"]
            nb_counts.append(len(nb))
            if nb:
                top_parts = []
                for d_m, nb_l in nb[:5]:
                    nm = meta[nb_l]
                    top_parts.append(
                        f"BI#{nb_l}: {nm['area_acres']:.3f} ac ({d_m:.1f} m) @ ({nm['center_lat']:.6f}, {nm['center_lon']:.6f})"
                    )
                nb_summaries.append("; ".join(top_parts))
            else:
                nb_summaries.append("")

            others = [(d_m, nb_l) for d_m, nb_l in nb if nb_l != l]
            if others:
                od, ol = others[0]
                om = meta[ol]
                other_lbls.append(ol); other_dists.append(od); other_areas.append(om["area_acres"])
                other_lats.append(om["center_lat"]); other_lons.append(om["center_lon"])
            else:
                other_lbls.append(np.nan); other_dists.append(np.nan); other_areas.append(np.nan)
                other_lats.append(np.nan); other_lons.append(np.nan)

            hs_row = hs.iloc[idx_row]
            for rank, (d_m, nb_l) in enumerate(nb, 1):
                nm = meta[nb_l]
                rec = {
                    "Hotspot ID": hs_row.get("Hotspot ID", ""),
                    "Hotspot Name": hs_row.get("Hotspot Name", ""),
                    "Hotspot Lat": hs_row["Latitude"],
                    "Hotspot Lon": hs_row["Longitude"],
                    "Version": v_label,
                    "Nearby Rank": rank,
                    "Distance to Hotspot (m)": d_m,
                    "BI label": nb_l,
                    "BI area (acres)": nm["area_acres"],
                    "BI class": nm["class"],
                    "BI pixels": nm["pixels"],
                    "BI mean NDVI": nm["mean_ndvi"],
                    "BI center lat": nm["center_lat"],
                    "BI center lon": nm["center_lon"],
                    "BI boundary (10 pts)": nm["boundary_points_10"],
                }
                for col in BOUNDARY_POINT_COLS:
                    rec[col] = nm[col]
                nearby_rows.append(rec)

        out[f"BI match{sfx}"] = matches
        out[f"Distance to BI (m){sfx}"] = dists
        out[f"BI area (acres){sfx}"] = areas
        out[f"BI pixels{sfx}"] = pixels
        out[f"BI mean NDVI{sfx}"] = ndvis
        out[f"BI class{sfx}"] = classes
        out[f"BI label{sfx}"] = labels_col
        out[f"BI center lat{sfx}"] = c_lats
        out[f"BI center lon{sfx}"] = c_lons
        out[f"BI boundary (10 pts){sfx}"] = b_pts
        out[f"Nearby BIs count (<={search_radius_m}m){sfx}"] = nb_counts
        out[f"Nearby BIs (<={search_radius_m}m){sfx}"] = nb_summaries
        out[f"Nearest other BI label{sfx}"] = other_lbls
        out[f"Nearest other BI dist (m){sfx}"] = other_dists
        out[f"Nearest other BI area (acres){sfx}"] = other_areas
        out[f"Nearest other BI center lat{sfx}"] = other_lats
        out[f"Nearest other BI center lon{sfx}"] = other_lons

    nearby_df = pd.DataFrame(nearby_rows)
    return out, nearby_df


NOTES = [
    ("What this table is", "For every eBird hotspot: the BI at its lat/long, its central lat/lon, 10 surrounding boundary lat/lon points, all nearby BIs within 500 m, plus Uma's species and bird counts (Oct 2025 - Sep 2026)."),
    ("BI definition", "Connected green pixels, NDVI >= 0.4, 8-connectivity. Any size (no 0.5 / 4 acre limits). Areas in acres, measured in UTM zone 43N (about 96.6 sq m per pixel)."),
    ("BI match", "Inside BI = the hotspot point is on a green pixel (strongest result). Nearest BI = the point is not green (water, road, building); the nearest BI within 500 m is reported and 'Distance to BI (m)' says how far. Outside raster = the hotspot is outside the NDVI raster, so no BI information (blank)."),
    ("BI center & 10 boundary pts", "For every matched or nearby BI: 'BI center lat/lon' is the polygon centroid in WGS84, and 'BI boundary (10 pts)' lists 10 evenly spaced (lat, lon) coordinates around the BI's outer perimeter."),
    ("Nearby BIs sheet", "Lists every distinct BI within 500 m of each hotspot (both Inside-BI and off-vegetation hotspots), ranked by distance from the hotspot, with central lat/lon and all 10 boundary lat/lon points."),
    ("Two versions", "Plain = the definition as stated. (bridge-fix) = 1-pixel-wide bridges between green patches removed first, so two patches joined only by a thin strip are not merged. Plain areas can be far larger because of such merging. Both are given so the effect is visible."),
    ("BI class", "small patch (<0.5 acre), microBI (0.5-4 acres), macroBI (>4 acres), from the BI area."),
    ("BI label", "Arbitrary number identifying the BI inside one version. Hotspots with the same BI label are in the same BI."),
    ("Coverage", "The NDVI raster covers lat 12.75-13.15, lon 77.35-77.85. Hotspots outside it cannot be assessed; a larger NDVI export is needed for them."),
    ("Check before relying on it", "(1) The NDVI raster's date is not stored in the file; if it is the 2024 composite it predates the bird period. (2) 'Nearest BI' rows are an approximation, so look at the distance. (3) Hotspot pins are often on a road or a lake edge, not on the vegetation."),
    ("Total Known Bird Count", "Sum of reported counts over observation records; not unique individual birds."),
]


def write_workbook(df, nearby_df, path):
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        df.to_excel(xw, sheet_name="Hotspot BI areas", index=False)
        nearby_df.to_excel(xw, sheet_name="Nearby BIs", index=False)
        pd.DataFrame(NOTES, columns=["Topic", "Notes"]).to_excel(xw, sheet_name="Notes", index=False)
        for ws in xw.book.worksheets:
            for c in ws[1]:
                c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1F3D2B")
                c.alignment = Alignment(wrap_text=True, vertical="center")
            ws.freeze_panes = "A2"
        for sname, frame in [("Hotspot BI areas", df), ("Nearby BIs", nearby_df)]:
            ws = xw.book[sname]
            for i, col in enumerate(frame.columns, 1):
                q90 = frame[col].astype(str).str.len().quantile(0.9) if len(frame) else 10
                width = min(max(len(str(col)), q90) + 2, 46)
                ws.column_dimensions[get_column_letter(i)].width = max(width, 10)
            ws.auto_filter.ref = ws.dimensions
        wn = xw.book["Notes"]
        wn.column_dimensions["A"].width = 28; wn.column_dimensions["B"].width = 120
        for row in wn.iter_rows(min_row=2):
            for c in row:
                c.alignment = Alignment(wrap_text=True, vertical="top")


def main():
    p = argparse.ArgumentParser(description="BI area, center/boundary points, and nearby BIs for Bengaluru eBird hotspots.")
    p.add_argument("--ndvi", default=NDVI_TIF)
    p.add_argument("--hotspots", default=HOTSPOT_XLSX)
    p.add_argument("--radius-m", type=float, default=SEARCH_RADIUS_M)
    p.add_argument("--hotspot", default=None, help="Query a single hotspot name/ID instead of writing the full Excel")
    p.add_argument("--lat", type=float, default=None, help="Query a single latitude (use with --lon)")
    p.add_argument("--lon", type=float, default=None, help="Query a single longitude (use with --lat)")
    a = p.parse_args()

    print("Loading and reprojecting NDVI raster ...")
    ndvi, t, bounds = load_utm(a.ndvi)
    print(f"  grid {ndvi.shape}, pixel {abs(t.a):.2f} x {abs(t.e):.2f} m, pixel area {abs(t.a) * abs(t.e):.2f} sq m")

    if a.lat is not None and a.lon is not None:
        hs = pd.DataFrame([{"District": "", "Hotspot ID": "QUERY", "Hotspot Name": "Query point",
                            "Latitude": a.lat, "Longitude": a.lon}])
        res, nearby_df = analyze_hotspots(hs, ndvi, t, bounds, search_radius_m=a.radius_m)
        print("\n=== Single Point Match ===")
        print(res.T.to_string(header=False))
        print(f"\n=== Nearby BIs within {a.radius_m:.0f} m ===")
        print(nearby_df.to_string(index=False))
        return

    hs = pd.read_excel(a.hotspots, sheet_name=HOTSPOT_SHEET)
    if a.hotspot:
        mask = (hs["Hotspot Name"].str.contains(a.hotspot, case=False, na=False) |
                hs["Hotspot ID"].astype(str).str.contains(a.hotspot, case=False, na=False))
        hs = hs[mask].copy()
        if hs.empty:
            raise SystemExit(f"No hotspot matching '{a.hotspot}'")
        res, nearby_df = analyze_hotspots(hs, ndvi, t, bounds, search_radius_m=a.radius_m)
        print("\n=== Hotspot Match ===")
        print(res.T.to_string(header=False))
        print(f"\n=== Nearby BIs within {a.radius_m:.0f} m ===")
        print(nearby_df[["Hotspot Name", "Version", "Nearby Rank", "Distance to Hotspot (m)", "BI label",
                         "BI area (acres)", "BI class", "BI center lat", "BI center lon",
                         "BI boundary (10 pts)"]].to_string(index=False))
        return

    res, nearby_df = analyze_hotspots(hs, ndvi, t, bounds, search_radius_m=a.radius_m)
    summ = hs[["Hotspot ID", "Distinct Species", "Total Known Bird Count", "Unique Checklists"]]
    res = res.merge(summ, on="Hotspot ID", how="left")
    first = ["District", "Hotspot ID", "Hotspot Name", "Latitude", "Longitude",
             "Distinct Species", "Total Known Bird Count", "Unique Checklists"]
    res = res[first + [c for c in res.columns if c not in first]]
    res.to_csv(OUT_CSV, index=False)
    nearby_df.to_csv(OUT_NEARBY_CSV, index=False)
    write_workbook(res, nearby_df, OUT_XLSX)
    print(res["BI match"].value_counts().to_string())
    print(f"saved {OUT_XLSX}, {OUT_CSV}, {OUT_NEARBY_CSV} ({len(nearby_df)} nearby-BI rows)")


if __name__ == "__main__":
    main()
