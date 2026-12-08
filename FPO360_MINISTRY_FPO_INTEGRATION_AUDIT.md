# Ministry FPO dataset integration audit

Audit date: 2026-12-07  
Source: `All 10k FPOs data.xlsx`, worksheet `20261202_115152 - Copy`  
Scope: read-only Phase A; no workbook, schema, or business-record changes.

## Worktree and project context

- Branch: `feature/finance-phase1`.
- The worktree was already dirty before this audit. It contains unstaged changes to project status/task files, farmer/Village/location APIs and services, frontend forms/pages, tests, migration environment setup, and untracked migration 0019/0020, Gram Panchayat model, LGD Block importer/tests, the Ministry workbook, and geographic source files. Those files were read as existing work and not overwritten.
- The project task queue says the current location work is a checkpoint from 2026-12-03. Its LGD ZIP dry run had unresolved archive-state errors, 506 unresolved District rows, and 15 conflicting duplicate-code groups. Migration 0020 and the GP workflow were not validated on PostgreSQL or applied.
- The configured application database was queried read-only. Alembic revision is `0019`; the database has 3 organizations, 36 states, 770 districts, 0 blocks, and 7 villages. Migration 0020 is pending. No database write or migration was run.
- No standalone 755-FPO import file or 755 operational organizations were found in the repository/database. The three current organizations had no exact registration-number or organization-name match in the workbook. `Fpo_login_id` is not an Organization field; none of the seven existing user emails exactly matched a workbook login ID. The requested 755 reconciliation therefore cannot be represented by the current database snapshot.

## Workbook validation

The workbook was loaded read-only with `openpyxl`; it has one sheet, a header row, and 10,000 data rows. The original file was not modified.

| Measure | Verified result |
|---|---:|
| State names / State Codes | 35 / 35 |
| District names / District Codes | 736 / 740 |
| Block names (raw trimmed values / case-and-space normalized) | 6,713 / 6,707 |
| Block Codes | 7,008 |
| Missing Block Codes | 3 |
| Unique FPO registration numbers | 9,976 |
| Unique FPO login IDs | 10,000 |

Missing non-empty values by field: Block code 3; FPO PAN 16; GSTIN 1,360; office address 2; primary crop 1,618; secondary crop 5,228; CBBO contact person 192; CBBO contact email 1,846; CBBO contact number 192. All other workbook columns had no missing values.

### Geography conflicts and repetitions

- District code `575` maps to Behror (Rajasthan) and Kanyakumari (Tamil Nadu). District codes are not globally unique in this source. District code reuse across different states must be represented with its parent State.
- Eight Block-code groups map to multiple names. Ten Block codes occur under multiple District names; two of those retain the same Block name while the other eight have different names. Repeated Block codes are therefore not safe as global keys. No code/name conflict was found for a repeated code within the same District.
- District names occur in multiple States (five distinct names with parent variation); Block names occur under multiple Districts (229 distinct normalized names). These are valid parent-scoped names and must not be globally deduplicated.
- There are 20 repeated registration-number values affecting 44 rows. In every repeated registration group the workbook records different FPO names and login IDs; where PAN values were supplied they also differed. Keep these records and surface the registration collisions for resolution.
- PAN has 76 duplicate groups affecting 211 rows; GSTIN has 79 duplicate groups affecting 192 rows. Several appear to be repeated mask/placeholder values, so neither identifier should be treated as a unique key without validation.

### Identifier and date checks

- Registration values are all populated. 337 are numeric-only and 176 are at most three characters; these need review as suspicious, not automatic rejection. Thirteen values exceed 30 characters and may be valid co-operative registration formats. There were no literal blank/NA/NULL/zero/dash placeholders.
- All 10,000 incorporation values are valid Excel datetimes spanning 2020-07-02 through 2026-09-17; none is invalid, predates 2000, or is in the future relative to the audit date.
- No duplicate `(registration number, login ID)`, `(name, address, registration number)`, or `(name, state, district, block)` composites were found. There is one duplicate FPO-name group by name alone; the two rows differ by location.

## Existing geography and importer design

- `master_states.state_code` is globally unique and currently stores two-letter abbreviations. All 35 Ministry State Code values differ from the existing 36 state name/code pairs; the Ministry codes cannot be copied into that column without changing the existing code semantics or causing conflicts. Ministry codes need separate provenance/identifier storage or an explicit mapping.
- `master_districts` has no District Code column or uniqueness constraint. Workbook District Codes can be represented only after adding parent-scoped code storage and resolving the State/district mappings.
- Existing exact `(district name, state name)` coverage is 668 of 741 distinct workbook pairs. 73 source pairs do not exactly match the current database labels. Current District rows have no code to validate these mappings. No Blocks exist yet.
- Existing Block model has only name and parent District. Pending migration 0020 adds Ministry/LGD metadata, provenance, and a **globally unique** `lgd_block_code`. The workbook disproves global uniqueness. The appropriate key is parent scoped (at minimum District + Block code); migration 0020 must be revised before it can support this workbook. Migration 0020 also derives from the separate LGD ZIP workflow and is not itself a Ministry workbook importer.
- State/District/Block APIs already provide shared hierarchy selectors. Farmer forms use organization-scoped Villages; the current Organization form still captures State and District as free text. Village form additions for Block and organization-owned Gram Panchayat are in the uncommitted 0019/0020 work. GP/Village data is absent from the Ministry workbook and must remain manually managed per organization.
- Current Organization create/list/update APIs are Super Admin-only; the existing registration-number uniqueness check is in `OrganizationService`. Authenticated State/District/Block lookups are shared. The pending GP APIs allow Super Admin/FPO Admin/Manager writes; the service derives FPO organization scope from the authenticated user's organization and requires explicit organization context for Super Admin. Existing Village service/API paths retain organization scoping.
- Current organization creation is Super Admin-only and checks registration-number uniqueness; it creates an operational Organization directly. The source workbook must therefore remain separate from this workflow, with geographic master initialization and FPO reconciliation kept as separate operations.

## Reconciliation result and blockers

| Measure | Result |
|---|---:|
| Existing organizations available to reconcile | 3 |
| Exact registration-number matches | 0 |
| Exact organization-name matches (uncertain-only fallback) | 0 |
| Exact login-ID-to-user-email matches | 0 |
| Unmatched current organizations | 3 |
| Existing 755-FPO baseline available | No |

The source workbook is suitable as input to a conflict-reporting importer, but not as an instruction to globally upsert codes or to create 10,000 Organizations. A 755-FPO reconciliation cannot be completed until the authoritative existing 755 list/database is identified. The initial geography import also needs a Ministry-to-existing State/District mapping for the 73 unmatched District pairs and explicit decisions for code/name conflicts.

## Phase A disposition

No live database writes were authorized or performed. Implementation follow-up revised the pending migration 0020 before application: Ministry State/District codes are separate from the current State codes, Block code uniqueness is scoped to District, and Organization supports optional State/District/Block references. The original State/District/Block and GP/Village modules remain in use.

## Phase B/C implementation and dry run

- Added `backend/app/services/ministry_fpo_import_service.py` and `backend/scripts/import_ministry_fpos.py`. The CLI is dry-run by default, hashes the workbook, validates all important fields, plans geography only, reconciles existing organizations by registration number then exact login ID to a user email scoped to that organization, and never creates Organizations. Name-only matches are not used.
- The Organization form now selects State, District, and Block from existing master APIs. District and Block selectors are dependent on their parent. Existing text-only Organization locations remain preserved until a master location is selected.
- Revised pending migration 0020 to add nullable Organization geography references, separate Ministry State/District codes, Block provenance including source hash, and parent-scoped Block uniqueness. Gram Panchayats remain manually created and Organization-scoped; the Ministry workbook is not used to populate GP/Village records.
- CLI dry run (`backend` cwd; `--dry-run --summary-only`) against the configured application database is fail-closed: 10,000 source rows; 36 existing States, 770 Districts, 0 Blocks; 6,386 planned Blocks for currently mapped Districts; 73 unresolved schema/State/District errors; 0 code conflicts; and `can_apply=false`. Three rows have missing Block Codes (worksheet rows 2454, 3353, 5727). Full report: `FPO360_MINISTRY_FPO_DRY_RUN.json`.
- Reconciliation report: 3 Organizations found; 0 registration matches; 0 exact user-email/login-ID matches; 3 unmatched; no name-only match used. The 755-FPO authoritative baseline is unavailable in the current repository/database, so the requested 755 match cannot be claimed or imported.
- Existing-vs-source geographic comparison is included for each matched FPO; it reports 0 discrepancies because there are no matches in this database snapshot.
- PostgreSQL migration 0020 test: 1 passed against the positively identified disposable `fpo360_test_finance` database using a UUID temporary schema that was dropped afterward. It verifies parent-scoped Block-code reuse and same-parent duplicate rejection, Ministry-code constraints, Organization geography FKs, and GP uniqueness by Organization. It did not touch the configured application database.
- Full backend suite: 171 passed, 35 skipped, 0 failed, 35 subtests (SQLite/local isolated tests; PostgreSQL-only suites skipped because their test URLs are not configured). Separate PostgreSQL migration test: 1 passed. Frontend `npm run build`: passed TypeScript + Vite; existing 552.87 kB chunk advisory. `git diff --check`: passed.

## Remaining blockers and approval gate

- Current DB remains at Alembic `0019`; migration 0020 was not applied to it. No Block, State, District, Organization, GP, or Village business/master records were imported or modified.
- Dry run cannot be applied until 3 State identity mappings and 73 District pairs are resolved, the 3 missing Block Codes are dispositioned, the schema is upgraded after explicit approval, and a new dry run reports no blocking errors/conflicts. The workbook includes 20 duplicate registration-number values across 44 rows; preserve these and resolve them before any operational FPO creation.
- The 755-FPO baseline/input is missing. Identify the authoritative list before reconciling that operational scope. The existing three Organizations are not the 755 baseline.
- All changes remain uncommitted and unstaged. PostgreSQL migration validation and the dry run do not authorize application DB migration/import; stop for explicit owner approval before either live write.
