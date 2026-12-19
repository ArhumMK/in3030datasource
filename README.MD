# NHS A&E Attendances, Emergency Admissions and Bed Occupancy

This repository contains the prepared datasets used in my data visualisation project exploring changes in A&E demand, emergency admissions, waiting times and hospital bed occupancy in England around the COVID-19 pandemic.

The data cover April 2018 to March 2023, are aggregated at provider level and contain no patient-level information.

## Data preparation

### A&E Attendance Data

The dataset was prepared using Python by consolidating 60 monthly CSV files, standardising column names and dates, harmonising regional labels and adding reporting flags.

National total rows were separated to avoid double-counting. Original numerical values were preserved and reconciled against the published monthly totals.

Booked appointment fields are left blank where unavailable before August 2020. Four-hour performance must account for clinical standards trial exemptions.

To reproduce local data preparation steps, first gather the 60 monthly csv files from the linked source below and place them in a `/csv/` directory, the files
should be unmodified with their original filenames intact to preserve data integrity and run the following command at the root of the repo:

```bash
python scripts/prepare_data.py --raw-dir csv --output-dir data
```
Requires Python 3.10+, no external dependencies.

### Bed Availability Data

The dataset was prepared using Python by consolidating 20 quarterly KH03 spreadsheets and extracting the average daily available and occupied general and acute overnight beds for each provider.

Original numerical values were preserved, national totals were excluded and estimated returns were flagged. Provider totals were reconciled against published England totals.

To reproduce the data preparation, place the 20 original quarterly overnight-bed spreadsheets in csv/beds/ and run:

```bash
python scripts/prepare_beds.py --raw-dir csv/beds --output data/beds_provider_quarter.csv
```

Requires Python 3.10+ and `openpyxl`.

## Data files

| File | Rows | Description |
|---|---:|---|
| `ae_provider_month.csv` | 13,218 | Monthly A&E attendance, emergency admission and waiting-time figures across 270 NHS provider codes |
| `ae_national_month.csv` | 60 | National monthly totals for England over specifcied timeline, retained for validation and reference |
| `beds_provider_quarter.csv` | 3,944 | Quarterly general and acute overnight bed availability and occupancy across 212 NHS provider codes |

A&E provider records are uniquely identified by `month` and `org_code`. Bed records are identified by `quarter_start` and `org_code`. National records are identified by `month`.

The provider datasets can be joined by organisation code and calendar quarter after aggregating the monthly A&E data.

## Columns

### A&E Attendance Data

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

### Bed Availability and Occupancy Data

- `quarter_start` : first day of the calendar quarter (`yyyy-mm-dd`)
- `org_code`, `org_name` : provider code and name
- `provider_quarter_key` : composite identifier combining provider code and quarter
- `available_beds` : average daily available general and acute overnight beds
- `occupied_beds` : average daily occupied general and acute overnight beds
- `estimated_return_flag` : estimated submission identified in the source's data-quality notes
- `source_file`, `source_row` : original spreadsheet filename and row number

Bed counts contain decimal values because they represent published daily averages across each quarter. Occupancy rates are calculated during visualisation.

## Sources

- NHS England. *A&E Attendances and Emergency Admissions* (Monthly Data), April 2018 – March 2023. https://www.england.nhs.uk/statistics/statistical-work-areas/ae-waiting-times-and-activity/
- NHS England. *Bed Availability and Occupancy – KH03* (Quarterly Overnight Bed Data), April 2018 – March 2023. https://www.england.nhs.uk/statistics/statistical-work-areas/bed-availability-and-occupancy/bed-availability-and-occupancy-kh03/

Contains public sector information licensed under the [Open Government Licence v3.0](OPEN-GOVERNMENT-LICENCE), [Online](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).
