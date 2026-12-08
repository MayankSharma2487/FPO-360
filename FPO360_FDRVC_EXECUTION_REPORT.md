# FPO360 Ministry FDRVC execution report

**Status: complete in the confirmed development database.** The migration and the exact FDRVC import were executed after target identity, disposable PostgreSQL migration behavior, and a conflict-free scoped dry run were verified.

## Database and migration

- Running FastAPI process on `127.0.0.1:8001` was confirmed with a live PostgreSQL connection to the same configured target used by the CLI.
- Target: PostgreSQL 18.4, `localhost` / `::1:5432`, database `fpo360`, role `postgres`.
- Alembic revision before import: `0019`; final revision: `0020` (head).
- Migration `0020` adds Ministry State/District identifiers, parent-scoped Block code/provenance fields, Organization State/District/Block foreign keys, and organization-scoped Gram Panchayat ownership/indexes. It is additive; no tables were reset or recreated.
- PostgreSQL migration test: 1 passed on existing disposable `fpo360_test_finance` in a temporary schema; upgrade/downgrade and legacy-row preservation were exercised. No live-database downgrade was run.

## Source and scope

- Workbook: `All 10k FPOs data.xlsx`; sheet `20261202_115152 - Copy`; SHA-256 `7cdedf2d33c283d8b3a5e195f746e3e74b98a696d9c4635fc28bbb29381d860e`.
- Exact agency filter: `Foundation for Development of Rural Value Chains (FDRVC (MoRD-NRLM))`.
- Source rows: 10,000; selected: **755**; unselected: 9,245. All 755 have unique registration numbers and login IDs. No duplicate names, missing Block Codes, invalid dates, or duplicate composite FPO records were found within this scope.
- Final dry run after migration: 755 eligible, 0 excluded, 0 geography errors, 0 conflicts; it proposed 748 Blocks. Importer remains agency-generic through required `--ia-name`.

## District resolution

- Reused all 15 State and 338 District master records. Recorded the Ministry State/District codes without replacing existing state identifiers; District code uniqueness is scoped to State.
- Of the Districts not identical by raw spelling, 8 matched by punctuation/spacing normalization within the already matched State. The remaining 24 used explicit State-code + District-code crosswalk entries in `backend/data/ministry_district_crosswalk.json`. Each target name was checked for exactly one existing District within its State. No fuzzy-only/name-only match was applied.
- Crosswalk identifiers refer to the Government of India Local Government Directory; see the [official LGD catalog](https://data.gov.in/catalog/local-government-directory-lgd).
- No State or District master rows were inserted; no existing identifiers were overwritten.

## Import and database verification

| Result | Count |
|---|---:|
| Source FDRVC rows selected | 755 |
| Existing Organizations matched during import | 0 |
| New Organizations created | 755 |
| Existing Organizations updated | 0 |
| Existing Organizations preserved and unrelated | 3 |
| Organization addresses created in `OrganizationSettings` | 755 |
| State masters inserted / reused | 0 / 15 relevant (36 total) |
| District masters inserted / reused | 0 / 338 relevant (770 total) |
| Blocks inserted / enriched | 748 / 0 |
| Source Organizations found exactly once by registration number | 755 |
| Correct State/District/Block source-code links | 755 |
| Missing geography links / incorrect geography links | 0 / 0 |
| Source rows excluded / unresolved geography | 0 / 0 |

Post-import table totals: 758 Organizations (including 3 pre-existing), 36 States, 770 Districts, 748 Blocks, 7 Villages, 0 Gram Panchayats, and 7 Users. Existing Villages and Users were preserved. No GP, Village, or User rows were created. A repeat dry run plans 0 new Blocks and matches all 755 Organizations, confirming the import is repeatable without duplicate creation.

Verification used the 755 exact FDRVC registration numbers parsed from the workbook and a parameterized PostgreSQL query joining `organizations` to its referenced `master_states`, `master_districts`, `master_blocks`, and `organization_settings`. Actual result: 755 source registrations, 755 distinct/unique Organization matches, 0 missing matches, 0 duplicate DB matches, 755 exact State/District/Block code links, 0 incorrect links, 0 missing FKs, and 755 non-empty address settings. Aggregate query returned `fpo360`, `::1:5432`, revision `0020`, and totals listed above.

The verification query shape was:

```sql
SELECT o.registration_number, o.state_id, s.ministry_state_code,
       o.district_id, d.ministry_district_code,
       o.block_id, b.lgd_block_code, os.address
FROM organizations AS o
LEFT JOIN master_states AS s ON s.id = o.state_id
LEFT JOIN master_districts AS d ON d.id = o.district_id
LEFT JOIN master_blocks AS b ON b.id = o.block_id
LEFT JOIN organization_settings AS os ON os.organization_id = o.id
WHERE o.registration_number = ANY(:fdrvc_registration_numbers);
```

The bound parameter contained the 755 workbook registration numbers. The query returned 755 rows and the code-link comparisons above all matched. The target totals query returned revision `0020`; Organizations 758, States 36, Districts 770, Blocks 748, Villages 7, Gram Panchayats 0, Users 7.

## Field coverage and source quality

- `FPO Name`, registration number, PAN and GSTIN map to existing Organization fields. State/District/Block links use existing foreign keys and shared masters. `FPO_Office_Address` maps to `OrganizationSettings.address`; non-empty existing addresses would be preserved.
- Source values missing in this agency subset: PAN 3, GSTIN 130, Primary crop 77, Secondary crop 279, CBBO contact email 60. The source also contains 3 repeated PAN groups and 5 repeated GSTIN groups; no rows were removed for those repeats.
- No existing database destination was found for IA Name, Date Of Incorporation, Primary_crop, Secondary_crop, CBBO Name, CBBO Unique ID, CBBO Contact Person, CBBO Contact Email, or CBBO Contact No. `Fpo_login_id` is used only to match an existing Organization-scoped User email; it is not persisted and no login accounts/passwords were invented. These fields are explicitly reported by the importer rather than silently mapped elsewhere.

## Verification results

- Ministry importer tests: 14 passed (included in the full backend run).
- Full backend suite: **172 passed, 35 skipped, 0 failed**, with 35 subtests. The skipped tests are environment-gated PostgreSQL suites; tests using SQLite fixtures do not prove PostgreSQL behavior.
- Dedicated PostgreSQL migration test: **1 passed** on the disposable database/schema above.
- Frontend production build: passed (`tsc` and Vite). Existing advisory: minified JS chunk is 552.87 kB (>500 kB).
- API liveness: `http://127.0.0.1:8001/` returned `FPO360 ERP API Running` after migration/import.
- `git diff --check`: passed.

## Files created or updated for this Ministry integration

- Updated importer/service and tests: `backend/app/services/ministry_fpo_import_service.py`, `backend/scripts/import_ministry_fpos.py`, `backend/tests/test_ministry_fpo_import.py`.
- Added explicit geography crosswalk: `backend/data/ministry_district_crosswalk.json`.
- Reused prepared migration `backend/migrations/versions/0020_lgd_blocks_and_organization_gram_panchayats.py` and its PostgreSQL test `backend/tests/test_ministry_fpo_migration_postgres.py`; related State, District, Block, Organization model/schema/service and Organization-form changes remain in the existing worktree.
- Updated task/status documentation and generated dry-run/execution verification reports.

All changes remain uncommitted. Pre-existing unrelated changes were preserved. No remaining blocker prevents use of the imported FDRVC Organizations in this development database.
