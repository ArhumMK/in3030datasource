"""Lossless count extraction for the audited NHS monthly A&E dataset.
Requires Python 3.9+ (standard library only). No downloads or repository writes.
"""
import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

META = ["Period", "Org Code", "Parent Org", "Org name"]
TYPES = ["Type 1", "Type 2", "Other A&E Department"]
SUFFIXES = ["type1", "type2", "other"]
KEYS = {
    "att": ["att_" + s for s in SUFFIXES],
    "booked": ["att_booked_" + s for s in SUFFIXES],
    "over4": ["over4_" + s for s in SUFFIXES],
    "booked_over4": ["over4_booked_" + s for s in SUFFIXES],
    "dta": ["dta_4_to_12", "dta_over12"],
    "admissions": ["adm_ae_type1", "adm_ae_type2", "adm_ae_other", "adm_other"],
}
COUNTS = [field for group in KEYS.values() for field in group]
BOOKED = KEYS["booked"] + KEYS["booked_over4"]
END_HEADERS = [
    "Patients who have waited 4-12 hs from DTA to admission",
    "Patients who have waited 12+ hrs from DTA to admission",
    "Emergency admissions via A&E - Type 1",
    "Emergency admissions via A&E - Type 2",
    "Emergency admissions via A&E - Other A&E department",
    "Other emergency admissions",
]
OLD_KEYS = KEYS["att"] + KEYS["over4"] + KEYS["dta"] + KEYS["admissions"]
OLD_HEADER = META + ["Number of A&E attendances " + s for s in TYPES] + ["Number of attendances over 4hrs " + s for s in TYPES] + END_HEADERS
MIDDLE_HEADER = META + ["A&E attendances " + s for s in TYPES] + ["Attendances over 4hrs " + s for s in ["Type 1", "Type 2", "Other Department"]] + END_HEADERS
NEW_HEADER = (
    META + ["A&E attendances " + s for s in TYPES]
    + ["A&E attendances Booked Appointments " + s for s in ["Type 1", "Type 2", "Other Department"]]
    + ["Attendances over 4hrs " + s for s in ["Type 1", "Type 2", "Other Department"]]
    + ["Attendances over 4hrs Booked Appointments " + s for s in ["Type 1", "Type 2", "Other Department"]]
    + END_HEADERS
)
SCHEMAS = {
    tuple(OLD_HEADER): ("2018_19_to_2019_20", OLD_KEYS),
    tuple(MIDDLE_HEADER): ("2020_apr_to_jul", OLD_KEYS),
    tuple(NEW_HEADER): ("2020_aug_onwards", COUNTS),
}
BASE_FIELDS = [
    "month", "org_code", "org_name", "parent_org_raw", "period_raw",
    "source_file", "source_row", "source_schema", "booked_fields_available",
] + COUNTS
FLAGS = [
    "region_reported_7", "region_7", "region_mapping_status",
    "type1_attendance_present", "crs_trial_exempt", "known_type1_boundary_history",
    "comparison_cohort", "type_mix_review", "type3_period_caution",
    "dta_exceeds_ae_admissions", "dta_exceeds_all_admissions",
    "ae_admissions_with_zero_attendance",
]
PROVIDER_FIELDS = BASE_FIELDS + FLAGS
# The original total row labels are not meaningful organisation dimensions.
# They remain in the immutable sources and can be recovered with source_file/source_row.
NATIONAL_METADATA_OMITTED = ["org_code", "org_name", "parent_org_raw", "period_raw"]
NATIONAL_FIELDS = [field for field in BASE_FIELDS if field not in NATIONAL_METADATA_OMITTED] + ["type3_period_caution"]

def require(condition, message):
    if not condition:
        raise ValueError(message)

def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def month_of(period):
    return datetime.strptime(period.strip().upper(), "MSITAE-%B-%Y").date().replace(day=1).isoformat()

def month_sequence(start, end):
    y, m = [int(x) for x in start.split("-")[:2]]
    while True:
        v = f"{y:04d}-{m:02d}-01"
        if v > end:
            break
        yield v
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)

def sum_fields(row, fields):
    # Only for validation/metadata; missing legacy booked fields remain blank in exported data.
    return sum(int(row[k]) for k in fields if row[k] != "")

def attendance(row, suffix):
    return sum_fields(row, ["att_" + suffix, "att_booked_" + suffix])

def is_trial(row, rules):
    m, c = row["month"], row["org_code"]
    if not rules["crs_trial_start"] <= m <= rules["crs_trial_end"]:
        return False
    codes = set(rules["crs_trial_codes_through_september_2020"])
    if m >= rules["crs_dorset_successor_start"]:
        codes.remove(rules["crs_dorset_predecessor"])
        codes.add(rules["crs_dorset_successor"])
    return c in codes

def read_sources(raw_dir, rules):
    records, totals, sources = [], [], {}
    expected = set(month_sequence(rules["study_start"], rules["study_end"]))
    observed = set()
    files = sorted(raw_dir.glob("*.csv"))
    require(len(files) == len(expected), f"Expected {len(expected)} monthly files, found {len(files)}")
    for path in files:
        sources[path.name] = {"sha256": sha256(path)}
        with path.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            header = tuple(next(reader))
            require(header in SCHEMAS, f"{path.name}: unknown header schema")
            schema, keys = SCHEMAS[header]
            local, national = [], []
            for number, raw in enumerate(reader, start=2):
                where = f"{path.name}, CSV row {number}"
                require(len(raw) == len(header), f"{where}: unexpected width")
                require(all(re.fullmatch(r"[0-9]+", x) for x in raw[4:]), f"{where}: missing, negative or non-integer count")
                # Source strings and integer provenance/flags coexist in each record.
                record: dict[str, str | int] = {field: "" for field in COUNTS}
                # Preserve exact numeric strings, as well as all four original metadata fields.
                record.update(zip(keys, raw[4:]))
                record.update(period_raw=raw[0], org_code=raw[1], parent_org_raw=raw[2], org_name=raw[3],
                              source_file=path.name, source_row=number, source_schema=schema,
                              booked_fields_available=int("att_booked_type1" in keys))
                if raw[3].strip().upper() == "TOTAL":
                    national.append(record)
                else:
                    require(raw[1] and raw[1] == raw[1].strip(), f"{where}: blank or padded organisation code")
                    require(raw[3].strip(), f"{where}: blank organisation name")
                    record["month"] = month_of(raw[0])
                    local.append(record)
            require(len(national) == 1 and local, f"{path.name}: expected one total and provider rows")
            months = {str(r["month"]) for r in local}
            require(len(months) == 1, f"{path.name}: inconsistent month")
            month = months.pop()
            require(month in expected and month not in observed, f"{path.name}: unexpected/duplicate month {month}")
            observed.add(month)
            expected_schema = "2018_19_to_2019_20" if month < "2020-04-01" else "2020_apr_to_jul" if month < "2020-08-01" else "2020_aug_onwards"
            require(schema == expected_schema, f"{path.name}: unexpected schema for {month}")
            total = national[0]
            total["month"] = month
            require(len({r["org_code"] for r in local}) == len(local), f"{path.name}: duplicate provider key")
            for key in keys:
                require(sum(int(r[key]) for r in local) == int(total[key]), f"{path.name}: national total mismatch in {key}")
            # Not a repair: mark/fail on an unexpected inequality affecting within-4h calculations.
            for r in local:
                for s in SUFFIXES:
                    require(int(r["over4_" + s]) <= int(r["att_" + s]), f"{path.name}: breaches exceed attendance: {r['org_code']} {s}")
                    if r["booked_fields_available"]:
                        require(int(r["over4_booked_" + s]) <= int(r["att_booked_" + s]), f"{path.name}: booked breaches exceed booked attendance: {r['org_code']} {s}")
            sources[path.name].update(month=month, schema=schema, provider_rows=len(local), count_fields=len(keys))
            records.extend(local)
            totals.append(total)
    require(observed == expected, "Missing study month(s)")
    return records, totals, sources

def attach_metadata(records, totals, rules):
    months = set(month_sequence(rules["study_start"], rules["study_end"]))
    positive_months = defaultdict(set)
    observed_codes = set()
    boundary_codes = {c for ev in rules["known_type1_boundary_events"] for c in ev["codes"]}
    trial_codes = set(rules["crs_trial_codes_through_september_2020"]) | {rules["crs_dorset_successor"]}
    for r in records:
        c, m = r["org_code"], r["month"]
        observed_codes.add(c)
        if attendance(r, "type1") > 0:
            positive_months[c].add(m)
    require(boundary_codes | trial_codes <= observed_codes, "Audit rules reference absent provider code")
    continuous = {c for c, dates in positive_months.items() if dates == months}
    cohort = continuous - boundary_codes - trial_codes
    for r in records:
        c, m = r["org_code"], r["month"]
        raw = r["parent_org_raw"].strip()
        require(raw in rules["region_labels"], f"Unrecognised parent region {raw!r}")
        region = rules["region_labels"][raw]
        r["region_reported_7"] = region
        r["region_7"] = region
        r["region_mapping_status"] = "label_harmonised"
        for override in rules["region_overrides"]:
            if c in override["codes"] and override["start"] <= m <= override["end"]:
                require(region == override["original_region"], f"Region override unexpectedly conflicts with {c} {m}")
                r["region_7"] = override["region"]
                r["region_mapping_status"] = "fixed_footprint_override"
        for exception in rules["region_unresolved"]:
            if c == exception["code"] and m == exception["month"]:
                r["region_7"] = ""
                r["region_mapping_status"] = "unresolved"
        r["type1_attendance_present"] = int(attendance(r, "type1") > 0)
        r["crs_trial_exempt"] = int(is_trial(r, rules))
        if r["crs_trial_exempt"]:
            require(r["type1_attendance_present"] and sum_fields(r, KEYS["over4"]+KEYS["booked_over4"]) == 0, f"Trial rule conflicts with source record {c} {m}")
        r["known_type1_boundary_history"] = int(c in boundary_codes)
        r["comparison_cohort"] = int(c in cohort)
        r["type_mix_review"] = int(any(c == e["code"] and e["start"] <= m <= e["end"] for e in rules["type_mix_review"]))
        r["type3_period_caution"] = int(m >= rules["type3_period_caution_start"])
        dta = sum_fields(r, KEYS["dta"])
        admissions_ae = sum_fields(r, KEYS["admissions"][:3])
        admissions_all = sum_fields(r, KEYS["admissions"])
        r["dta_exceeds_ae_admissions"] = int(dta > admissions_ae)
        r["dta_exceeds_all_admissions"] = int(dta > admissions_all)
        r["ae_admissions_with_zero_attendance"] = int(admissions_ae > 0 and sum_fields(r, KEYS["att"]+KEYS["booked"]) == 0)
    for r in totals:
        r["type3_period_caution"] = int(r["month"] >= rules["type3_period_caution_start"])
    return continuous, cohort, boundary_codes, trial_codes

def write_csv(path, fields, records):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)

def check_roundtrip(raw_dir, output_paths, sources):
    """Verify every count and provider metadata against the exported CSVs and raw sources."""
    written = {}
    for path in output_paths:
        is_national = path.name == "ae_national_month.csv"
        with path.open(encoding="utf-8", newline="") as f:
            exported = csv.DictReader(f)
            require(exported.fieldnames == (NATIONAL_FIELDS if is_national else PROVIDER_FIELDS),
                    f"Unexpected output schema: {path.name}")
            for r in exported:
                key = (r["source_file"], int(r["source_row"]))
                require(key not in written, f"Duplicate exported provenance key {key}")
                written[key] = (r, is_national)
    checked = 0
    for name, src in sources.items():
        path = raw_dir / name
        require(sha256(path) == src["sha256"], f"Source bytes changed: {name}")
        with path.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            schema, keys = SCHEMAS[tuple(next(reader))]
            for number, original in enumerate(reader, start=2):
                exported = written.pop((name, number), None)
                require(exported is not None, f"Lost row: {name} {number}")
                record, is_national = exported
                require(is_national == (original[3].strip().upper() == "TOTAL"),
                        f"Provider/total classification mismatch: {name} {number}")
                require(record["month"] == src["month"], f"Output month mismatch: {name} {number}")
                require(record["source_schema"] == schema, f"Output schema mismatch: {name} {number}")
                require(original[4:] == [record[k] for k in keys], f"Count round-trip mismatch: {name} {number}")
                if not is_national:
                    restored = [record[k] for k in ["period_raw", "org_code", "parent_org_raw", "org_name"]]
                    require(original[:4] == restored, f"Provider metadata round-trip mismatch: {name} {number}")
                require(all(record[k] == "" for k in COUNTS if k not in keys), f"Unavailable source field populated: {name} {number}")
                checked += 1
    require(not written, "Unexpected exported records")
    return checked

def build(raw_dir, output_dir, rules_path):
    require(raw_dir.is_dir(), f"Source directory not found: {raw_dir}")
    require(raw_dir.resolve() != output_dir.resolve(), "Output directory must differ from raw source directory")
    rules = json.loads(rules_path.read_text(encoding="utf-8"))
    records, totals, sources = read_sources(raw_dir, rules)
    continuous, cohort, boundary, trial = attach_metadata(records, totals, rules)
    records.sort(key=lambda r: (r["month"], r["org_code"]))
    totals.sort(key=lambda r: r["month"])
    # QA expectations specific to the independently reviewed 60 input files.
    flags = {k: sum(r[k] for r in records) for k in FLAGS if k not in ("region_reported_7", "region_7", "region_mapping_status")}
    region_counts = Counter(r["region_mapping_status"] for r in records)
    trials_by_month = Counter(r["month"] for r in records if r["crs_trial_exempt"])
    expected_trial_months = set(month_sequence(rules["crs_trial_start"], rules["crs_trial_end"]))
    require(set(trials_by_month) == expected_trial_months and set(trials_by_month.values()) == {14}, "Unexpected CRS trial month coverage")
    require((len(records), len(totals), len({r["org_code"] for r in records}), len(continuous), len(cohort)) == (13218, 60, 270, 120, 97), "Unexpected audited cohort/row counts")
    require((flags["crs_trial_exempt"], flags["comparison_cohort"], flags["dta_exceeds_ae_admissions"], flags["dta_exceeds_all_admissions"], flags["ae_admissions_with_zero_attendance"]) == (658,5820,69,59,155), "Unexpected audited flag counts")
    require((region_counts["fixed_footprint_override"], region_counts["unresolved"]) == (92,1), "Unexpected region exception counts")
    output_dir.mkdir(parents=True, exist_ok=True)
    provider_path = output_dir / "ae_provider_month.csv"
    national_path = output_dir / "ae_national_month.csv"
    write_csv(provider_path, PROVIDER_FIELDS, records)
    write_csv(national_path, NATIONAL_FIELDS, [{k: r[k] for k in NATIONAL_FIELDS} for r in totals])
    checked = check_roundtrip(raw_dir, [provider_path,national_path], sources)
    coverage = []
    for t in totals:
        count = sum(attendance(r,"type1") for r in records if r["month"] == t["month"] and r["comparison_cohort"])
        coverage.append(count / attendance(t, "type1") * 100)
    report = {
        "study_start": rules["study_start"], "study_end": rules["study_end"],
        "provider_rows": len(records), "national_rows": len(totals),
        "distinct_provider_codes": len({r["org_code"] for r in records}),
        "source_schema_file_counts": dict(Counter(v["schema"] for v in sources.values())),
        "monthly_count_field_reconciliations": sum(s["count_fields"] for s in sources.values()),
        "source_rows_with_exact_counts_roundtripped": checked,
        "provider_rows_with_exact_source_metadata_roundtripped": len(records),
        "national_metadata_fields_omitted": NATIONAL_METADATA_OMITTED,
        "legacy_booked_field_blank_rows": sum(not r["booked_fields_available"] for r in records),
        "continuous_type1_codes": len(continuous),
        "continuous_type1_known_boundary_codes": sorted(continuous & boundary),
        "continuous_type1_crs_codes": sorted(continuous & trial),
        "comparison_cohort_codes": sorted(cohort),
        "comparison_cohort_monthly_type1_coverage_percent_range": [round(min(coverage),4),round(max(coverage),4)],
        "region_mapping_status_counts": dict(region_counts),
        "diagnostic_flag_row_counts": flags,
        "inputs": sources,
        "audit_rules_sha256": sha256(rules_path),
        "outputs_sha256": {p.name: sha256(p) for p in [provider_path,national_path]},
    }
    report_path = output_dir / "validation_report.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"PASS: {len(records):,} provider rows + {len(totals)} national rows; {checked:,} exact count-row round trips; {report['monthly_count_field_reconciliations']} totals reconciled.")
    print(f"PASS: {len(cohort)} comparison providers; {flags['crs_trial_exempt']} exempt trial rows; {region_counts['fixed_footprint_override']} region overrides; {region_counts['unresolved']} unresolved region.")
    return report

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, required=True, help="Directory containing the 60 original NHS CSVs")
    parser.add_argument("--output-dir", type=Path, required=True, help="Separate directory for generated CSVs and QA report")
    parser.add_argument("--rules", type=Path, default=Path(__file__).with_name("audit_rules.json"))
    args = parser.parse_args()
    try:
        build(args.raw_dir, args.output_dir, args.rules)
    except (ValueError, OSError, KeyError) as exc:
        parser.exit(1, f"FAILED: {exc}\n")
