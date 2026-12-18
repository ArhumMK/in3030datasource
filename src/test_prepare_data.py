"""Run against a copy of the actual 60 source files; no changes to originals."""
import argparse
import csv
import shutil
import tempfile
import unittest
from pathlib import Path
import prepare_data as pipeline

RAW = None
RULES = Path(__file__).with_name("audit_rules.json")

class PipelineTests(unittest.TestCase):
    def test_repeatability_and_integrity(self):
        hashes = {p.name: pipeline.sha256(p) for p in RAW.glob("*.csv")}
        with tempfile.TemporaryDirectory() as temp:
            out1, out2 = Path(temp)/"a", Path(temp)/"b"
            report = pipeline.build(RAW,out1,RULES)
            pipeline.build(RAW,out2,RULES)
            for p in out1.iterdir():
                self.assertEqual(p.read_bytes(), (out2/p.name).read_bytes(), p.name)
            self.assertEqual(report["source_rows_with_exact_counts_roundtripped"],13278)
            self.assertEqual(report["monthly_count_field_reconciliations"],912)
            self.assertEqual(report["provider_rows_with_exact_source_metadata_roundtripped"],13218)
            with (out1/"ae_national_month.csv").open(newline="",encoding="utf-8") as f:
                reader = csv.DictReader(f)
                self.assertEqual(reader.fieldnames, pipeline.NATIONAL_FIELDS)
                self.assertTrue(set(pipeline.NATIONAL_METADATA_OMITTED).isdisjoint(reader.fieldnames))
                national = list(reader)
            self.assertEqual(len(national),60)
            self.assertEqual(len({r["month"] for r in national}),60)
            with (out1/"ae_provider_month.csv").open(newline="",encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows),13218)
            self.assertEqual(len({(r["month"],r["org_code"]) for r in rows}),13218)
            self.assertEqual(sum(r["att_booked_type1"] == "" for r in rows),6546)
            self.assertTrue(all(r["att_booked_type1"] != "" for r in rows if r["booked_fields_available"] == "1"))
            self.assertEqual(sum(r["comparison_cohort"] == "1" for r in rows),5820)
            trial = [r for r in rows if r["crs_trial_exempt"] == "1"]
            self.assertEqual(len(trial),658)
            self.assertTrue(all(r["over4_type1"] == "0" for r in trial))
            unresolved = [r for r in rows if r["region_mapping_status"] == "unresolved"]
            self.assertEqual([(r["org_code"],r["month"],r["region_7"]) for r in unresolved],[("AXT02","2019-04-01","")])
            self.assertEqual(hashes,{p.name:pipeline.sha256(p) for p in RAW.glob("*.csv")})

    def corrupt_copy(self, mutate, expected_error):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp)/"raw"
            shutil.copytree(RAW,source)
            mutate(source)
            with self.assertRaisesRegex(ValueError,expected_error):
                pipeline.build(source,Path(temp)/"output",RULES)
            self.assertFalse((Path(temp)/"output"/"ae_provider_month.csv").exists())

    def test_missing_month_fails(self):
        self.corrupt_copy(lambda p: next(p.glob("*.csv")).unlink(), "monthly files")

    def test_changed_header_fails(self):
        def mutate(p):
            file = next(p.glob("*.csv"))
            b = file.read_bytes()
            file.write_bytes(b.replace(b"Org Code", b"Unknown Column", 1))
        self.corrupt_copy(mutate,"unknown header schema")

    def test_changed_count_fails(self):
        def mutate(p):
            file = next(p.glob("*.csv"))
            with file.open(newline="", encoding="utf-8-sig") as f:
                rows = list(csv.reader(f))
            rows[1][4] = str(int(rows[1][4])+1)
            with file.open("w",newline="",encoding="utf-8") as f:
                csv.writer(f).writerows(rows)
        self.corrupt_copy(mutate,"national total mismatch")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir",required=True,type=Path)
    RAW = parser.parse_args().raw_dir.resolve()
    unittest.main(argv=["test_prepare_data.py"],verbosity=2)
