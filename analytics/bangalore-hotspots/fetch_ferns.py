
import os
import time
from datetime import date, timedelta

import requests
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

HOTSPOT_ID = "L6377658"
START_DATE = date(2025, 10, 1)
END_DATE = date(2026, 9, 30)

api_key = os.environ.get("EBIRD_API_KEY")
if not api_key:
    raise SystemExit("API key missing. Set EBIRD_API_KEY first.")

headers = {"X-eBirdApiToken": api_key}
session = requests.Session()
session.headers.update(headers)

wb = Workbook()
ws = wb.active
ws.title = "Historical Bird Reports"
ws.append(["Day", "Month", "Year", "Name of Species"])

for cell in ws[1]:
    cell.font = Font(bold=True, color="FFFFFF")
    cell.fill = PatternFill("solid", fgColor="1F4E78")

current = START_DATE
total = 0

while current <= END_DATE:
    url = (
        "https://api.ebird.org/v2/data/obs/"
        f"{HOTSPOT_ID}/historic/"
        f"{current.year}/{current.month}/{current.day}"
    )

    try:
        response = session.get(
            url,
            params={"maxResults": 10000, "detail": "simple"},
            timeout=30,
        )

        if response.status_code != 200:
            print("ERROR on", current, response.status_code)
            print(response.text[:500])
            raise SystemExit("Stopped to avoid incomplete results.")

        records = response.json()

        for record in records:
            species = record.get("comName")
            if species:
                ws.append([
                    current.day,
                    current.month,
                    current.year,
                    species,
                ])
                total += 1

        print(current.isoformat(), "records:", len(records))

    except requests.RequestException as exc:
        raise SystemExit(f"Request failed on {current}: {exc}")

    current += timedelta(days=1)
    time.sleep(0.25)

# Sort chronologically, then alphabetically within each date.
rows = list(ws.iter_rows(min_row=2, values_only=True))
rows.sort(key=lambda r: (r[2], r[1], r[0], r[3].lower()))

if ws.max_row > 1:
    ws.delete_rows(2, ws.max_row - 1)

for row in rows:
    ws.append(row)

ws.freeze_panes = "A2"
ws.auto_filter.ref = ws.dimensions
for col, width in {"A": 12, "B": 12, "C": 12, "D": 32}.items():
    ws.column_dimensions[col].width = width

output = "Ferns_Residency_Bird_Reports_Oct2025_Sep2026.xlsx"
wb.save(output)

print("Total species-report rows:", total)
print("Excel saved:", os.path.abspath(output))
