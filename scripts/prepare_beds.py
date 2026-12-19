"""Extract general and acute overnight beds from the 20 revised KH03 workbooks.

Python 3.10+; requires openpyxl. Run from a terminal:
python prepare_beds.py --raw-dir <folder> --output beds_provider_quarter.csv
The source directory must contain exactly the 20 relevant quarterly XLSX files.
"""
import argparse
import calendar
import csv
import math
import re
from datetime import date
from pathlib import Path

from openpyxl import load_workbook

FIELDS = (
    "quarter_start", "org_code", "provider_quarter_key", "org_name", "available_beds",
    "occupied_beds", "estimated_return_flag", "source_file", "source_row",
)


def extract_book(path: Path):
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = book["NHS Trust by Sector"]
        header = next(sheet.iter_rows(min_row=15, max_row=15, values_only=True))
        assert (header[1], header[2], header[4], header[5], header[7], header[13]) == (
            "Year", "Period End", "Org Code", "Org Name", "General & Acute", "General & Acute",
        ), f"Unexpected schema in {path.name}"
        assert sheet["G14"].value == "Available" and sheet["M14"].value == "Occupied"
        # Source notes enumerate provider-submitted and NHS-supplied estimates.
        # These are historical flags, including estimates that might subsequently be revised.
        estimated_codes = set()
        estimates_section = False
        for note in book["Data Quality"].iter_rows(max_col=2, values_only=True):
            first, second = note[:2]
            if first is None:
                continue
            first = str(first).strip()
            if "revised" in first.lower():
                estimates_section = False
                continue
            if "estimated" in first.lower() or "estimate was submitted" in first.lower():
                estimates_section = True
                inline_code = re.match(r"^([A-Z0-9]{3})\s", first)
                if inline_code:
                    estimated_codes.add(inline_code.group(1))
            if re.fullmatch(r"[A-Z0-9]{3}", first) and second is not None:
                if estimates_section or "estimated" in str(second).lower():
                    estimated_codes.add(first)
        national = None
        rows = []
        for row_number, r in enumerate(sheet.iter_rows(min_row=16, values_only=True), 16):
            fy, end_month, code, name = r[1], r[2], r[4], r[5]
            if not fy or not end_month:
                continue
            month = list(calendar.month_name).index(end_month)
            assert month in (3, 6, 9, 12)
            year = int(fy.split("-")[0]) + (month == 3)
            quarter = date(year, month - 2, 1).isoformat()
            available, occupied = r[7], r[13]
            assert all(isinstance(v, (int, float)) and math.isfinite(v) for v in (available, occupied))
            assert 0 <= occupied <= available + 1e-8, (path.name, row_number, available, occupied)
            if code is None:
                assert name == "England", (path.name, row_number, name)
                assert national is None
                national = (quarter, available, occupied)
            else:
                assert re.fullmatch(r"[A-Z0-9]{3}", code), (path.name, row_number, code)
                rows.append(dict(zip(FIELDS, (
                    quarter, code, f"{code}|{quarter}", name, available, occupied, int(code in estimated_codes),
                    path.name, row_number,
                ))))
        assert national is not None
        assert estimated_codes <= {row["org_code"] for row in rows}
        assert all(row["quarter_start"] == national[0] for row in rows)
        for field, expected in zip(("available_beds", "occupied_beds"), national[1:]):
            assert math.isclose(math.fsum(row[field] for row in rows), expected, abs_tol=1e-7, rel_tol=0)
        return rows
    finally:
        book.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    files = sorted(args.raw_dir.glob("*.xlsx"))
    assert len(files) == 20, "Expected 20 source workbooks, April 2018 to March 2023."
    rows = [row for f in files for row in extract_book(f)]
    keys = {(r["quarter_start"], r["org_code"]) for r in rows}
    expected_quarters = {date(y, m, 1).isoformat() for y in range(2018, 2024)
                         for m in (1, 4, 7, 10) if date(2018, 4, 1) <= date(y, m, 1) <= date(2023, 1, 1)}
    assert len(rows) == len(keys) == 3944
    assert {r["quarter_start"] for r in rows} == expected_quarters
    assert len({r["org_code"] for r in rows}) == 212
    assert sum(r["available_beds"] == 0 for r in rows) == 663
    assert sum(r["estimated_return_flag"] for r in rows) == 15
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as out:
        writer = csv.DictWriter(out, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(sorted(rows, key=lambda r: (r["quarter_start"], r["org_code"])))
    print(f"Wrote {len(rows)} provider-quarter records to {args.output}")


if __name__ == "__main__":
    main()
