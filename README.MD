
# NHS A&E Attendances and Emergency Admissions

This repository contains the prepared dataset used in my data visualisation project exploring changes in A&E demand, emergency admissions and waiting times in England before, during and after the COVID-19 pandemic.

The data cover April 2018 to March 2023, are aggregated at provider level and contain no patient-level information.

## Data preparation

The dataset was prepared using Python by consolidating 60 monthly NHS England CSV files, standardising column names and dates, harmonising regional labels and adding reporting flags.

National total rows were separated to avoid double-counting. Original numerical values were preserved and reconciled against the published monthly totals.

Booked appointment fields are left blank where unavailable before August 2020. Four-hour performance must account for clinical standards trial exemptions.

To reproduce local data preparation steps, first gather the 60 monthly csv files from the linked source below and place them in a `/csv/` directory, the files
should be unmodified with their original filenames intact to preserve data integrity and run the following command at the root of the repo:

```bash
python scripts/prepare_data.py --raw-dir csv --output-dir data
```
Requires Python 3.10+, no external dependencies.

## Data files

| File | Rows | Description |
|---|---:|---|
| `ae_provider_month.csv` | 13,218 | Monthly A&E attendance, emergency admission and waiting-time figures across 270 NHS provider codes |
| `ae_national_month.csv` | 60 | National monthly totals for England over specifcied timeline, retained for validation and reference |

Provider records are uniquely identified by `month` and `org_code`. National records are identified by `month`.

## Columns

**Provider and region**

- `month` : reporting month (`yyyy-mm-dd`)
- `org_code`, `org_name` : provider code and name
- `parent_org_raw` : original NHS regional label
- `region_reported_7`, `region_7` : standardised and harmonised regional labels
- `region_mapping_status` : status of regional harmonisation

**Attendance and waiting times**

- `att_*` : A&E attendances
- `att_booked_*` : separately reported booked attendances
- `over4_*` : attendances exceeding four hours
- `over4_booked_*` : booked attendances exceeding four hours
- `adm_ae_*` : emergency admissions via A&E
- `adm_other` : other emergency admissions
- `dta_4_to_12`, `dta_over12` : waits following a decision to admit, grouped by duration

The suffixes `type1`, `type2` and `other` identify major A&E departments, single-specialty departments and other A&E services respectively.

**Reporting and comparison flags**

- `booked_fields_available` : booked appointment fields available from August 2020
- `crs_trial_exempt` : provider exempt from reporting four-hour breaches during the clinical standards trial
- `type1_attendance_present` : positive Type 1 attendance
- `known_type1_boundary_history` : known organisational boundary changes
- `comparison_cohort` : membership of the restricted 97-trust longitudinal comparison cohort
- `type_mix_review`, `type3_period_caution` : reporting and comparability cautions

Additional diagnostic flags identify inconsistencies between reported attendance, admission and delay counts. Source file, row and schema fields are retained for traceability.
The national dataset (`ae_national_month.csv`) contains the same numerical measures but excludes provider-specific identifiers and above mentioned flags.

## Sources

NHS England. *A&E Attendances and Emergency Admissions* (Monthly Data), April 2018 – March 2023.

https://www.england.nhs.uk/statistics/statistical-work-areas/ae-waiting-times-and-activity/

Contains public sector information licensed under the
[Open Government Licence v3.0](OPEN-GOVERNMENT-LICENCE),
[Online](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).
