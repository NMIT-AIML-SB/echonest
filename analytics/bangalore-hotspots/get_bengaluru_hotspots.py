
import os
import time
import json
import getpass
import requests
import pandas as pd

from pathlib import Path
from datetime import date, timedelta


# ============================================================
# 1. CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent

START_DATE = date(2025, 10, 1)
END_DATE = date(2026, 9, 30)

OUTPUT_EXCEL = BASE_DIR / "Bengaluru_Bird_Yearly_Report.xlsx"
OUTPUT_CSV = BASE_DIR / "Bengaluru_Bird_Yearly_Report.csv"

CHECKPOINT_DIR = BASE_DIR / "ebird_checkpoint"

REGIONS = {
    "IN-KA-BN": "Bengaluru Urban",
    "IN-KA-BR": "Bengaluru Rural"
}

MAX_RESULTS = 10000
MAX_ATTEMPTS = 8
REQUEST_DELAY = 1.2

CHECKPOINT_DIR.mkdir(exist_ok=True)


# ============================================================
# 2. API KEY
# ============================================================

API_KEY = os.environ.get("EBIRD_API_KEY")

if not API_KEY:
    API_KEY = getpass.getpass("Enter your eBird API key: ").strip()

if not API_KEY:
    raise SystemExit("eBird API key is missing.")

HEADERS = {
    "X-eBirdApiToken": API_KEY,
    "User-Agent": "Bengaluru-Bird-Report/1.0"
}

session = requests.Session()
session.headers.update(HEADERS)


# ============================================================
# 3. API REQUEST FUNCTION WITH RETRIES
# ============================================================

def api_get(url, params=None):

    for attempt in range(1, MAX_ATTEMPTS + 1):

        try:

            response = session.get(
                url,
                params=params,
                timeout=(30, 120)
            )

            if response.status_code in [429, 500, 502, 503, 504]:

                if attempt == MAX_ATTEMPTS:
                    response.raise_for_status()

                retry_after = response.headers.get("Retry-After")

                if retry_after and retry_after.isdigit():
                    wait_time = int(retry_after)
                else:
                    wait_time = min(120, 2 ** attempt)

                print(
                    f"Server returned {response.status_code}. "
                    f"Retrying in {wait_time} seconds "
                    f"(attempt {attempt}/{MAX_ATTEMPTS})..."
                )

                time.sleep(wait_time)
                continue

            response.raise_for_status()

            return response.json()

        except (
            requests.exceptions.ConnectionError,
            requests.exceptions.Timeout
        ) as error:

            if attempt == MAX_ATTEMPTS:
                raise

            wait_time = min(120, 2 ** attempt)

            print(
                f"Connection interrupted: {error}\n"
                f"Retrying in {wait_time} seconds "
                f"(attempt {attempt}/{MAX_ATTEMPTS})..."
            )

            time.sleep(wait_time)

    raise RuntimeError("API request failed after multiple attempts.")


# ============================================================
# 4. GET HOTSPOT INFORMATION
# ============================================================

def get_hotspots():

    all_hotspots = []

    print("\nFetching hotspot information...\n")

    for region_code, district in REGIONS.items():

        url = (
            f"https://api.ebird.org/v2/ref/hotspot/"
            f"{region_code}"
        )

        hotspots = api_get(
            url,
            params={"fmt": "json"}
        )

        for hotspot in hotspots:
            hotspot["district"] = district
            hotspot["regionCode"] = region_code

        all_hotspots.extend(hotspots)

        print(f"{district}: {len(hotspots)} hotspots")

        time.sleep(REQUEST_DELAY)

    hotspot_df = pd.DataFrame(all_hotspots)

    if hotspot_df.empty:
        raise SystemExit("No hotspots were returned.")

    hotspot_df = hotspot_df.drop_duplicates(
        subset="locId"
    )

    hotspot_df = hotspot_df.sort_values(
        ["district", "locName"]
    )

    print("\nTotal unique hotspots:", len(hotspot_df))

    return hotspot_df


# ============================================================
# 5. GENERATE ALL DATES
# ============================================================

def generate_dates():

    dates = []

    current_date = START_DATE

    while current_date <= END_DATE:

        dates.append(current_date)

        current_date += timedelta(days=1)

    return dates


# ============================================================
# 6. CHECKPOINT FUNCTIONS
# ============================================================

def get_checkpoint_path(region_code, observation_date):

    filename = (
        f"{region_code}_{observation_date.isoformat()}.json"
    )

    return CHECKPOINT_DIR / filename


def load_checkpoint(region_code, observation_date):

    checkpoint_file = get_checkpoint_path(
        region_code,
        observation_date
    )

    if not checkpoint_file.exists():
        return None

    try:

        with open(
            checkpoint_file,
            "r",
            encoding="utf-8"
        ) as file:

            data = json.load(file)

        if isinstance(data, list):
            return data

    except (json.JSONDecodeError, OSError):

        print(
            f"Invalid checkpoint: {checkpoint_file.name}"
        )

    return None


def save_checkpoint(
    region_code,
    observation_date,
    observations
):

    checkpoint_file = get_checkpoint_path(
        region_code,
        observation_date
    )

    temporary_file = checkpoint_file.with_suffix(".tmp")

    with open(
        temporary_file,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            observations,
            file,
            ensure_ascii=False
        )

    temporary_file.replace(checkpoint_file)


# ============================================================
# 7. FETCH HISTORICAL BIRD OBSERVATIONS
# ============================================================

def get_historical_observations():

    all_observations = []

    dates = generate_dates()

    total_requests = len(dates) * len(REGIONS)

    completed_requests = 0

    print("\nStudy Period:")
    print(START_DATE, "to", END_DATE)

    print("Total days:", len(dates))
    print("Total region/date requests:", total_requests)

    print("\nFetching historical observations...\n")

    for region_code, district in REGIONS.items():

        print("\n====================================")
        print(district)
        print("====================================")

        for observation_date in dates:

            completed_requests += 1

            # Check previously downloaded data

            observations = load_checkpoint(
                region_code,
                observation_date
            )

            if observations is not None:

                print(
                    f"[{completed_requests}/{total_requests}] "
                    f"{observation_date} - "
                    f"Loaded saved data ({len(observations)} records)"
                )

            else:

                year = observation_date.year
                month = observation_date.month
                day = observation_date.day

                url = (
                    f"https://api.ebird.org/v2/data/obs/"
                    f"{region_code}/historic/"
                    f"{year}/{month}/{day}"
                )

                params = {
                    "detail": "full",
                    "hotspot": "true",
                    "maxResults": MAX_RESULTS,
                    "includeProvisional": "false"
                }

                observations = api_get(
                    url,
                    params=params
                )

                if not isinstance(observations, list):
                    raise RuntimeError(
                        f"Unexpected API response for "
                        f"{region_code} on {observation_date}"
                    )

                # Save downloaded data immediately

                save_checkpoint(
                    region_code,
                    observation_date,
                    observations
                )

                print(
                    f"[{completed_requests}/{total_requests}] "
                    f"{observation_date} - "
                    f"{len(observations)} records downloaded"
                )

                if len(observations) >= MAX_RESULTS:

                    print(
                        "WARNING: Maximum result limit reached. "
                        "Some records may be missing."
                    )

                time.sleep(REQUEST_DELAY)

            # Add district and date information

            for observation in observations:

                observation["district"] = district

                observation["regionCode"] = region_code

                observation["queryDate"] = (
                    observation_date.isoformat()
                )

            all_observations.extend(observations)

    print("\nHistorical observation collection completed.")

    return all_observations


# ============================================================
# 8. GENERATE HOTSPOT-WISE BIRD STATISTICS
# ============================================================

def generate_summary(hotspot_df, observations):

    print("\nGenerating hotspot-wise bird statistics...")

    observation_df = pd.DataFrame(observations)

    # Handle empty observation data

    if observation_df.empty:

        summary_df = hotspot_df.copy()

        summary_df["Total Bird Species"] = 0
        summary_df["Total Bird Count"] = 0
        summary_df["Total Observation Records"] = 0
        summary_df["Uncounted Records"] = 0
        summary_df["Unique Checklists"] = 0

    else:

        # Convert bird count into numeric values

        observation_df["howMany"] = pd.to_numeric(
            observation_df.get(
                "howMany",
                pd.Series(
                    index=observation_df.index,
                    dtype="float64"
                )
            ),
            errors="coerce"
        )

        # Identify species column

        if "speciesCode" in observation_df.columns:

            species_column = "speciesCode"

        elif "comName" in observation_df.columns:

            species_column = "comName"

        else:

            raise RuntimeError(
                "Species information was not found."
            )

        # Group observations by hotspot

        grouped = observation_df.groupby(
            "locId",
            dropna=True
        )

        summary_records = []

        for hotspot_id, group in grouped:

            # 1. Total unique bird species

            total_species = group[
                species_column
            ].nunique()

            # 2. Total reported individual bird count

            total_bird_count = group[
                "howMany"
            ].sum()

            # 3. Total observation records

            total_observation_records = len(group)

            # 4. Records without reported bird counts

            uncounted_records = group[
                "howMany"
            ].isna().sum()

            # 5. Unique checklists

            if "subId" in group.columns:

                unique_checklists = group[
                    "subId"
                ].nunique()

            else:

                unique_checklists = 0

            summary_records.append({

                "locId": hotspot_id,

                "Total Bird Species": int(
                    total_species
                ),

                "Total Bird Count": int(
                    total_bird_count
                ) if pd.notna(total_bird_count) else 0,

                "Total Observation Records": int(
                    total_observation_records
                ),

                "Uncounted Records": int(
                    uncounted_records
                ),

                "Unique Checklists": int(
                    unique_checklists
                )

            })

        # Convert summary into DataFrame

        grouped_df = pd.DataFrame(summary_records)

        # Merge with all hotspot details

        summary_df = hotspot_df.merge(
            grouped_df,
            on="locId",
            how="left"
        )

        # Replace missing values with zero

        numeric_columns = [
            "Total Bird Species",
            "Total Bird Count",
            "Total Observation Records",
            "Uncounted Records",
            "Unique Checklists"
        ]

        for column in numeric_columns:

            summary_df[column] = (
                summary_df[column]
                .fillna(0)
                .astype(int)
            )

    # Select final report columns

    required_columns = [
        "district",
        "locId",
        "locName",
        "lat",
        "lng",
        "Total Bird Species",
        "Total Bird Count",
        "Total Observation Records",
        "Uncounted Records",
        "Unique Checklists"
    ]

    for column in required_columns:

        if column not in summary_df.columns:
            summary_df[column] = None

    summary_df = summary_df[required_columns]

    # Rename hotspot columns

    summary_df = summary_df.rename(
        columns={
            "district": "District",
            "locId": "Hotspot ID",
            "locName": "Hotspot Name",
            "lat": "Latitude",
            "lng": "Longitude"
        }
    )

    # Add study period

    summary_df.insert(
        5,
        "Study Period",
        f"{START_DATE} to {END_DATE}"
    )

    summary_df = summary_df.sort_values(
        ["District", "Hotspot Name"]
    )

    # Print overall statistics

    print("\n====================================")
    print("OVERALL BENGALURU BIRD STATISTICS")
    print("====================================")

    if not observation_df.empty:

        print(
            "Total unique species across all records:",
            observation_df[species_column].nunique()
        )

        print(
            "Total known bird count:",
            int(observation_df["howMany"].sum())
        )

        print(
            "Total observation records:",
            len(observation_df)
        )

        print(
            "Total uncounted records:",
            int(observation_df["howMany"].isna().sum())
        )

        if "subId" in observation_df.columns:

            print(
                "Total unique checklists:",
                observation_df["subId"].nunique()
            )

    return summary_df, observation_df


# ============================================================
# 9. EXPORT EXCEL AND CSV REPORTS
# ============================================================

def export_reports(summary_df, observation_df):

    print("\nExporting reports...")

    with pd.ExcelWriter(
        OUTPUT_EXCEL,
        engine="openpyxl"
    ) as writer:

        # Sheet 1: Hotspot-wise summary

        summary_df.to_excel(
            writer,
            sheet_name="Hotspot Summary",
            index=False
        )

        # Sheet 2: Individual observation records

        observation_df.to_excel(
            writer,
            sheet_name="Observation Records",
            index=False
        )

        # Format worksheets

        for sheet_name in writer.sheets:

            worksheet = writer.sheets[sheet_name]

            worksheet.freeze_panes = "A2"

            worksheet.auto_filter.ref = worksheet.dimensions

            for column_cells in worksheet.columns:

                max_length = 0

                column_letter = (
                    column_cells[0].column_letter
                )

                for cell in column_cells:

                    try:

                        max_length = max(
                            max_length,
                            len(str(cell.value))
                        )

                    except (TypeError, ValueError):

                        pass

                worksheet.column_dimensions[
                    column_letter
                ].width = min(max_length + 2, 40)

    # Export hotspot summary as CSV

    summary_df.to_csv(
        OUTPUT_CSV,
        index=False,
        encoding="utf-8-sig"
    )

    print("\n====================================")
    print("REPORT GENERATED SUCCESSFULLY")
    print("====================================")

    print("\nExcel report:")
    print(OUTPUT_EXCEL)

    print("\nCSV report:")
    print(OUTPUT_CSV)

    print("\nTotal hotspots:", len(summary_df))

    print(
        "Total API observation records:",
        len(observation_df)
    )


# ============================================================
# 10. MAIN PROGRAM
# ============================================================

def main():

    print("====================================")
    print("BENGALURU BIRD COUNT REPORT")
    print("====================================")

    print(
        f"Study Period: {START_DATE} to {END_DATE}"
    )

    # Step 1: Get hotspot information

    hotspot_df = get_hotspots()

    # Step 2: Fetch historical observations

    observations = get_historical_observations()

    # Step 3: Generate hotspot-wise statistics

    summary_df, observation_df = generate_summary(
        hotspot_df,
        observations
    )

    # Step 4: Export Excel and CSV reports

    export_reports(
        summary_df,
        observation_df
    )


# ============================================================
# 11. RUN PROGRAM
# ============================================================

if __name__ == "__main__":

    try:

        main()

    except KeyboardInterrupt:

        print(
            "\nProgram interrupted. "
            "Downloaded daily data has been saved."
        )

    except Exception as error:

        print("\nPROGRAM STOPPED")

        print("Error:", error)

        print(
            "\nCompleted daily checkpoint files "
            "are preserved."
        )

        raise
