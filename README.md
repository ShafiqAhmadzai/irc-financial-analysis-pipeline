# IRC Financial Analysis (FY2019–FY2025)

A Python pipeline that extracts, merges, and visualizes seven years of International Rescue Committee (IRC) audited consolidated financial statements.

## Why I built this

I previously worked as a Finance Officer at an international NGO in Kabul, across humanitarian sectors. This project applies that background to a real dataset — IRC's own KPMG-audited financial statements — to practice building a full pipeline from raw PDF documents to a merged, analyzable dataset and an interactive visualization.

## What it does

`irc_data_pipeline.py`:
- Parses IRC's audited PDF financial statements using `pdfplumber` and regex to extract key line items (total revenue, total expense, grants & contracts, contributions, program expenses, cash, net assets) for both the current and prior fiscal year in each filing.
- Merges all seven fiscal years (FY2019–FY2025) into a single dataset using `pandas`, computing derived metrics: operating margin %, program services ratio, and months of cash coverage.
- Outputs the merged dataset as CSV and Excel.

`index.html`:
- An interactive dashboard (Chart.js) built from the merged dataset — year-toggle filtering across all trend charts, plus a side-by-side comparison ledger for any two fiscal years.
- **[Live version](https://shafiqahmadzai.github.io/irc-financial-analysis-pipeline/)**

## Files

| File | Description |
|---|---|
| `irc_data_pipeline.py` | Extraction + merge pipeline (Python) |
| `irc_financials_fy2019_fy2025.csv` | Merged dataset (CSV) |
| `irc_financials_fy2019_fy2025.xlsx` | Merged dataset (Excel) |
| `index.html` | Interactive dashboard — [live here](https://shafiqahmadzai.github.io/irc-financial-analysis-pipeline/) |

## Data source

International Rescue Committee, Inc. and Subsidiaries — Consolidated Financial Statements, FY2019 and FY2023 filings (with FY2018/FY2022 comparatives), audited by KPMG LLP. Publicly available financial disclosures.

## Running the pipeline

```bash
pip install pdfplumber pandas openpyxl
python irc_data_pipeline.py
```

Requires the source PDFs to be present locally (paths configured at the top of the script).
