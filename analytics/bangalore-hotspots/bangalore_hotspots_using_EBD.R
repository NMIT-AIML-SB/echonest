
# Bengaluru Urban + Rural Bird Statistics
# Study period: October 2025 to September 2026

packages <- c("data.table", "readxl", "openxlsx")

for (p in packages) {
  if (!requireNamespace(p, quietly = TRUE)) {
    install.packages(p)
  }
}

library(data.table)
library(readxl)
library(openxlsx)

# 1. File paths
ebd_file <- paste0(
  "C:/Users/Acer/Downloads/",
  "ebd_IN-KA_202510_202609_smp_relSep-2026/",
  "ebd_IN-KA_202510_202609_smp_relSep-2026.txt"
)

hotspot_file <- paste0(
  "C:/Users/Acer/OneDrive/Desktop/",
  "Bengaluru_Urban_Rural_Hotspots.xlsx"
)

output_dir <- "C:/Users/Acer/OneDrive/Desktop"

# 2. Study period
start_date <- as.Date("2025-10-01")
end_date <- as.Date("2026-09-30")

# 3. Read hotspot list
hotspots <- as.data.table(read_excel(hotspot_file))

hotspots[, locId := trimws(as.character(locId))]
hotspots <- hotspots[!is.na(locId) & locId != ""]
hotspots <- unique(hotspots, by = "locId")

hotspot_ids <- hotspots$locId

cat("Hotspots loaded:", nrow(hotspots), "\n")

# 4. Read required eBird data
required_cols <- c(
  "GLOBAL UNIQUE IDENTIFIER",
  "SAMPLING EVENT IDENTIFIER",
  "LOCALITY ID",
  "OBSERVATION DATE",
  "CATEGORY",
  "COMMON NAME",
  "SCIENTIFIC NAME",
  "OBSERVATION COUNT"
)

header <- names(fread(
  ebd_file,
  sep = "\t",
  nrows = 0,
  showProgress = FALSE
))

missing_cols <- setdiff(required_cols, header)

if (length(missing_cols) > 0) {
  stop(paste("Missing columns:", paste(missing_cols, collapse = ", ")))
}

ebd <- fread(
  ebd_file,
  sep = "\t",
  select = required_cols,
  colClasses = "character",
  showProgress = TRUE
)

cat("EBD rows loaded:", nrow(ebd), "\n")

# 5. Filter by hotspot, date and species category
ebd[, `LOCALITY ID` := trimws(`LOCALITY ID`)]
ebd[, obs_date := as.Date(`OBSERVATION DATE`)]

ebd <- ebd[
  `LOCALITY ID` %chin% hotspot_ids &
    !is.na(obs_date) &
    obs_date >= start_date &
    obs_date <= end_date &
    tolower(trimws(CATEGORY)) == "species"
]

cat("Matching records:", nrow(ebd), "\n")

# 6. Remove duplicate observation GUIDs
has_guid <- !is.na(ebd$`GLOBAL UNIQUE IDENTIFIER`) &
  trimws(ebd$`GLOBAL UNIQUE IDENTIFIER`) != ""

with_guid <- unique(
  ebd[has_guid],
  by = "GLOBAL UNIQUE IDENTIFIER"
)

without_guid <- ebd[!has_guid]

ebd <- rbindlist(
  list(with_guid, without_guid),
  use.names = TRUE
)

# 7. Convert observation counts to numbers
ebd[, bird_count := suppressWarnings(
  as.numeric(trimws(`OBSERVATION COUNT`))
)]

ebd[, unknown_count := is.na(bird_count) | bird_count < 0]

# 8. Calculate distinct species per hotspot
species_data <- unique(
  ebd[
    !is.na(`SCIENTIFIC NAME`) &
      trimws(`SCIENTIFIC NAME`) != "",
    .(
      `Hotspot ID` = `LOCALITY ID`,
      `Scientific Name` = trimws(`SCIENTIFIC NAME`),
      `Common Name` = trimws(`COMMON NAME`)
    )
  ]
)

species_summary <- species_data[
  ,
  .(`Number of Species` = uniqueN(`Scientific Name`)),
  by = "Hotspot ID"
]

# 9. Calculate bird count and observation records
count_summary <- ebd[
  ,
  .(
    `Bird Count` = sum(bird_count[!unknown_count], na.rm = TRUE),
    `Uncounted Records` = sum(unknown_count),
    `Observation Records` = .N,
    `Unique Checklists` = uniqueN(
      `SAMPLING EVENT IDENTIFIER`[
        !is.na(`SAMPLING EVENT IDENTIFIER`) &
          trimws(`SAMPLING EVENT IDENTIFIER`) != ""
      ]
    )
  ),
  by = .(`Hotspot ID` = `LOCALITY ID`)
]

# 10. Prepare hotspot details
hotspot_details <- hotspots[
  ,
  .(
    `Hotspot ID` = locId,
    `Hotspot Name` = locName,
    District = if ("district" %in% names(hotspots)) {
      as.character(district)
    } else {
      NA_character_
    },
    Latitude = lat,
    Longitude = lng
  )
]

# 11. Combine all hotspot statistics
result <- merge(
  hotspot_details,
  species_summary,
  by = "Hotspot ID",
  all.x = TRUE
)

result <- merge(
  result,
  count_summary,
  by = "Hotspot ID",
  all.x = TRUE
)

number_cols <- c(
  "Number of Species",
  "Bird Count",
  "Uncounted Records",
  "Observation Records",
  "Unique Checklists"
)

for (col in number_cols) {
  result[is.na(get(col)), (col) := 0]
}

result[, `Study Period` := "October 2025 to September 2026"]

setcolorder(
  result,
  c(
    "District",
    "Hotspot ID",
    "Hotspot Name",
    "Latitude",
    "Longitude",
    "Study Period",
    "Number of Species",
    "Bird Count",
    "Observation Records",
    "Uncounted Records",
    "Unique Checklists"
  )
)

setorder(result, District, `Hotspot Name`)

# 12. Overall statistics
overall_species <- uniqueN(species_data$`Scientific Name`)
overall_bird_count <- sum(
  count_summary$`Bird Count`,
  na.rm = TRUE
)

overall_observations <- sum(
  count_summary$`Observation Records`
)

cat("\nOVERALL RESULTS\n")
cat("Total hotspots:", nrow(result), "\n")
cat("Hotspots with records:", sum(result$`Number of Species` > 0), "\n")
cat("Overall distinct species:", overall_species, "\n")
cat("Overall reported bird count:", overall_bird_count, "\n")
cat("Overall observation records:", overall_observations, "\n")

# 13. Export Excel reports
write.xlsx(
  list(
    "Hotspot Annual Summary" = as.data.frame(result),
    "Species Details" = as.data.frame(species_data),
    "Overall Statistics" = data.frame(
      Metric = c(
        "Study Period",
        "Total Hotspots",
        "Hotspots with Records",
        "Overall Distinct Species",
        "Overall Reported Bird Count",
        "Overall Observation Records"
      ),
      Value = c(
        "October 2025 to September 2026",
        nrow(result),
        sum(result$`Number of Species` > 0),
        overall_species,
        overall_bird_count,
        overall_observations
      )
    )
  ),
  file = file.path(
    output_dir,
    "Bengaluru_Bird_Statistics_Oct2025_Sep2026.xlsx"
  ),
  overwrite = TRUE
)

cat("\nREPORT GENERATED SUCCESSFULLY!\n")