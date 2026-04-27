"""
excel_to_contacts.py
====================
Converts an Excel sheet of LinkedIn profile URLs → contacts.json
for use with linkedin-persona-scraper.

Usage:
    pip install openpyxl
    python excel_to_contacts.py yourfile.xlsx

Optional: specify the sheet name if not the first sheet:
    python excel_to_contacts.py yourfile.xlsx --sheet "Sheet2"

The script auto-detects column names. It looks for:
    LinkedIn URL  → linkedin_url, profile url, linkedin, url, profile_url (any case)
    Name          → name, full name, full_name, contact name
    Title         → title, job title, position, role
    Company       → company, company name, organization, org
    Email         → email, email address, work email
    Domain        → domain, company domain, website

Any columns not recognized are ignored.
Output: contacts.json in the same folder as this script.
"""

import argparse
import json
import re
import sys
from pathlib import Path

try:
    import openpyxl
except ImportError:
    print("ERROR: openpyxl not installed. Run: pip install openpyxl")
    sys.exit(1)


# ── Column name aliases ───────────────────────────────────────────────────────

ALIASES = {
    "linkedin_url": [
        "linkedin_url", "linkedin url", "linkedin", "profile url",
        "profile_url", "linkedin profile", "linkedin profile url",
        "url", "profileurl", "linkedin link",
    ],
    "name": [
        "name", "full name", "full_name", "contact name",
        "contact", "person name", "person",
    ],
    "title": [
        "title", "job title", "job_title", "position",
        "role", "designation",
    ],
    "company": [
        "company", "company name", "company_name", "organization",
        "org", "employer", "account", "account name",
    ],
    "email": [
        "email", "email address", "email_address",
        "work email", "work_email", "e-mail",
    ],
    "company_domain": [
        "domain", "company domain", "company_domain",
        "website", "web", "company website",
    ],
}


def _normalize_header(h: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", str(h).strip().lower())


def _map_columns(headers: list[str]) -> dict[str, int]:
    """Return {field_name: column_index} for recognized headers."""
    mapping = {}
    for idx, raw in enumerate(headers):
        norm = _normalize_header(raw)
        for field, aliases in ALIASES.items():
            if norm in aliases and field not in mapping:
                mapping[field] = idx
                break
    return mapping


def _clean_url(val) -> str | None:
    if not val:
        return None
    url = str(val).strip()
    if not url.startswith("http"):
        url = "https://" + url
    # Normalize to https://www.linkedin.com/in/slug/
    m = re.search(r"linkedin\.com/in/([^/?#\s]+)", url)
    if m:
        return f"https://www.linkedin.com/in/{m.group(1)}/"
    return url  # return as-is if not a recognized LinkedIn URL


def convert(xlsx_path: str, sheet_name: str | None = None) -> list[dict]:
    wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
    ws = wb[sheet_name] if sheet_name else wb.active
    rows = list(ws.iter_rows(values_only=True))

    if not rows:
        print("ERROR: Sheet is empty.")
        sys.exit(1)

    headers = [str(h) if h is not None else "" for h in rows[0]]
    col_map = _map_columns(headers)

    if "linkedin_url" not in col_map:
        print("WARNING: Could not find a LinkedIn URL column.")
        print(f"  Headers found: {headers}")
        print("  Rename your URL column to 'LinkedIn URL' and re-run.")
        # Don't exit — still produce output with whatever we have

    contacts = []
    skipped = 0

    for row in rows[1:]:
        if all(cell is None or str(cell).strip() == "" for cell in row):
            continue  # skip blank rows

        def get(field):
            idx = col_map.get(field)
            if idx is None or idx >= len(row):
                return None
            v = row[idx]
            return str(v).strip() if v is not None else None

        linkedin_url = _clean_url(get("linkedin_url"))
        if not linkedin_url:
            skipped += 1
            continue

        contacts.append({
            "name":           get("name") or "",
            "title":          get("title") or "",
            "company":        get("company") or "",
            "company_domain": get("company_domain") or "",
            "linkedin_url":   linkedin_url,
            "email":          get("email") or "",
            "apollo_id":      None,
        })

    print(f"Converted {len(contacts)} contacts ({skipped} rows skipped — no LinkedIn URL).")
    return contacts


def main():
    parser = argparse.ArgumentParser(description="Convert Excel → contacts.json")
    parser.add_argument("xlsx", help="Path to your Excel file (.xlsx)")
    parser.add_argument("--sheet", default=None, help="Sheet name (default: first sheet)")
    parser.add_argument("--out", default="contacts.json", help="Output file (default: contacts.json)")
    args = parser.parse_args()

    if not Path(args.xlsx).exists():
        print(f"ERROR: File not found: {args.xlsx}")
        sys.exit(1)

    contacts = convert(args.xlsx, args.sheet)

    if not contacts:
        print("ERROR: No contacts with LinkedIn URLs found. Check your column headers.")
        sys.exit(1)

    out_path = Path(args.out)
    out_path.write_text(json.dumps(contacts, indent=2, ensure_ascii=False))
    print(f"Saved {len(contacts)} contacts to {out_path.resolve()}")

    # Preview first 3
    print("\nFirst 3 entries:")
    for c in contacts[:3]:
        print(f"  {c['name'] or '(no name)'} | {c['company'] or '(no company)'} | {c['linkedin_url']}")


if __name__ == "__main__":
    main()