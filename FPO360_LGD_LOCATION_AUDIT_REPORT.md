# FPO360 LGD Location Master Audit Report

Audit date: 2026-12-03
Scope: read-only repository and source-data audit

## 1. Executive Summary

- The supplied LGD corpus contains **60 files in 15 ZIP archives**. The ZIPs cover West Bengal, Uttar Pradesh, Odisha, Uttarakhand, Telangana, Rajasthan, Maharashtra, Madhya Pradesh, Karnataka, Jharkhand, Jammu and Kashmir, Chhattisgarh, Bihar, Assam, and Arunachal Pradesh.
- The four source categories were parsed as Microsoft Office 2003 XML spreadsheets stored with `.xls` names. All 60 members opened and parsed successfully; no ZIP extraction or XML parse failure was found.
- Parsed source rows: **552 district**, **5,230 block**, **541,120 village**, and **549,213 village-to-Local-Body mapping** rows, for **1,096,115 total source rows**.
- Across the 15 files:
  - District: **487 unique District Codes**
  - Block: **4,944 unique Block Codes**
  - Village: **511,598 unique Village Codes**
  - Village mapping: **511,597 distinct Village Codes**
  - Local Body: **166,599 distinct Local Body Codes**
- The corpus proves coverage of the 15 named state archives only. It does **not** prove coverage of all Indian states or Union Territories.
- The files contain no State master file and no State Code column in the district source. State coverage must therefore be established from the archive/source naming and manually/externally verified LGD State codes; it is **NOT VERIFIED** from these files.
- FPO360 already has State, District, Block, Gram Panchayat, and operational Village concepts. State/District/Block are central models. Gram Panchayats were not in migration 0003; migration 0019 prepares a central GP table and nullable village hierarchy references.
- The configured application database was read-only-verified at Alembic revision **0018**. Migration 0019 is prepared in source but not applied and is beyond the configured database head.
- Current village implementation is organization-scoped and FPO operational. Its current duplicate rule is case-insensitive village-name uniqueness within Gram Panchayat, plus a database unique constraint; it does not add organization_id to that constraint. This is a significant implementation gap against the required FPO-scoped rule.
- There is no GP or LGD mapping importer and no LGD codes in the central State/District/Block/GP models. The existing `scripts/import_locations.py` and `data/locations.csv` are a small, non-LGD, commit-per-row CSV utility.
- No database or source records were modified. The report was derived from read-only archive parsing and read-only repository inspection.

## 2. Repository Structure and Architecture

### Backend

- FastAPI application: [backend/app/main.py](D:/fpo360/backend/app/main.py:1)
- SQLAlchemy session and base:
  - [backend/app/database/database.py](D:/fpo360/backend/app/database/database.py)
  - [backend/app/database/base.py](D:/fpo360/backend/app/database/base.py)
- Master-location models:
  - [backend/app/models/master_state.py](D:/fpo360/backend/app/models/master_state.py)
  - [backend/app/models/master_district.py](D:/fpo360/backend/app/models/master_district.py)
  - [backend/app/models/master_block.py](D:/fpo360/backend/app/models/master_block.py)
  - [backend/app/models/master_gram_panchayat.py](D:/fpo360/backend/app/models/master_gram_panchayat.py)
- Operational village model: [backend/app/models/village.py](D:/fpo360/backend/app/models/village.py)
- There is a duplicate legacy [backend/app/models/villages.py](D:/fpo360/backend/app/models/villages.py). The active migration environment and repositories/services import `app.models.village`, as evidenced in [backend/migrations/env.py](D:/fpo360/backend/migrations/env.py:22) and [backend/app/services/village_service.py](D:/fpo360/backend/app/services/village_service.py:4). The legacy module is not the active location implementation.
- Repositories:
  - [backend/app/repositories/master_location_repository.py](D:/fpo360/backend/app/repositories/master_location_repository.py)
  - [backend/app/repositories/village_repository.py](D:/fpo360/backend/app/repositories/village_repository.py)
- Services:
  - [backend/app/services/master_location_service.py](D:/fpo360/backend/app/services/master_location_service.py)
  - [backend/app/services/village_service.py](D:/fpo360/backend/app/services/village_service.py)
- API and schemas:
  - [backend/app/api/masters.py](D:/fpo360/backend/app/api/masters.py)
  - [backend/app/api/villages.py](D:/fpo360/backend/app/api/villages.py)
  - [backend/app/schemas/master_location.py](D:/fpo360/backend/app/schemas/master_location.py)
  - [backend/app/schemas/village.py](D:/fpo360/backend/app/schemas/village.py)
- Authentication and role dependencies: [backend/app/auth/dependencies.py](D:/fpo360/backend/app/auth/dependencies.py)

### Organization tenancy

Organizations own villages and farmers through `organization_id` foreign keys. The active [Organization model](D:/fpo360/backend/app/models/organization.py:1) has a `villages` relationship. Central State/District/Block/GP tables have no `organization_id` and are shared.

### Frontend

- Village page: [frontend/src/pages/Villages.tsx](D:/fpo360/frontend/src/pages/Villages.tsx)
- Village form and dependent selectors: [frontend/src/components/VillageForm.tsx](D:/fpo360/frontend/src/components/VillageForm.tsx)
- Location API calls: [frontend/src/services/locationService.ts](D:/fpo360/frontend/src/services/locationService.ts)
- Village API calls: [frontend/src/services/villageService.ts](D:/fpo360/frontend/src/services/villageService.ts)
- Farmer village selector: [frontend/src/components/FarmerForm.tsx](D:/fpo360/frontend/src/components/FarmerForm.tsx)

### Project governance

- Repository rules: [AGENTS.md](D:/fpo360/AGENTS.md)
- Historical status: [PROJECT_STATUS.md](D:/fpo360/PROJECT_STATUS.md)
- Task state: [TASKS.md](D:/fpo360/TASKS.md)
- Architecture decisions: [DECISIONS.md](D:/fpo360/DECISIONS.md)
- Roadmap: [ROADMAP.md](D:/fpo360/ROADMAP.md)
- Historical architecture context: [docs/architecture/FPO360_CURRENT_ARCHITECTURE_AUDIT.md](D:/fpo360/docs/architecture/FPO360_CURRENT_ARCHITECTURE_AUDIT.md)

## 3. Existing Location Implementation

| Question | Verified result | Evidence |
|---|---|---|
| State master exists | Yes | `MasterState`, `master_states` |
| District master exists | Yes | `MasterDistrict`, `master_districts` |
| Block master exists | Yes | `MasterBlock`, `master_blocks` |
| Gram Panchayat master exists | Prepared in migration 0019; migration 0018 is the live head | `MasterGramPanchayat` and 0019 |
| Village master exists | Operational organization-scoped table named `villages` | `Village` model |
| Central or organization-scoped | State/District/Block/GP are central. Villages are organization-scoped | Foreign keys and `organization_id` |
| Relationships | Foreign keys for active hierarchy | [Village model](D:/fpo360/backend/app/models/village.py:10) |
| Multiple FPOs can maintain separate GP/Village records | GP table has no org scope. Village table is org-scoped | 0019 and organization FK |
| Uniqueness | GP name unique by block. Village name currently unique by Gram Panchayat only | 0019 constraints |
| LGD codes stored | **No** in these models/migrations | No LGD code columns found |
| LGD importer exists | No | Only non-LGD CSV utility |
| Seed/import process | [locations.csv](D:/fpo360/backend/data/locations.csv) plus [import_locations.py](D:/fpo360/backend/scripts/import_locations.py) | Not LGD; commits per row |
| Frontend screens | Villages and Farmers | Village and Farmer forms |

Specific implementation evidence:

- State: [master_state.py](D:/fpo360/backend/app/models/master_state.py:5) defines unique `state_name` and unique nullable `state_code`.
- District: [master_district.py](D:/fpo360/backend/app/models/master_district.py:7) has `district_name` and required `state_id`.
- Block: [master_block.py](D:/fpo360/backend/app/models/master_block.py:7) has `block_name` and required `district_id`.
- GP: [migration 0019](D:/fpo360/backend/migrations/versions/0019_farmer_land_and_village_hierarchy.py:30) creates `master_gram_panchayats(block_id, gram_panchayat_name)` with `uq_gp_block_name`.
- Village: [migration 0019](D:/fpo360/backend/migrations/versions/0019_farmer_land_and_village_hierarchy.py:84) creates hierarchical nullable FKs and `uq_village_gp_name`.
- Tenant isolation: [village_service.py](D:/fpo360/backend/app/services/village_service.py:77) forces non-Super Admin organization IDs to the current organization.
- Hierarchy validation: [village_service.py](D:/fpo360/backend/app/services/village_service.py:28) validates State/District/Block/GP parent relationships before create/update.
- Legacy compatibility: text fields `state`, `district`, and `block` remain in [village.py](D:/fpo360/backend/app/models/village.py:19); migration 0019 explicitly does not backfill legacy values.

## 4. Database and Migration Analysis

Migration history relevant to location data:

- `0002` — adds initial villages.
- `0003` — creates central state/district/block masters.
- `0019` — prepares GP and village hierarchy references, checks, and indexes.

The source migration list has revisions `0001` through `0019`; the configured database read-only result is `0018 (head)`. Migration `0019` is therefore **prepared, not applied**.

Existing and prepared constraints:

- Central state name and state code unique in `master_states`.
- Central district and block tables currently lack explicit district LGD code, district census code, block LGD code, block version, or local-name fields.
- GP `uq_gp_block_name` on `(block_id, gram_panchayat_name)`.
- Village `uq_village_gp_name` on `(gram_panchayat_id, village_name)`.
- Village hierarchy index on state/district/block/GP.
- Village organization FK is ON DELETE CASCADE.
- Master references use ON DELETE RESTRICT for GP, block, district, and state relationships.

Important gap: the active village unique constraint does not include `organization_id`. It will prevent two FPOs from creating the same village name in the same GP even if the requirement is FPO-local uniqueness. The intended rule requires `(organization_id, gram_panchayat_id, lower(village_name))`.

## 5. LGD Source Files Inventory

All archive members are Excel 2003 XML spreadsheets despite the `.xls` extension. They contain UTF-8 declarations and XML spreadsheet namespaces.

| State ZIP | District | Block | Village | Mapping | Parse result |
|---|---:|---:|---:|---:|---|
| WB.zip | 25 | 347 | 41,007 | 41,417 | Parsed |
| UP.zip | 77 | 828 | 65,531 | 65,530 | Parsed |
| ODISHA.zip | 32 | 316 | 51,802 | 51,804 | Parsed |
| UK.zip | 15 | 97 | 17,345 | 17,348 | Parsed |
| TELANGANA.zip | 35 | 623 | 11,452 | 16,826 | Parsed |
| RAJASTHAN.zip | 43 | 384 | 52,599 | 52,808 | Parsed |
| MAHARASHTRA.zip | 38 | 354 | 44,933 | 45,181 | Parsed |
| MP.zip | 57 | 315 | 57,504 | 57,504 | Parsed |
| KARNATAK.zip | 33 | 239 | 30,777 | 30,780 | Parsed |
| JHARKHAND.zip | 26 | 266 | 32,739 | 32,946 | Parsed |
| JK.zip | 22 | 287 | 6,860 | 7,917 | Parsed |
| CHHATISGARH.zip | 35 | 149 | 20,652 | 20,652 | Parsed |
| BIHAR.zip | 40 | 539 | 48,929 | 49,394 | Parsed |
| ASSAM.zip | 37 | 243 | 29,495 | 29,553 | Parsed |
| ARUNACHAL.zip | 37 | 243 | 29,495 | 29,553 | Parsed |

All ZIP members:

| Source file pattern | Entity | Original state archives | File format |
|---|---|---|---|
| `districtofSpecificState*.xls` | District | 15 | Excel 2003 XML |
| `blockofspecificState*.xls` | Block | 15 | Excel 2003 XML |
| `villageofSpecificState*.xls` | Village | 15 | Excel 2003 XML |
| `villageGramPanchayatMapping*.xls` | Village-to-LB mapping | 15 | Excel 2003 XML |

## 6. LGD Data Profiling Results

### District columns

`S. No.`, `District Code`, `District Version`, duplicate English/local `District Name` columns, `Census 2001 Code`, `Census 2011 Code`.

- 552 rows
- 487 unique District Codes
- 54 duplicate extra rows
- 0 duplicate codes with different names
- 1 duplicate name with different codes
- Missing: 30 District Codes, 15 District Name English/local first instances, 40 local-name instances, 30 versions, 125 Census 2001 codes, 41 Census 2011 codes

### Block columns

`District Code`, `District Name`, `Block Code`, `Block Version`, duplicate English/local `Block Name` columns.

- 5,230 rows
- 4,944 unique Block Codes
- 260 duplicate extra rows
- 0 duplicate codes with different names
- 175 duplicate names with different codes
- Missing: 30 Block Codes, 15 English names, 3,786 local names, 30 versions, 30 District Codes, 15 District Names

### Village columns

`District Code`, `District Name`, `Sub-District Code`, `Sub-District Name`, `Village Code`, `Village Version`, `Village Name`, local `Village Name`, `Village Status`, `Census 2001 Code`, `Census 2011 Code`, `Remark`.

- 541,120 rows
- 511,598 unique Village Codes
- 29,511 duplicate extra rows
- 0 duplicate codes with different names
- 50,655 duplicate names with different codes
- Missing: 29 Village Codes, 29 Census 2011, 33,424 Census 2001, 29 Sub-District codes, 29 Status values, 29 versions, and 541,120 Remarks
- Local village-name column: 395,104 blank values

### Mapping columns

`District Code/Name/Census`, `Subdistrict Code/Name/Census`, `Village Code/Name/Census`, `Local Body Code/Name`.

- 549,213 rows
- 511,597 distinct Village Codes
- 166,599 distinct Local Body Codes
- 29,569 duplicate extra rows
- 0 duplicate codes with different names
- 50,655 duplicate names with different codes
- Missing: 43558 Local Body Codes and 43543 Local Body Names
- Missing: 52185 District Census 2001, 9311 District Census 2011, 61418 Subdistrict Census 2001, 33756 Village Census 2001

## 7. Data Quality Issues

Verified issues:

- District Code blank in 30 district rows.
- Block Code blank in 30 block rows.
- Village Code blank in 29 village and 29 mapping rows.
- Subdistrict Code blank in 29 mapping/village rows.
- Local Body Code blank on 43,558 mapping rows and Local Body Name blank on 43,543.
- Remark is blank for all 541,120 village rows.
- Local village-name fields are mostly blank: 40/552 district local names, 3786/5230 block local names, 395104/541120 village local names.
- Census 2001 and Census 2011 fields contain blanks.
- 54 exact district duplicate extras, 260 block duplicate extras, 29,511 village duplicate extras, and 29,569 mapping duplicate extras.
- Duplicate names across different village/local-body codes are prevalent, with 50,655 village names having multiple codes.
- 5,759 villages have more than one Local Body.
- 32,922 distinct mapping villages have no Local Body code.
- 1 village master code is absent from the mapping data.
- Mapping contains no extra Village Code absent from the village master.
- Census 2011 values for Village Code matched in both master and mapping with no conflicts found.

The exact duplicate extras may include legitimate source repetitions across boundaries or files. They must not be silently deduplicated before official conflict review.

## 8. Verified Entity Relationships

- District source is linked to its archive's state name only by filename/ZIP label. State Code cannot be established from the current data.
- District Code and name relationships exist as source fields, but central district records cannot be loaded with a State LGD code until the state mapping is supplied.
- Mapping and village data agree on **511,597 Village Codes** in both sets, except one village-master code absent from mapping.
- Mapping Subdistrict Codes:
  - 4,507 distinct codes
  - 4,944 distinct Block master codes
  - 2,953 overlap with Block Code
  - 1,554 Subdistrict Codes do not occur as Block Codes
- Therefore, **Sub-District Code is not equivalent to Block Code for 1,554 distinct mapping subdistrict codes**. It cannot be assumed that they are identical.
- Mapping villages may have multiple Local Bodies. 5,759 villages have this condition.
- 32,922 distinct mapping villages have no Local Body code.
- The mapping is a reference/reconciliation dataset, not an authoritative operational hierarchy.

## 9. Proposed ERP Data Model

Reuse existing models; do not redesign unrelated modules.

### Central/shared

- `MasterState`: retain, add official LGD state code already reserved by `state_code`.
- `MasterDistrict`: add district LGD code/version, English/local names, and census 2001/2011 fields if approved.
- `MasterBlock`: add block/subdistrict LGD code/version, English/local names, and district FK already present.
- `MasterGramPanchayat`: use migration 0019 GP table; add LGD code/version/local name fields only if approved.

### FPO operational

- `Village`: remain organization-scoped.
- Replace the cross-FPO unique constraint with `(organization_id, gram_panchayat_id, lower(village_name))`.
- Keep text fields for backward compatibility and legacy records.
- Keep nullable master FKs so existing villages remain valid.
- GP operational records may also need organization scope if implementation requires FPO-managed GP records. The current `master_gram_panchayats` table is not organization-scoped and must not be repurposed if central/shared GP is the settled model. The intended decision needs to distinguish central LGD GP reference data from FPO-managed GP.

### New reference dataset

Potential tables:

- LGD import batch/audit table.
- LGD Village-to-Local-Body mapping table preserving all possible many-to-many rows.
- LGD source version/reference metadata.
- Entity LGD code fields or a generic external-code table.

No GP-to-village mapping should be imposed onto `Village.gram_panchayat_id` automatically. It remains a reconciliation reference.

### Required constraints

- Unique state LGD code; state name remains unique.
- Unique district LGD code with source/version considerations.
- Unique block LGD code.
- GP `(block_id, gram_panchayat_name)`.
- Village `(organization_id, gram_panchayat_id, normalized_name)`.
- Village code uniqueness if a global operational code remains desired.
- Mapping should allow multiple rows for same Village and Local Body, but reject exact duplicate batch rows.

## 10. Importer Design

Recommended importer is a read-only dry-run-first, transaction-bounded command/service fitting existing SQLAlchemy architecture.

Required behavior:

- Open each ZIP and identify one of four exact entity/member categories.
- Parse Excel 2003 XML and supported future CSV/XLSX formats.
- Strip BOM, normalize headers, and preserve both English and local names explicitly.
- Keep original source code, version, census codes, and remark text.
- Reject missing/invalid required entity codes or parent codes by row; report rather than silently auto-correct.
- Detect exact duplicate rows, code/name conflicts, and cross-file parent gaps.
- Resolve official State/District/Block relationships before central insert.
- Add/update central master records only by LGD code; never overwrite an existing code silently.
- Preserve source versions and reject unexplained downgrades/conflicts.
- Leave GP and Village operational data untouched.
- Import mapping as append/reconciliation reference rows, not as automatic hierarchy changes.
- Use one transaction per import batch or entity stage, with rollback and import summary.
- Support dry-run, row-level errors, counts, warnings, and idempotent reruns.
- Log batch/source/member filename/hash, row counts, and applied/rejected/conflict counts.

No existing importer API should be invented unless a future architecture request adds it.

## 11. Frontend Impact

Existing Village form already loads State/District/Block/GP cascades using [locationService.ts](D:/fpo360/frontend/src/services/locationService.ts). The backend accepts hierarchy IDs and validates all parent relationships.

Required future changes:

- Keep central State/District/Block cascading.
- Correct GP creation/selection if GP is FPO-managed; do not load central master GP where FPO operational GP is intended.
- Keep legacy text labels and show unmapped/legacy records, as the current form does.
- Update Village uniqueness/error handling to report organization + GP duplicate conflicts.
- Add a no-LGD-auto-verify indicator for FPO records.
- Preserve existing Village records and allow Super Admin organization context.
- Farmer form remains village-ID based and does not need replacement; it should continue to use organization-scoped villages.

Frontend files likely affected:

- [VillageForm.tsx](D:/fpo360/frontend/src/components/VillageForm.tsx)
- [Villages.tsx](D:/fpo360/frontend/src/pages/Villages.tsx)
- [locationService.ts](D:/fpo360/frontend/src/services/locationService.ts)
- [villageService.ts](D:/fpo360/frontend/src/services/villageService.ts)
- [FarmerForm.tsx](D:/fpo360/frontend/src/components/FarmerForm.tsx)

## 12. Security and Multi-Tenancy Considerations

- Central LGD masters must not expose organization data or accept organization-scoped writes.
- Village and future FPO GP records must remain organization-scoped.
- Super Admin can explicitly select organization; non-Super Admin users must remain bound to their organization.
- Master endpoints are authenticated but do not currently include explicit role restrictions beyond authentication.
- Village API has role restrictions and organization filtering.
- Future LGD imports must require privileged role and audited service access.
- Mapping reference data is central and read-only for normal FPO users.
- No source or database secret data was exposed or copied into the report.

## 13. Testing Strategy

Required future tests:

- Model/FK tests for every central and operational relationship.
- Organization-scoped duplicate tests for GP and Village names.
- Cross-FPO Village duplicate allowance.
- Hierarchy mismatch tests.
- LGD importer unit tests for XML/CSV/XLSX, BOM/encoding, header normalization, blank fields, duplicates, and versions.
- Import rollback and idempotency tests.
- Mapping many-to-many tests.
- No-LGD-verification default tests.
- Subdistrict/Block inequality tests.
- Missing village and missing LB mapping tests.
- API role and tenant tests.
- Migration upgrade/downgrade tests on disposable PostgreSQL.
- Legacy text and nullable hierarchy compatibility tests.
- Existing record code-generation compatibility tests.
- Frontend cascade and organization-context tests.

SQLite can verify SQLAlchemy contracts but cannot prove PostgreSQL constraints/concurrency.

## 14. Migration and Deployment Risks

- Migration 0019 is not applied to the configured database.
- Migration 0019 detects existing village columns and foreign keys; this was designed to accommodate schema drift but still requires disposable PostgreSQL verification.
- Replacing `uq_village_gp_name` with organization-aware uniqueness may require constraint detection and data cleanup.
- GP table data does not exist as verified application data. Loading before UI/UAT would be a separate authorized master-data change.
- Existing legacy village text must remain intact.
- District/Block code additions must be backward-compatible and nullable until authoritative population is complete.
- Mapping import must not alter operational village hierarchy.
- Import failures must not partially commit or overwrite source codes.

Safe sequence:

1. Freeze/import policy and official state/code mapping.
2. Test migrations on disposable PostgreSQL.
3. Add LGD code columns and central import tables.
4. Load States/Districts/Blocks.
5. Reconcile Subdistrict vs Block; do not equate automatically.
6. Load GP reference/operational records only under approved scope.
7. Import mapping as reference data.
8. Change Village constraints and UI.
9. Run tenant/security/rollback tests.
10. Apply migration only after backup and positive target identification.

## 15. Exact Files Requiring Modification

The exact implementation change set is not authorized; this section identifies likely future impact only.

| File Path | Current Purpose | Required Change | Reason | Risk |
|---|---|---|---|---|
| `D:\fpo360\backend\app\models\master_state.py` | State master | Add approved official LGD code/version fields if architecture decision requires | Preserve state LGD identifiers | Low if additive/nullable |
| `D:\fpo360\backend\app\models\master_district.py` | District master | Add LGD/census/local-name fields | LGD central master fidelity | Medium |
| `D:\fpo360\backend\app\models\master_block.py` | Block master | Add LGD/subdistrict/version/local-name fields | LGD central master fidelity | Medium |
| `D:\fpo360\backend\app\models\master_gram_panchayat.py` | Central/prepared GP master | Clarify central LGD vs operational GP and add verified code fields only if needed | Avoid misclassification | High |
| `D:\fpo360\backend\app\models\village.py` | FPO village operation | Replace unique constraint, ensure org-aware validation | Required tenant duplicate rule | High |
| `D:\fpo360\backend\app\repositories\village_repository.py` | Village queries | Use organization-aware duplicate lookup | Prevent cross-FPO false conflicts | Medium |
| `D:\fpo360\backend\app\services\village_service.py` | Village validation | Preserve org scope and hierarchy validation | Core tenant behavior | Medium |
| `D:\fpo360\backend\app\schemas\village.py` | Village API contract | Add approved import/verification metadata only if new fields are settled | API compatibility | Medium |
| `D:\fpo360\frontend\src\components\VillageForm.tsx` | Hierarchy form | Adjust GP scope and LGD reconciliation behavior | User workflow | Medium |
| `D:\fpo360\frontend\src\pages\Villages.tsx` | Village management | Display approved verification/reference status | UX compatibility | Low |
| `D:\fpo360\frontend\src\components\FarmerForm.tsx` | Farmer village selector | Keep compatible; only adjust organization filtering if required | Existing records | Low |
| `D:\fpo360\backend\tests\test_villages.py` | Existing village tests | Add cross-FPO, constraint, mapping, and hierarchy tests | Verify tenant uniqueness | Medium |
| `D:\fpo360\backend\migrations\versions\0019_farmer_land_and_village_hierarchy.py` | Prepared hierarchy migration | Revalidate and extend only after approved scope | Migration integrity | High |

## 16. Exact New Files Potentially Required

Potentially new files, clearly not present as verified implementation:

| New File (proposed) | Purpose | Reason |
|---|---|---|
| `NEW backend/app/models/lgd_mapping.py` | LGD village-to-local-body reference mapping | Preserve many-to-many source mapping |
| `NEW backend/app/models/lgd_import.py` | Import batch/source/version/audit metadata | Idempotency and audit |
| `NEW backend/app/services/lgd_import_service.py` | Transactional import orchestration | Central master vs mapping separation |
| `NEW backend/app/repositories/lgd_repository.py` | Central LGD and reference queries | Consistent data access |
| `NEW backend/app/api/lgd_import.py` | Privileged import API only if existing architecture supports it | Not invent until approved |
| `NEW backend/scripts/import_lgd_locations.py` | CLI/import runner | Future implementation may prefer existing script patterns |
| `NEW backend/tests/test_lgd_importer.py` | Importer unit/integration tests | Required data validation |
| `NEW backend/tests/test_lgd_postgres.py` | PostgreSQL constraint/import tests | Concurrency and uniqueness |

## 17. Files That Should Remain Unchanged

- `backend/app/models/crop_master.py` and item catalogue modules.
- Production, inventory, procurement, sales, and finance modules unrelated to location master planning.
- [FPO360_LGD_LOCATION_AUDIT_REPORT.md](D:/fpo360/FPO360_LGD_LOCATION_AUDIT_REPORT.md) — this audit report.
- Source `.zip` and member `.xls` files under `D:\Geographicdata`.
- `backend/data/locations.csv` unless the old utility is explicitly replaced or deprecated.
- Legacy text fields in village records until an explicit backfill decision is approved.
- Migration files 0001–0018; additive child migration for future changes should follow 0019/approved head.

## 18. Unresolved Questions and Missing Data

1. Official LGD State Code mapping is absent.
2. State coverage is only verified for the 15 archive names.
3. Whether GP is central/shared or FPO-managed in the final ERP decision is unresolved.
4. Which source fields are the official English/local-name definitions requires LGD/header interpretation.
5. Whether Subdistrict Code should become a distinct `tehsil/subdistrict` entity is unresolved.
6. The relationship between Subdistrict and Block is partially overlapping but not one-to-one.
7. Mapping source version and effective date metadata are not included in the supplied files.
8. Remark field is entirely blank in all supplied village rows.
9. Locality names and local-language fields contain many blanks.
10. Duplicate names and codes require LGD-authority reconciliation; they must not be corrected automatically.
11. Existing application database location master record counts were not included because this audit focused on source and architecture and did not read or seed the database.

## 19. Recommended Implementation Sequence

1. Agree GP ownership scope: central LGD, FPO operational, or both separated.
2. Confirm official State Code and State master data.
3. Add additive, nullable LGD fields and reference tables.
4. Import District/Block source with code and version conflict rules.
5. Preserve Subdistrict as a separate reference until a verified Block/Subdistrict relationship is defined.
6. Import Village master/reference data, without automatically assigning GP or overriding operational records.
7. Import Village-to-Local-Body mappings as many-to-many reference data.
8. Add FPO-aware Village and, if settled, GP constraints.
9. Update UI hierarchy and legacy status messaging.
10. Add tenant, importer, rollback, migration, and PostgreSQL tests.
11. Apply migrations to an identified disposable/test target first; backup and target approval precede application deployment.

## DATA COVERAGE TABLE

| Source File | Entity | State Coverage | Row Count | Unique Codes | Data Issues |
|---|---|---|---:|---:|---|
| 15 `districtofSpecificState*.xls` | District | 15 named state ZIPs; no State Code | 552 | 487 District | 54 duplicate extras; 30 missing district codes; census/English/local blanks |
| 15 `blockofspecificState*.xls` | Block | 15 named state ZIPs | 5,230 | 4,944 Block | 260 duplicate extras; 175 duplicate names/different codes; 3786 local-name blanks |
| 15 `villageofSpecificState*.xls` | Village | 15 named state ZIPs | 541,120 | 511,598 Village | 29511 duplicate extras; 50655 name/code conflicts; census/local/remark blanks |
| 15 `villageGramPanchayatMapping*.xls` | Village-to-LB | 15 named state ZIPs | 549,213 | 511,597 Village; 166,599 Local Body | 5759 multiple-LB villages; 32922 no-LB villages; 1554 subdistrict codes missing from Block masters |

## FILE IMPACT TABLE

See Section 15 for the exact repository file-impact table.
