# Bengaluru Bird Statistics and Ferns Residency Bird Reports

A collection of Python and R scripts for collecting and analysing eBird
bird-observation data for Bengaluru Urban, Bengaluru Rural, and Ferns
Residency.

The scripts cover two related workflows:

1.  **Bengaluru hotspot report** -- collects hotspot details and
    historical observations for Bengaluru Urban and Bengaluru Rural,
    then produces hotspot-wise bird statistics.
2.  **Ferns Residency report** -- retrieves historical bird reports for
    one eBird hotspot and exports the records to Excel.
3.  **EBD-based analysis** -- analyses a locally downloaded eBird Basic
    Dataset (EBD) file against a Bengaluru hotspot list and exports
    summary statistics.

## Study period

The scripts are currently configured for:

-   **Start date:** 1 October 2025
-   **End date:** 30 September 2026

Change the date constants in the relevant script if a different study
period is required.

## Project files

  -----------------------------------------------------------------------
  File                                Purpose
  ----------------------------------- -----------------------------------
  `get_bengaluru_hotspots.py`         Fetches hotspot information and
                                      historical observations for
                                      Bengaluru Urban and Bengaluru Rural
                                      using the eBird API. It calculates
                                      hotspot-wise statistics and exports
                                      Excel and CSV reports.

  `fetch_ferns.py`                    Fetches daily historical
                                      observations for the configured
                                      Ferns Residency hotspot and exports
                                      species-report rows to Excel.

  `bangalore_hotspots_using_EBD.R`    Reads a local eBird Basic Dataset
                                      (EBD) file and a Bengaluru hotspot
                                      list, filters records for the study
                                      period, calculates statistics, and
                                      exports an Excel workbook.
  -----------------------------------------------------------------------

Keep the filenames consistent with the commands below, or update the
commands to match your actual filenames.

## Statistics generated

The Bengaluru Python and R workflows calculate or report:

-   Number of distinct bird species
-   Total reported bird count (records with a numeric count)
-   Number of observation records
-   Number of records without a reported count
-   Number of unique checklists (where checklist identifiers are
    available)
-   Hotspot name, hotspot ID, district, and coordinates

The Ferns Residency script exports the daily report date (day, month,
year) and common species name for each returned report record.

**Counting note:** An observation record without a reported count is not
the same as a count of zero birds. The scripts track uncounted records
separately. The total bird count is the sum of numeric reported counts.

## Requirements

### Python

-   Python 3.9 or later recommended
-   Internet connection for the eBird API workflows
-   An eBird API key

Install the required Python packages:

``` bash
python -m pip install requests pandas openpyxl
```

`fetch_ferns.py` uses `requests` and `openpyxl`.\
`get_bengaluru_hotspots.py` uses `requests`, `pandas`, and `openpyxl`.

### R

Install R, then install the packages used by the EBD analysis:

``` r
install.packages(c("data.table", "readxl", "openxlsx"))
```

The R script also attempts to install these packages if they are
missing.

## eBird API key

Both Python scripts use an eBird API key. Create or obtain an API key
through the eBird developer/API service.

Set the key as an environment variable rather than writing it directly
into the source code.

**Windows PowerShell (current terminal session):**

``` powershell
$env:EBIRD_API_KEY = "YOUR_EBIRD_API_KEY"
```

**Windows Command Prompt (current terminal session):**

``` cmd
set EBIRD_API_KEY=YOUR_EBIRD_API_KEY
```

Do not commit your API key, passwords, or other credentials to a public
repository. If a key has already been committed, revoke or rotate it.

## How to run

Run commands from the folder containing the scripts.

### 1. Bengaluru hotspot report (Python API workflow)

``` bash
python get_bengaluru_hotspots.py
```

The script:

1.  Retrieves hotspot details for `IN-KA-BN` (Bengaluru Urban) and
    `IN-KA-BR` (Bengaluru Rural).
2.  Generates each date in the configured study period.
3.  Retrieves historical hotspot observations for each region and date.
4.  Saves daily responses in the `ebird_checkpoint/` folder so completed
    requests can be reused if the script is restarted.
5.  Calculates hotspot-wise species, bird-count, observation-record,
    uncounted-record, and checklist statistics.
6.  Exports an Excel report and a CSV summary.

**Generated files:**

-   `Bengaluru_Bird_Yearly_Report.xlsx`
    -   `Hotspot Summary` sheet
    -   `Observation Records` sheet
-   `Bengaluru_Bird_Yearly_Report.csv`
-   `ebird_checkpoint/` -- daily JSON checkpoint files

The script may take time because it makes requests for each date in both
regions. Keep the checkpoint folder if you want to resume using
previously downloaded daily responses.

### 2. Ferns Residency report (Python API workflow)

``` bash
python fetch_ferns.py
```

The script uses the hotspot ID configured in `HOTSPOT_ID` and retrieves
historical observations one day at a time for the study period.

**Generated file:**

-   `Ferns_Residency_Bird_Reports_Oct2025_Sep2026.xlsx`
    -   `Historical Bird Reports` sheet
    -   Columns: `Day`, `Month`, `Year`, `Name of Species`

The hotspot ID and date range are defined near the beginning of
`fetch_ferns.py`.

### 3. Bengaluru hotspot report (R / EBD workflow)

Before running the R script, download and extract the appropriate eBird
Basic Dataset (EBD) file and prepare the Bengaluru hotspot Excel file.

Update the input and output paths near the beginning of
`bangalore_hotspots_using_EBD.R`:

-   `ebd_file` -- path to the extracted EBD tab-separated text file
-   `hotspot_file` -- path to the Excel file containing the hotspot list
-   `output_dir` -- folder where the report should be saved

The hotspot Excel file must contain a `locId` column. The script also
uses hotspot fields such as `locName`, `lat`, and `lng`; it includes
`district` when that column is present.

Run the script in R or RStudio:

``` r
source("bangalore_hotspots_using_EBD.R")
```

**Required EBD columns:**

-   `GLOBAL UNIQUE IDENTIFIER`
-   `SAMPLING EVENT IDENTIFIER`
-   `LOCALITY ID`
-   `OBSERVATION DATE`
-   `CATEGORY`
-   `COMMON NAME`
-   `SCIENTIFIC NAME`
-   `OBSERVATION COUNT`

The script filters to the selected hotspot IDs, the configured study
period, and records whose category is `species`. It removes duplicate
records with the same non-empty global unique identifier before
calculating the summaries.

**Generated file:**

-   `Bengaluru_Bird_Statistics_Oct2025_Sep2026.xlsx`
    -   `Hotspot Annual Summary` sheet
    -   `Species Details` sheet
    -   `Overall Statistics` sheet

## Input data

Depending on the workflow, the project uses:

-   eBird API access for the Python scripts
-   An eBird Basic Dataset (EBD) text file for the R workflow
-   A Bengaluru hotspot Excel file containing hotspot IDs and location
    details for the R workflow

The EBD dataset and hotspot input workbook are not created by the R
script. Obtain the dataset from the relevant eBird source and update the
local file paths before running the analysis.

## Important notes and limitations

-   Results depend on the data returned by eBird and the selected study
    period.
-   The Python API workflow and the R EBD workflow use different data
    sources and retrieval methods. Their totals may not match exactly.
-   The Bengaluru Python script requests observations by region and
    date, then groups the returned records by hotspot ID.
-   The R workflow only analyses records whose `LOCALITY ID` matches an
    ID in the supplied hotspot list.
-   A missing observation count is treated as an uncounted record; it is
    not added to the known bird total.
-   The Ferns Residency workbook contains report rows, not a
    pre-calculated annual summary of unique species or total individual
    birds.
-   Check that the study-period EBD release actually covers the full
    requested date range before interpreting the results.
-   Review API errors and the script's completion messages before using
    an output as a final report.

## Suggested repository structure

``` text
bird-statistics-project/
├── README.md
├── get_bengaluru_hotspots.py
├── fetch_ferns.py
├── bangalore_hotspots_using_EBD.R
├── .gitignore
└── data/
    └── (optional input data; do not commit large or restricted datasets)
```

Generated reports and checkpoint data can be stored in separate folders
and excluded from Git if they are large or contain data you do not
intend to publish.

## Suggested `.gitignore`

``` gitignore
# Secrets
.env

# Python
__pycache__/
*.py[cod]
.venv/
venv/

# R
.Rhistory
.RData
.Rproj.user/

# Generated reports
*.xlsx
*.csv

# Downloaded/checkpoint data
ebird_checkpoint/
data/
```

Remove or adjust the report/data entries if you intentionally want to
publish those outputs and have checked that you are allowed to share
them.

## Data source and acknowledgement

Bird-observation data are obtained from **eBird**, a bird-observation
platform developed by the Cornell Lab of Ornithology.

Please follow eBird's data-use terms and attribution requirements for
the API or EBD data source used. Cite the relevant eBird dataset release
and access date in any report or publication based on the analysis.

-   eBird: https://ebird.org/
-   eBird API documentation:
    https://documenter.getpostman.com/view/664302/S1ENwy59
-   eBird Basic Dataset information: https://ebird.org/data/download

## License

Add a license file to this repository if you want to specify how others
may use, modify, or distribute your code. Do not assume that the eBird
data included or accessed by the project are covered by the same code
license.
