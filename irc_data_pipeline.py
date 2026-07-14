"""
IRC Financial Data Pipeline
===========================
Extracts key financial figures from IRC's audited consolidated financial
statements (PDF) and from a previously-built dashboard (HTML, for years
whose source PDFs are not available in this run), then merges everything
into a single FY2019-FY2025 dataset.

Two extraction paths, by necessity:
  1. PDF extraction (pdfplumber + regex) for years where the source PDF
     is available: FY2019 (+FY2018 comparative), FY2023 (+FY2022 comparative).
  2. HTML extraction (regex on embedded Chart.js data arrays) for years
     whose original PDFs weren't available in this session but whose
     figures were already extracted from PDFs in an earlier session:
     FY2020, FY2021, FY2024, FY2025.

Every merged row records its `source` so it's clear which figures came
from a fresh PDF parse and which were carried over from prior extraction.
"""

import re
import ast
from pathlib import Path

import pandas as pd
import pdfplumber

UPLOADS = Path("/mnt/user-data/uploads")
OUTPUTS = Path("/mnt/user-data/outputs")


# ---------------------------------------------------------------------------
# PDF extraction
# ---------------------------------------------------------------------------

NUM_TOKEN = re.compile(r"\(?-?[\d,]+\)?|—")


def _parse_numbers(fragment: str) -> list[float]:
    """Turn a line fragment like '$ 1,362,967 1,405,236' into [1362967, 1405236].
    Handles thousands separators, parenthesized negatives, and em-dash-as-zero.
    """
    values = []
    for tok in NUM_TOKEN.findall(fragment):
        if tok == "—":
            values.append(0.0)
            continue
        negative = tok.startswith("(") and tok.endswith(")")
        cleaned = tok.strip("()").replace(",", "")
        if not cleaned:
            continue
        val = float(cleaned)
        values.append(-val if negative else val)
    return values


def _find_line_values(page_text: str, label: str) -> tuple[float, float]:
    """Find the line that starts with `label` (and is not a longer label that
    happens to share the same prefix, e.g. 'Total net assets' vs 'Total net
    assets without donor restrictions'), and return its last two numbers as
    (current_year_value, prior_year_value) -- IRC's statements consistently
    put the current-year Total and prior-year Total as the final two figures
    on each line.
    """
    for raw_line in page_text.split("\n"):
        line = raw_line.strip()
        if not line.startswith(label):
            continue
        rest = line[len(label):]
        # Guard against a longer label sharing this prefix, e.g. "Total net
        # assets" matching the start of "Total net assets without donor
        # restrictions". Check the first non-space character, not rest[0]
        # (which is usually just the space before the next word/number).
        rest_stripped = rest.lstrip()
        if rest_stripped[:1].isalpha():
            continue
        vals = _parse_numbers(rest)
        if len(vals) >= 2:
            return vals[-2], vals[-1]
    raise ValueError(f"Could not locate line starting with: {label!r}")


# Line labels are consistent across both IRC PDFs (FY2019 and FY2023 filings).
ACTIVITIES_LABELS = {
    "total_revenue": "Total operating revenues",
    "total_expense": "Total operating expenses",
    "grants_contracts": "Grants and contracts (notes 8 and 12)",
    "contributions": "Contributions (note 12)",
    "program_expense": "Total program services",
}
BALANCE_SHEET_LABELS = {
    "cash": "Cash and cash equivalents (notes 8, 9, and 11)",
    "net_assets": "Total net assets",
}


def extract_pdf_years(pdf_path: Path, activities_page: int, balance_page: int,
                       current_year: int, prior_year: int) -> dict[int, dict]:
    """Extract both the current and prior fiscal year from one IRC PDF."""
    with pdfplumber.open(pdf_path) as pdf:
        activities_text = pdf.pages[activities_page].extract_text()
        balance_text = pdf.pages[balance_page].extract_text()

    current, prior = {}, {}
    for field, label in ACTIVITIES_LABELS.items():
        cur_val, pri_val = _find_line_values(activities_text, label)
        current[field], prior[field] = cur_val, pri_val
    for field, label in BALANCE_SHEET_LABELS.items():
        cur_val, pri_val = _find_line_values(balance_text, label)
        current[field], prior[field] = cur_val, pri_val

    current["source"] = f"PDF extraction ({pdf_path.name})"
    prior["source"] = f"PDF extraction, comparative column ({pdf_path.name})"
    return {current_year: current, prior_year: prior}


# ---------------------------------------------------------------------------
# HTML extraction (years without a source PDF in this session)
# ---------------------------------------------------------------------------

def extract_html_years(html_path: Path) -> dict[int, dict]:
    """Pull the embedded Chart.js data arrays out of the FY2020-FY2025
    dashboard HTML and reshape them into the same per-year field structure
    the PDF extractor produces.
    """
    text = html_path.read_text(encoding="utf-8")

    def grab_array(varname: str):
        m = re.search(rf"const {varname}\s*=\s*(\[[^\]]*\])\s*;", text)
        if not m:
            raise ValueError(f"Could not find array '{varname}' in {html_path.name}")
        return ast.literal_eval(m.group(1))

    years = [int(y.replace("FY", "")) for y in grab_array("YEARS")]
    revenue = grab_array("revenue")
    expense = grab_array("expense")
    grants = grab_array("grants")
    contrib = grab_array("contrib")
    program_expense = grab_array("programExp")
    cash = grab_array("cash")
    net_assets = grab_array("netAssets")

    out = {}
    for i, yr in enumerate(years):
        out[yr] = {
            "total_revenue": revenue[i],
            "total_expense": expense[i],
            "grants_contracts": grants[i],
            "contributions": contrib[i],
            "program_expense": program_expense[i],
            "cash": cash[i],
            "net_assets": net_assets[i],
            "source": f"Carried over from prior-session PDF extraction, via {html_path.name}",
        }
    return out


# ---------------------------------------------------------------------------
# Merge + derived metrics
# ---------------------------------------------------------------------------

def build_dataset(years_data: dict[int, dict]) -> pd.DataFrame:
    rows = []
    for year in sorted(years_data):
        d = years_data[year]
        revenue, expense = d["total_revenue"], d["total_expense"]
        program_expense = d["program_expense"]
        rows.append({
            "Fiscal_Year": f"FY{year}",
            "Total_Revenue_000": revenue,
            "Total_Expense_000": expense,
            "Grants_Contracts_000": d["grants_contracts"],
            "Contributions_000": d["contributions"],
            "Other_Revenue_000": revenue - d["grants_contracts"] - d["contributions"],
            "Program_Expense_000": program_expense,
            "Operating_Margin_Pct": round((revenue - expense) / revenue * 100, 2),
            "Program_Services_Pct": round(program_expense / expense * 100, 2),
            "Cash_000": d["cash"],
            "Total_Net_Assets_000": d["net_assets"],
            "Months_Cash_Coverage": round(d["cash"] / (expense / 12), 2),
            "Source": d["source"],
        })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    years_data: dict[int, dict] = {}

    # 1. PDF extraction — FY2023 filing (covers FY2023 + FY2022 comparative)
    fy23_pdf = UPLOADS / "FY23_Auditd_Financial_Statment.pdf"
    years_data.update(
        extract_pdf_years(fy23_pdf, activities_page=4, balance_page=3,
                           current_year=2023, prior_year=2022)
    )

    # 2. PDF extraction — FY2019 filing (covers FY2019 + FY2018 comparative;
    #    FY2018 is extracted but dropped below since it's outside FY2019-2025)
    fy19_pdf = UPLOADS / "f078947l-1a19internationalrescuecommitteesacr-fy2019financialstatement.pdf"
    years_data.update(
        extract_pdf_years(fy19_pdf, activities_page=5, balance_page=4,
                           current_year=2019, prior_year=2018)
    )

    # 3. HTML extraction — FY2020, FY2021, FY2024, FY2025 (no source PDF
    #    available in this session; figures were extracted from PDFs earlier)
    dashboard_html = UPLOADS / "IRC_Financial_Dashboard_FY2020-FY2025.html"
    years_data.update(extract_html_years(dashboard_html))

    # Keep only FY2019-FY2025
    years_data = {y: v for y, v in years_data.items() if 2019 <= y <= 2025}

    df = build_dataset(years_data)

    OUTPUTS.mkdir(parents=True, exist_ok=True)
    csv_path = OUTPUTS / "irc_financials_fy2019_fy2025.csv"
    xlsx_path = OUTPUTS / "irc_financials_fy2019_fy2025.xlsx"
    df.to_csv(csv_path, index=False)
    df.to_excel(xlsx_path, index=False, sheet_name="FY2019-2025")

    print(df.to_string(index=False))
    print(f"\nSaved: {csv_path}")
    print(f"Saved: {xlsx_path}")
    return df


if __name__ == "__main__":
    main()
