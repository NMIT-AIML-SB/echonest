# Biodiversity Islands (BIs) of Bengaluru — Satellite NDVI & eBird Analysis

This repository contains the geospatial Python and Google Earth Engine pipeline for identifying **Biodiversity Islands (BIs)** across Bengaluru from Sentinel-2 NDVI imagery, measuring their real-world areas in acres, extracting central and 10-point perimeter coordinates, and linking them to Bengaluru eBird hotspots.

> Codebase folder: [`bangalore-bi/`](./bangalore-bi/)

---

## How It Works

1. **Satellite Greenness (NDVI):** Sentinel-2 imagery (`10 m` resolution) is exported as an NDVI GeoTIFF (`NDVI = (NIR - Red) / (NIR + Red)`).
2. **Metric Reprojection & City Clipping:** The raster is reprojected to **UTM Zone 43N (`EPSG:32643`)** so areas are measured in true square metres and acres, and clipped to the clean **BBMP city boundary** (`~710 sq km`, built from 243 wards).
3. **Vegetation Mask & Connectivity:** Pixels with `NDVI >= 0.4` are classified as green. Touching green pixels (8-connectivity, including diagonals) form one **BI**.
4. **Thin-Bridge Handling:** An optional morphological opening (`binary_erosion` + `binary_dilation`, 1 iteration) removes 1-pixel-wide strips so distinct parks are not merged by narrow roadside foliage. Both **plain connectivity** and **thin-bridge fix** variants are supported.
5. **Geometry & Coordinates:** Every detected BI exports its **area (acres)**, **mean NDVI**, **pixel count**, **central centroid `(lat, lon)`**, and **10 evenly spaced boundary `(lat, lon)` coordinates** around its perimeter (`boundary_points_10` and `b1_lat, b1_lon ... b10_lat, b10_lon`).

---

## Definitions

| Term | Definition |
|---|---|
| **NDVI** | `(NIR - Red) / (NIR + Red)` — vegetation greenness index (`>= 0.4` = green) |
| **BI** | Any 8-connected group of green pixels (`NDVI >= 0.4`), unrestricted by size |
| **microBI** | A BI between `0.5` and `4.0` acres |
| **macroBI** | A BI larger than `4.0` acres |
| **Lake** | An 8-connected water body from `NDWI = (Green - NIR) / (Green + NIR) > 0` |
| **Thin-bridge fix** | Removes 1-pixel-wide connecting strips before labelling components |

---

## Repository Structure

```text
analytics/
├── README.md
└── bangalore-bi/
    ├── README.md            # Detailed documentation inside the package
    ├── requirements.txt     # Python dependencies
    ├── gee/
    │   └── export_ndvi_ndwi.js
    ├── src/                 # Single-purpose analysis & mapping scripts
    ├── tests/               # Automated pytest suite (6 tests)
    └── data/
        └── README.md        # Notes on external input datasets (not committed)
```

---

## Quick Start

From `analytics/bangalore-bi/`:

```bash
pip install -r requirements.txt
mkdir work && cd work
```

Place `Bangalore_NDVI.tif` (exported from `gee/export_ndvi_ndwi.js`) and `Bengaluru_Hotspot_Annual_Summary_2026.xlsx` inside `work/` (gitignored), then run:

```bash
# 1. Build clean BBMP city boundary (~710 sq km)
python ../src/prepare_boundary.py

# 2. Detect microBIs & macroBIs (outputs GeoJSONs + summary CSVs with center & 10 boundary pts)
python ../src/detect_bis.py --ndvi Bangalore_NDVI.tif --boundary bbmp_boundary_FINAL.geojson

# 3. Validate boundary coverage & plot size/NDVI distributions
python ../src/plot_bis_in_boundary.py --bis microBIs_full.geojson
python ../src/bi_distributions.py

# 4. Task 1: Ferns Residency 400 x 520 m satellite map (HTML, PNG & CSV)
python ../src/ferns_residency_map.py

# 5. Task 2: BI area, center/boundary points & nearby BIs (<=500 m) for all eBird hotspots
python ../src/hotspot_bi_area.py

#    Optional single-hotspot query:
python ../src/hotspot_bi_area.py --hotspot "Ferns Residency"

# 6. Zoomable interactive map of all microBIs
python ../src/make_interactive_map.py

# 7. Optional lake detection (requires 2-band NDVI+NDWI GeoTIFF)
python ../src/detect_lakes_ndwi.py --raster Bangalore_NDVI_NDWI.tif --boundary bbmp_boundary_FINAL.geojson
```

---

## Script Reference

| Script | Purpose | Key Outputs | Verification |
|---|---|---|---|
| `prepare_boundary.py` | Unions 243 BBMP wards, repairs invalid geometry, closes `<=15 m` seams | `bbmp_boundary_FINAL.geojson` | Verified on real Data{Meet} wards |
| `detect_bis.py` | Detects microBIs & macroBIs; exports centroids + 10 boundary `(lat, lon)` points | `microBIs_full.geojson`, `macroBIs.geojson`, summary CSVs | Real NDVI (`4,845` micro, `765` macro) + `pytest` |
| `ferns_residency_map.py` | Task 1: `400 x 520 m` satellite map around Ferns Residency (`13.057712, 77.640010`) | `ferns_residency_map.html`, `.png`, `ferns_residency_BIs.csv` | Real NDVI + Esri satellite PNG rendered |
| `hotspot_bi_area.py` | Task 2: Unrestricted BI area, center/10-pt boundary & nearby BIs (`<=500 m`) for 744 hotspots | `Bengaluru_Hotspot_BI_Area_2026.xlsx` (`Hotspot BI areas`, `Nearby BIs`, `Notes`), CSVs | Real NDVI + 744 hotspots + `pytest` |
| `make_interactive_map.py` | Zoomable map of all microBIs with satellite toggle, ruler & ID search | `bangalore_microBIs_interactive.html` | Verified ID search & popup in headless browser |
| `plot_bis_in_boundary.py` | Verifies BI centroids lie inside BBMP limits | `*_in_boundary.png` | Verified on real run (`0` outside) |
| `bi_distributions.py` | `0.1`-acre area histogram & NDVI mean/SD breakdown | `hist_*.png`, `microBI_*.csv` | Verified on real run |
| `detect_lakes_ndwi.py` | Water-body detection from Band 2 NDWI | `lakes.geojson`, `lakes_summary.csv` | Synthetic `pytest` check (not yet run on real NDWI) |
| `gee/export_ndvi_ndwi.js` | Google Earth Engine Sentinel-2 export script | GeoTIFF in Google Drive | Run inside GEE Code Editor |

---

## Key Bengaluru Results

* **City-wide BIs (BBMP, thin-bridge fix):** **4,845 microBIs** and **765 macroBIs** (`0` centroids outside BBMP).
* **MicroBI NDVI:** Mean **0.535**, SD **0.048** (`67.0%` within `±1 SD`, `96.2%` within `±2 SD`, `99.9%` within `±3 SD`). Peak size bin: `0.5–0.6` acres (`950` microBIs).
* **Task 1 — Ferns Residency (`13.057712, 77.640010`):** **14 BIs** with thin-bridge fix (`7` microBIs, main patch **1.360 acres**) vs. **20 BIs** with plain connectivity (`1` macroBI at **13.056 acres** + `5` microBIs).
* **Task 2 — eBird Hotspots (`744` total, unrestricted BI size):**
  * *Plain connectivity:* **218** Inside BI, **384** Nearest BI (`<=500 m`), **0** No BI nearby, **142** Outside raster.
  * *Thin-bridge fix:* **183** Inside BI, **419** Nearest BI (`<=500 m`), **0** No BI nearby, **142** Outside raster.
  * *Nearby BIs:* **40,564** hotspot-to-nearby-BI pairs within `500 m` across both variants, each with distance, central `lat`/`lon`, and `10` boundary `(lat, lon)` points.

---

## Known Limitations & Reproducibility Notes

1. **Plain vs. Thin-Bridge Connectivity:** A single 1-pixel (`~10 m`) green strip merges adjacent patches under plain connectivity (Ferns Residency: `13.056 ac` plain vs. `1.360 ac` bridge-fix; hotspot median: `5.2 ac` vs. `2.6 ac`). Both are reported side-by-side.
2. **NDVI Vegetation Scope:** `NDVI >= 0.4` captures all dense green vegetation (parks, avenue trees, lawns, crops).
3. **Raster Date vs. Bird Period:** Confirm the Sentinel-2 composite dates in `Bangalore_NDVI.tif` against the eBird observation window (`Oct 2025 – Sep 2026`).
4. **Boundary Reproducibility:** Closing `<=15 m` ward gaps shifts `3` of `4,845` microBIs and `10` of `765` macroBIs. Run `prepare_boundary.py --gap-m 0` to reproduce the pre-gap-closed lists exactly.
5. **Hotspot Coverage:** `142` Bengaluru Rural hotspots lie outside the default `lat 12.75–13.15, lon 77.35–77.85` raster box; expand `REGION` in `gee/export_ndvi_ndwi.js` to include them.

---

## Tests

Run the automated test suite from `analytics/bangalore-bi/`:

```bash
python -m pytest
```

All **6 automated tests** verify 8-connectivity, area/NDVI filtering, thin-bridge separation, boundary clipping, central + 10-point perimeter accuracy, nearby-BI matching, and NDWI lake speck filtering on synthetic rasters.

## Data & Licences

Raw satellite rasters, eBird spreadsheets, and generated outputs are excluded via `.gitignore` (see [`bangalore-bi/data/README.md`](./bangalore-bi/data/README.md)). Boundary polygons originate from Data{Meet} `Municipal_Spatial_Data`; avian observations originate from eBird.
