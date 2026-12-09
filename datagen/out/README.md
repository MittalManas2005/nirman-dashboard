# Synthetic data for Nirmaan One

> **ALL DATA IN THIS FOLDER IS SYNTHETIC.** Names are sampled from generic lists, phone numbers are random,
> Aadhaar-like numbers start with the reserved fake prefix `00` (real Aadhaar never starts with 0 or 1)
> and emails use `example.*` domains. Nothing here describes a real person.

Generated with `python -m datagen.generate --seed <seed> --n 3000`. Timeline as of **2025-06-30**.

## Files

| File | What it is |
|---|---|
| `truth/persons.csv` | Ground-truth people (never loaded into the app DB). `eligible_for` is the true next-stage label, `tags` lists planted traps. |
| `truth/source_to_person.csv` | Every portal row -> true `person_id` (blank for junk rows) with per-record noise tags. Evaluation only. |
| `truth/stats.json` | Counts of people, records and planted edge cases. |
| `portals/school_portal_2022.xlsx` | School Portal snapshot as of 2022-06-30 (title rows, merged cells, Excel date cells and serials, numeric phones, totals row). |
| `portals/school_portal_2024.csv` | School Portal export as of the timeline date. Students active in 2022 re-appear with the **same Student ID** and an updated status. Uses different headers (`Name of Student`, `Father's Name`, `Parent Mobile No.`). |
| `portals/skills_portal_batchA.xlsx` | Skills Portal, batches starting before 2023. |
| `portals/skills_portal_batchB.csv` | Skills Portal, batches from 2023. Some phones in scientific notation (unrecoverable -> invalid phone warning). |
| `portals/hiring_portal_2025.xlsx` | Hiring Portal. Age only (no DOB), no guardian, no village; `City` is the work location. |
| `scans/forms/*.png`, `scans/registers/*.png` | Scanned paper records (see `datagen/scans.py`). |
| `scans/ocr_ground_truth.json` | Expected extraction per image (MockOcrEngine + OCR accuracy test). |
| `config/column_mappings.json` | Expected header -> canonical field mapping per file. |

## Portal schemas

- **School Portal**: `Student ID` (`SCH-` + 6 digits), name, `Gender (M/F)`, `DOB` (dd/mm/yyyy, Excel dates/serials), `Class`, school, father/guardian, village, district, guardian mobile, attendance, grade, admission date, status (`Studying`/`Passed Out`/`Dropout`), exit date, academic year. No email, own phone or Aadhaar.
- **Skills Portal**: `Candidate ID` (`SKL` + 5 digits), name, sex, DOB (`yyyy-mm-dd` and `dd-mm-yy` mixed), mobile, email, qualification, course, batch, certified, score, free-text address, Aadhaar (sometimes), guardian name (under-18s only), batch start/end, status (`Ongoing`/`Completed`/`Dropped`).
- **Hiring Portal**: `Applicant Ref` (`IH-YYYY-NNNN`), name, **age**, gender, phone 1/2, email, highest education, employer, designation, salary band, date of joining, city, retention status (`Active`/`Retained 12M`/`Left`), exit date.

## Record counts

| File | Rows |
|---|---|
| hiring_portal_2025.xlsx | 584 |
| school_portal_2022.xlsx | 1503 |
| school_portal_2024.csv | 1220 |
| skills_portal_batchA.xlsx | 863 |
| skills_portal_batchB.csv | 680 |

People: **3000**, source rows: **4850**, people in 2+ portals: **960**.

## Planted edge cases (section 12.6)

| # | Edge case | Required | Planted | How to find it in truth |
|---|---|---|---|---|
| 1 | Sibling pairs (same guardian, phone, village; different name and DOB) that must NOT merge | 40 | 494 | `persons.csv` same `household_id`, different `dob` |
| 1 | Twin pairs (same guardian, phone, village and DOB) that must NOT merge | 15 | 18 | `twin_of` column / tag `twin` |
| 2 | Groups of unrelated people with identical or near-identical names in the same district | 30 | 36 | `name_group` column / tag `same_name` |
| 3 | People whose phone changed across portals (name + DOB + guardian still agree) | 60 | 70 | tag `phone_changed`, `new_phone` column |
| 4 | People with no overlapping contact fields across portals (only name, age, place connect them) | 25 | 30 | tag `no_contact_overlap` |
| 5 | Hiring records with age only whose school/skills record has an exact DOB | 20 | 450 | every hiring row is tagged `age_only` |
| 6 | Married-name changes (surname differs in later portals) | 15 | 18 | tag `married_name_change` |
| 7 | People eligible for the next stage and not yet enrolled | 100 | 792 | `eligible_for` column |

## Other noise (per record, probabilistic)

- Name variation (35%): transliteration variants (Lakshmi/Laxmi, Mohammed/Mohd/Md, ...), typos, initials, token order swap, honorifics (Kum., Smt, Master), ALL CAPS, extra spaces, middle name dropped. Tags `name_*`.
- DOB errors (12%): day/month swapped, year off by one, wrong day, year only, or replaced by an age (`15 yrs`). Tags `dob_*`.
- Phone noise (20%): `+91 98450 12345` / `098450-12345` formatting, missing, one-digit typo. Tags `phone_*`.
- Guardian name variation (25%) incl. `S/o` prefixes, and missing (5%).
- Place spelling variants (25%: Mysuru/Mysore, Bengaluru/Bangalore, Tumkur/Tumakuru, village variants) and village omitted (8%).
- Gender missing (3%), education inconsistent (5%).
- Duplicates within a portal (83 rows, tag `duplicate_in_portal`): same person, new portal ID, re-drawn noise.
- Junk rows (45 rows, tag `junk`): blank names, test entries, fake phones (`9999999999`, `1234567890`).
- Spreadsheet messiness: title rows above the header, blank rows, merged title and District cells, trailing totals row, phones stored as numbers / scientific notation, mixed date formats, stray whitespace.

## Journey archetypes

| Archetype | People |
|---|---|
| IH_ONLY | 120 |
| SA_ELIGIBLE_SD | 240 |
| SA_ONLY | 1140 |
| SA_SD | 510 |
| SA_SD_IH | 210 |
| SD_ELIGIBLE_IH | 120 |
| SD_IH | 240 |
| SD_ONLY | 420 |
