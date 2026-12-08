Task queue
Inventory & Production V1 Remediation and PostgreSQL Verification — claimed 2026-12-08
- Scope: (A) production draft idempotency key lifecycle, (B) legacy POST /production/ direct-post path, (C) migration 0022 downgrade safety, (D) PostgreSQL fixture failures + concurrency tests on disposable fpo360_test_integration only, (E) inventory search/opening-stock wording. No application-database writes, no migrations applied, no commits.
- Status: Completed 2026-12-08, uncommitted. Application database `fpo360` untouched (Alembic still 0022); no business records changed; procurement records 1–9 untouched.
- A: frontend utils/productionSubmit.js(.d.ts) — one idempotency key per create attempt (reused on retry/double-submit/ambiguous failure, new key only after a definitive 4xx rejection with a changed payload, never for an existing draft); Production.tsx uses it. Backend test for identical drafts with separate keys.
- B: legacy POST /production/ deprecated (Deprecation/Link headers) and routed through the draft→post lifecycle in one transaction; wastage > 0 now requires wastage_reason (same rule as drafts). frontend productionService.create removed.
- C: migration 0022 downgrade is guarded: refuses (forward-only) when lifecycle data exists (PACKING, non-POSTED, source links, wastage reasons, packaging inputs); verified only on a disposable PostgreSQL schema.
- D: PostgreSQL fixtures fixed (finance/inventory postgres tests); 6 production concurrency tests + 0022 downgrade test. Packing source lookup now FOR SHARE. inventory_service._to_base precision fix (trailing zeros of NUMERIC(18,6)). Out-of-scope fix flagged for owner review: journal_service.reverse().
- E: Inventory search placeholder now "Search by item name..." (backend searches item name only); IN option wording "receive or correct upward".
- Verification: SQLite pytest 234 passed, 43 skipped (all PostgreSQL-gated), 52 subtests; disposable PostgreSQL `fpo360_test_integration`: finance+inventory+production 40 passed (4 subtests), geography/item-catalogue/ministry migration 3 passed, production postgres suite 10/10 in 8 repeated runs, 0 leftover test schemas; node --test tests/*.test.mjs 22 passed; npm run build passed (chunk-size advisory).
- Unverified: browser UAT (manual checklist in final report).
- Next: Finance Phase 1 read-only audit.

Inventory V1 + Production & Packing V1 Integration (INV-01–INV-08, PRD-01–PRD-05) — claimed 2026-12-08
- Status: Implemented 2026-12-08, uncommitted. Migration 0022 applied 2026-12-08 on owner authorization to the development PostgreSQL 18.4 `fpo360` (localhost:5432); Alembic now 0022 (head). Backup: D:\fpo360_backups\fpo360_before_0022_20261208_175305.backup (pg_restore --list readable; not restore-tested). Row counts unchanged (production_records 3, now PROCESSING/POSTED; production_inputs 4; inventory_ledger 24; inventory_balances 7). PostgreSQL concurrency and browser UAT pending.
- Backend: reused InventoryPostingService (no new posting service/stock table). Production draft → post / cancel (draft only) / reverse (posted only, reason 3–500 chars, reversing movements keep originals); PROCESSING/PACKING kinds; mandatory wastage with reason when > 0; packing bulk input (FINISHED_GOOD or PURCHASED_PRODUCT) + packaging rows, optional source_production_id (must be POSTED processing whose output is the bulk item); processing→packing links; paginated /production/paginated with kind/status/date/search filters; idempotent draft creation and posting. GET /inventory/availability (opening always 0 with explanatory note — no opening-balance rule invented; inward/outward/available from posted movements), paginated with search/type/in-stock filters.
- Frontend: Production.tsx rewritten (Processing/Packing tabs, lists with Reference/Date/Input/Output/Quantity/Wastage/Status, View/Edit Draft, draft modal with field errors, double-submit guard, form kept on failure, detail view with Post/Cancel/Reverse, movements, linked packing/source processing, audit trail, ?id= deep link). Inventory.tsx availability table; InventoryLedger.tsx source links. New utils inventorySource.js / productionForm.js (+ .d.ts) and node tests.
- Verification (SQLite only): pytest 227 passed, 36 skipped (PostgreSQL-gated), 52 subtests; tests/test_production_lifecycle.py 25 passed; node --test tests/*.test.mjs 16 passed; npm run build passed (chunk-size advisory); git diff --check clean (CRLF warnings only).
- Next: disposable-PostgreSQL run of concurrency tests, owner browser UAT.

Shareholder Module End-to-End (SHR-01–SHR-05) — claimed 2026-12-08
- Status: Implemented 2026-12-08, uncommitted; browser UAT and PostgreSQL concurrency pending. Scope: registration rules, eligible-farmer dropdown, paginated list/search/filters, details/edit, summary cards, integrity and tenant/permission checks. Excludes share transfer/cancellation/transaction history and Farmer categories. No migration (existing unique constraints suffice; 0022 not created).
- Backend: schemas/repository/service/API for shareholders. New GET /shareholders/paginated, /summary, /eligible-farmers (write roles); server-generated SH- number, server-derived organization and capital (count × value, capped at Numeric(12,2)); farmer must be active, in scope and not already a shareholder (row lock); case-insensitive certificate uniqueness (409); farmer is_shareholder/shareholder_no kept in sync; no DELETE route. GET / plain list kept for compatibility.
- Frontend: services/shareholderService.ts, components/ShareholderForm.tsx, pages/Shareholders.tsx rewritten (summary cards, search/status/village filters, pagination, details modal, edit, activate/deactivate); new utils/shareholderCapital.js(.d.ts) and tests/shareholderCapital.test.mjs.
- Verification: backend pytest (SQLite) 202 passed, 36 skipped (PostgreSQL-gated), 52 subtests, 14 deprecation warnings; tests/test_shareholders.py 38 passed; node --test tests/*.test.mjs 11 passed; npm run build passed (560.63 kB chunk advisory); git diff --check clean. Sidebar visibility unchanged (FPO Admin/Manager only).

Ministry FPO dataset integration and geographic master initialization — claimed 2026-12-07
- Status: Completed 2026-12-07. Continued the existing importer, applied migration 0020 to the confirmed running development database `fpo360` (PostgreSQL 18.4, ::1:5432), and transactionally imported only the exact FDRVC IA scope (755 rows). No reset/recreate or destructive operation.
- Geographic plan used 306 direct matches, 8 punctuation/spacing-only same-State matches, and 24 explicit Ministry-code + State-scoped crosswalk entries; unresolved geography/conflicts/exclusions: 0. Reused 15 State and 338 District rows (recorded Ministry codes), inserted 748 parent-scoped Blocks. Existing master totals are 36 States, 770 Districts, 748 Blocks.
- Created 755 Organizations; matched/updated existing FDRVC Organizations: 0/0; unrelated 3 existing Organizations preserved. All 755 registration numbers resolve exactly once, and all 755 State/District/Block FK links verify against source codes. Created 755 address settings. No GP/Village rows created; existing 7 Villages retained.
- Disposable PostgreSQL 0020 migration test passed (1); full backend suite 172 passed, 35 skipped (PostgreSQL-gated), 35 subtests; frontend production build passed with the existing 552.87 kB chunk advisory. Details and field limitations are in `FPO360_FDRVC_EXECUTION_REPORT.md` and the JSON verification artifact.
- All work remains uncommitted; unrelated existing worktree edits were preserved.

Farmer and Village Master remaining requirements — claimed 2026-12-08
- Status: Implemented 2026-12-08; Farmer category remains blocked on an approved business rule. Reviewed existing completed ranges and preserved them; fixed reproduced tenant leaks and relationship/delete risks.
- Completed: FAR-03.02–03.04 relationship integrity/history protection; FAR-04.01–04.07 existing coverage verified and extended for FarmerCrop/Shareholder/details/deactivation; VIL-01.01–01.07 and VIL-02.01–02.05. Village create/update requires State, District, Block, organization GP, name and six-digit PIN; backend validates parent links, GP ownership and uniqueness. Village Code uses the existing globally unique advisory-lock allocator. Farmer Register and new tenant-scoped Village Register include GP.
- Farmer Crop creation now requires its Farmer and record organization to match, including Super Admin operations; unassigned tenant list access is rejected. Village detail access with no organization is rejected. Shareholder/FarmerCrop reads detect inconsistent owner links. Deactivate/edit preserves related records; physical deletion has no API and is blocked by restrictive DB FKs for linked Village, Shareholder, FarmerCrop, Procurement and Payment rows.
- Farmer category (FAR-01.16/01.17): no approved Marginal/Small/Semi-Medium/Medium/Large boundaries or holding basis were found in project code/docs. No thresholds or automatic categories were invented. Business owner must approve each boundary, unit (existing structured acreage fields use acres), and whether category uses owned, leased, total cultivated or another holding measure.
- Migration `0021_farmer_village_delete_and_duplicate_guards.py` applied to confirmed development PostgreSQL `fpo360`; final Alembic revision `0021`. It adds a partial case-insensitive unique index for Village names with a GP and changes five Farmer/Village/dependent record delete actions to RESTRICT. No backfill or business row was performed.
- Disposable PostgreSQL migration test: 1 passed (temporary schema; upgrade/downgrade, uniqueness, delete prevention and row preservation). Relevant SQLite-backed API/report tests: 31 passed, 17 subtests. Full backend: 176 passed, 36 skipped (environment-gated PostgreSQL suites), 35 subtests. Frontend production build passed (552.98 kB chunk advisory). Frontend/API liveness: both returned HTTP 200; `/reports/villages` appeared in live API OpenAPI. `git diff --check` passed.
- Database before/after verification: Organizations 758, States 36, Districts 770, Blocks 748, Farmers 11, Shareholders 8, FarmerCrops 3, Procurements 12, Payments 9. Village count was already 8 at inspection (7 per earlier status note); all 8 were preserved, with 11 existing Farmer-to-Village links. No relationship tenant mismatches or GP-scoped duplicate Village names were found. Existing FDRVC 755 Organizations and geographic links remain intact.
- No manual authenticated browser workflow was run. Dev frontend was not listening at initial check, so the Vite dev server was started again (PID 20536); API was already live. All changes remain uncommitted; unrelated worktree changes were preserved.

Finance Phase 1 read-only audit — claimed 2026-12-07
- Revalidate the existing Finance Phase 1 implementation, migrations 0011/0012/0018, services/APIs/reports, frontend workflows, and tests against the current worktree.
- No product-code changes, migrations, application-database changes, or business-record changes are authorized by this audit task.
- Read-only findings: no confirmed current accounting or tenant-isolation product defect was established. Core balance, immutability, void, FY-lock, party, voucher, idempotency, and report protections remain implemented and, where exercised, tested.
- PostgreSQL lifecycle coverage exists in `backend/tests/test_finance_postgres_lifecycle.py`, but those checks remain environment-gated by `FINANCE_TEST_DATABASE_URL`.
- Remaining acceptance gaps: authenticated HTTP cross-organization ID-tampering coverage, frontend-to-backend Finance browser UAT, customer receipt allocation, opening-balance policy/workflow, bank reconciliation, and production restore/operational acceptance.
- Next action: agree a separately scoped remediation/acceptance task before product-code changes.

Active task: Controlled pre-deployment implementation — scoped ERP improvements
Owner: Implementation/review agent
Status: Partially implemented; substantial scope remains. User explicitly authorized implementation on 2026-11-30, including canonical shared payment architecture (Option C), while preserving existing data and changes. Keep changes additive; do not migrate the configured application database.
Scope
1. Inspect current code and implement verified, safe improvements in dependency order.
2. Preserve accepted Production & Packing V1, Finance journal controls, tenant boundaries, and historical records.
3. Use one canonical payment record and at most one linked accounting posting; do not backfill historical payments.
4. Run relevant available tests/builds; record PostgreSQL skips and unverified workflows.
5. Update PROJECT_STATUS.md with changed files, verification, blockers, and uncommitted state.
Completed in this pass: User create/edit UI integration and privileged-role restrictions; farmer/shareholder link handling; shareholder form error placement; dashboard scoped counts/navigation/icons; initial shared farmer-payment service and guided receipt/payment/contra voucher UI/API; additive migration 0018 (not applied); contract tests. See PROJECT_STATUS.md for caveats.
Continuation focus claimed: review and correct voucher/payment atomicity and idempotency, make Finance procurement-payment entry call the canonical payment service, and add deterministic regression coverage before extending Finance.
Verification: backend full suite 110 passed, 23 skipped, 0 failed, 18 subtests; PostgreSQL tests skipped because no disposable test URL was configured. Final frontend `npm run build` passed (`tsc` plus Vite build), with the existing >500 kB chunk advisory. Changes remain uncommitted.
Blocked/deferred in this pass: bank account profile/opening balances/reconciliation, customer receipt allocations, P&L/Balance Sheet/outstanding report suite, finance dashboard trends, disposable PostgreSQL migration/concurrency validation, remaining system-wide modules and production/backup verification. Application is not production-ready.

Farmer and Village implementation claimed — 2026-12-02
- Implement safe additive Farmer/Village changes from the approved requirements while preserving legacy records and `/farmers/` compatibility. Add focused isolated tests and report the missing approved Block/Gram Panchayat source and any unverified migration/application steps. Do not apply migrations.

Farmer/Village checkpoint — 2026-12-02
- Status: In Progress. Farmer create/edit/detail/list, land ownership fields, validation, pagination/filters, shareholder linking, tenant-scoped villages, hierarchy validation, village code generation, and Farmer Register Gram Panchayat output are implemented. Focused API tests pass using isolated SQLite.
- Requirement tracker identifiers supplied by the request (the original inspection report defining individual identifier meanings is not present in this repository): FAR-01.01–FAR-04.07 — In Progress; FAR-01.16 (automatic category calculation) — Blocked pending approved thresholds/source. VIL-01.01–VIL-02.05 — In Progress; usable dependent Block/GP selection and mapping are Blocked pending authorized master-data population/source.
- Migration 0019 is additive and preserves existing farmer land values, village text, and nullable legacy hierarchy references. It is prepared but not applied; project migration approval and PostgreSQL migration verification remain outstanding. Configured application DB stayed at revision 0018 and was not accessed during tests.
- Verification: focused Farmer/Village tests 17 passed (16 subtests); full backend suite 145 passed, 34 skipped (PostgreSQL-only tests), 0 failed, 34 subtests; frontend production build passed (`tsc` + Vite, existing >500 kB chunk advisory); `git diff --check` passed. SQLite results do not verify PostgreSQL migration/constraint behavior.
- Initial full-suite run exposed a missing Gram Panchayat table in the existing report-test fixture; fixture updated, then rerun passed. Village tests also exposed a shadowing duplicate legacy `create_village()` implementation; removed so hierarchy validation/code generation is used.
- Remaining blockers: official Block/Gram Panchayat data and authorized loading/maintenance method; category thresholds and authoritative source; approval to apply/test migration 0019 on a disposable PostgreSQL database; browser UAT. No production records were touched and no commit/push was made.

Block Master import and FPO-managed Gram Panchayat — claimed 2026-12-03
- Implement an LGD Block-only dry-run-capable importer against the supplied ZIPs; preserve source codes/version/names, reconcile existing Districts using state context, and report unresolved/conflicting rows without silently overwriting.
- Adapt the empty GP structure from central/shared to organization-scoped with additive schema changes; add FPO-managed create/list APIs and wire current-organization GP selection into the existing Village workflow. Preserve existing Village and Farmer relationships.
- Do not execute the real import or apply migrations to the application database. Verify revision/counts read-only; test importer and API behavior on isolated test fixtures; record PostgreSQL limitations and dry-run totals.

Continuation update — 2026-12-01
- Completed the focused review and corrected the allocator test call signature. Finance procurement-payment entry now uses the shared operational payment endpoint/service; generic Finance payments cannot post farmer payables outside that canonical workflow.
- Added Finance report endpoints and service/repository support for income/expenditure, monthly trends, cash/bank books and account-wise balances, party outstanding balances, and posted-journal-based Finance dashboard information.
- Verification: Python compileall passed; backend pytest 111 passed, 26 skipped, 0 failed (PostgreSQL-only suites skipped because no disposable `FINANCE_TEST_DATABASE_URL` is configured); frontend `npm run build` passed with Vite large-chunk advisory; `git diff --check` passed. No frontend test/lint scripts are configured.
- Still blocked from acceptance: migration 0018 and payment idempotency/concurrency require a disposable PostgreSQL target. Opening-balance treatment, allocated customer receipts, bank profiles/reconciliation, Balance Sheet presentation, browser workflows, full remaining ERP review, production security review, and backup restoration remain incomplete or unverified. Changes remain uncommitted; do not mark production ready.
- Claimed task: journal reversal-entry functionality — implement dedicated reversal-entry workflow that posts mirroring debit/credit lines rather than merely voiding existing entries; builds on JournalService.void; add contract and PostgreSQL tests for reversal-entry idempotency, tenant isolation, and FY-lock rules.

Continuation focus claimed: journal reversal-entry functionality implementation and test coverage; review voucher/payment atomicity and idempotency; add deterministic regression coverage before extending Finance.

Handoff task claimed — 2026-12-01
- Implement dedicated journal reversal-entry workflow in `JournalService`.
- Create a new API endpoint or extend `void` to support creating a mirroring reversal entry.
- Ensure reversal entries follow idempotency, tenant isolation, and FY-lock rules.
- Add contract and PostgreSQL integration tests for the reversal workflow.
- Update documentation and status files.

Targeted interrupted-change review claimed — 2026-12-01
- Review and repair only journal reversal defects in the existing Finance worktree, preserving all prior implementation. Verify idempotency payload alignment and API key forwarding, strengthen reversal lifecycle coverage, and run tests only if the disposable PostgreSQL safety guard and target are confirmed. No migration or application database use.

Targeted interrupted-change review — implementation complete, PostgreSQL validation pending — 2026-12-01
- Fixed the confirmed reversal idempotency hash mismatch by routing reversal payloads through `create_journal`; forwarded the request key from the API; included the reason in narration; retained Decimal debit/credit mirrors; and rejected blank reasons. Corrected contradictory retry assertions and added reversal/date/lock/tenant/concurrency PostgreSQL cases plus API authorization and key-forwarding tests.
- Python compilation passed; focused Finance/API tests passed (23 passed); AST duplicate check and `git diff --check` passed. PostgreSQL lifecycle suite not run: although `fpo360_test_finance` was read-only confirmed at localhost:5432, its opt-in is unset and the fixture executes migration 0018; migration 0018 was not run again. See PROJECT_STATUS.md for details.
- Existing edits remain uncommitted; no application database, business data, or migration was changed. PostgreSQL reversal/concurrency behavior remains unverified.

Development database migration update — 2026-12-01
- Migration 0018 applied successfully to the owner-confirmed local development database `localhost:5432/fpo360`, after creating and `pg_restore --list`-verifying `D:\fpo360_backups\fpo360_before_0018_20261201_114954.backup` (149,333 bytes; 349 TOC entries). Alembic current revision is `0018 (head)`.
- Post-upgrade checks found the expected migration constraints/indexes and existing finance triggers. Full backend suite: 111 passed, 26 skipped, 0 failed (18 warnings, 18 subtests); backend app import was isolated to process-local SQLite. Finance PostgreSQL integration remained skipped under its guard because there is no separate `fpo360_test_*` URL; the guard does not allow application database reuse. Frontend production build passed with the chunk-size advisory.
- The backup listing check is not a restore test. PostgreSQL integration/concurrency and downgrade testing on a disposable database remain outstanding. Migration 0018 is applied only to development; no deployment, commit, or push occurred. See PROJECT_STATUS.md for the evidence and current worktree state.

Unexplained records investigation completed — 2026-12-01: Journal Entry #2 (Manual CONTRA, Org ID 3, Posted, idempotency key `50bac13d-a293-496f-9dcd-21d639bc3ee8`) and Inventory Movement #20 (SALE, 20.000000 KG, ref SALE-000000006 linked to Sale #6, Org ID 3) are internally consistent with matching timestamps and organisation ownership. Origin assessed as CONFIRMED legitimate development test records; no corrective action authorised or required.

Validation follow-up claimed — 2026-12-01
- Fix only the confirmed PostgreSQL Finance test-fixture failures (missing `datetime` import and model columns required by the actual Customer/Farmer models); add direct PostgreSQL service coverage for guided voucher posting/idempotency, tenant account rejection, and linked payment voiding; then rerun the disposable Finance suite and regression checks. Do not change product behavior unless further test evidence identifies an application defect.

Finance pre-deployment validation completed — 2026-12-01
- Disposable PostgreSQL databases created: `fpo360_test_finance` for tests and `fpo360_restore_check_0018` for backup restore/upgrade verification. Backup restored successfully at 0017, then its isolated copy upgraded to 0018; representative row counts were unchanged. Migration/application DB revision remains 0018.
- Corrected only two Finance PostgreSQL fixture issues (missing datetime import; Customer/Farmer test schema columns) and added PostgreSQL service tests for guided voucher posting/idempotency, cross-tenant account rejection, and linked payment voiding. No application behavior change.
- Results: Finance PostgreSQL suite 13 passed; Production & Packing PostgreSQL suite 3 passed; combined full backend suite 138 passed, 0 skipped, 0 failed (18 warnings and 18 subtests). Frontend TypeScript/Vite build passed with large-chunk advisory. Final `git diff --check` pending after this doc update.
- Final status: NOT READY for production deployment pending frontend-to-backend/manual Finance UAT, customer receipt allocation and opening-balance workflow decisions/verification, authenticated HTTP tenant/role tests, journal reversal-entry verification, and operational restore-procedure acceptance. A posted journal and sale-linked inventory OUT movement appeared in live development `fpo360` after the backup snapshot; source is unknown, and no records were changed. Full evidence and disposable DB details are in PROJECT_STATUS.md.
- No deployment, commit, push, reset, clean, or discard. Current branch `feature/finance-phase1`; pre-existing worktree preserved; current changes remain uncommitted.

Dashboard UI fix claimed — 2026-12-01
- Correct FPO/Super Admin procurement-value INR rendering and place the one procurement quantity selector inside its KPI card. Confirm dashboard API quantities are canonical KG before conversion; test Indian currency formatting, mixed-unit conversion, empty/zero values, and preserve unrelated KPIs. Do not touch backend/database or unrelated dashboard behavior.

Dashboard UI fix completed — 2026-12-01
- FPO and Super Admin Procurement Value use shared Indian INR formatting with the rupee symbol. Their quantity selector now lives in the procurement quantity card and converts the dashboard's canonical KG aggregate to KG, QT, or MT. No backend or database changes.
- Focused node tests: 3 passed, 0 failed; full existing frontend Node test set: 6 passed, 0 failed. `npm run build` passed (`tsc` + Vite; 535.55 kB chunk advisory). `git diff --check` passed before this task note; final check completed after the project status update.
- Files for this UI fix: `frontend/src/dashboards/FPOAdminDashboard.tsx`, `frontend/src/dashboards/SuperAdminDashboard.tsx`, `frontend/src/styles.css`, new `frontend/src/utils/dashboardFormatting.js` and `.d.ts`, and new `frontend/tests/dashboardFormatting.test.mjs`; this handoff note and `PROJECT_STATUS.md` also updated. No schema, migration, backend, or business data changes. Existing worktree changes remain uncommitted and preserved.
Implemented and accepted: Production & Packing V1
- Organization-scoped production records and input rows reuse the existing crop_masters catalogue.
- Raw-material/agricultural-commodity and packaging consumption plus finished-good output are posted through the shared InventoryPostingService.
- Wastage is recorded separately and does not add inventory or count as finished output in V1.
- Request idempotency, validation, role/tenant checks, history/detail APIs, frontend workflow, and finished-good availability in Sales are implemented.
- PostgreSQL concurrency deadlock in competing production consumption was fixed using with_for_update(key_share=True) (FOR NO KEY UPDATE) for catalogue row locking.
- Migration 0017 was applied to the configured application database after preflight and backup. The application database was observed at Alembic revision 0017 (head).
- The owner completed the controlled browser workflow and reported that the Production & Packing flow behaved as expected. Manual demo acceptance is complete.
- Recorded automated evidence from the implementation/review cycle: disposable PostgreSQL suite 127/127 passed; isolated SQLite suite 104 run, 100 passed, 4 PostgreSQL classes skipped; frontend Node tests 3/3 passed; frontend build passed. These are historical run results, not a claim that tests were rerun during this documentation update.
- Production & Packing V1 is accepted for the current project scope. Do not reopen routine testing unless a concrete defect or new requirement appears.
Separate data-reconciliation issue: legacy procurement movements
Status: Open; requires operator evidence and a separate explicit decision. It does not block Finance code review.

Active legacy procurement records 1â€“9 were previously identified without linked inventory movements. Their item IDs and canonical KG quantities are documented in PROJECT_STATUS.md. Do not edit these records or post retroactive movements without evidence of stock disposition and explicit authorization.
Handoff checklist
- Read all shared project context files before starting.
- Inspect Git status and exact diffs; preserve all existing work.
- Claim one task before product-code changes.
- Keep accepted Production & Packing V1 and existing historical ledgers intact.
- Do not migrate the configured application database; use only a positively identified disposable PostgreSQL target for migration tests.
- Update TASKS.md and PROJECT_STATUS.md with exact findings, files changed, verification, blockers, and uncommitted state.

Shareholders listing 500 - claimed 2026-12-01
- Claimed task: repair the confirmed GET /shareholders/ HTTP 500 caused by ShareholderResponse requiring share_certificate_no/joining_date while the model and migration allow NULL. Scope: schema contract alignment, frontend error/empty-state separation, focused tests. No migration, no business-data change, no auth/tenant change.

Shareholders listing 500 - completed 2026-12-01
- Root cause: backend/app/schemas/shareholder.py declared share_certificate_no: str and joining_date: date as required while the ORM model and migration 0005 allow NULL. Live shareholder id=13 has a NULL certificate, so FastAPI raised ResponseValidationError and GET /shareholders/ returned HTTP 500 for the whole organisation; the dashboard stayed healthy because its count is a plain SQL COUNT with no row serialization.
- Fix: those two response fields are now Optional; the Shareholders page clears stale errors before loading, uses getApiErrorMessage, and no longer renders the 'No shareholders found' empty state when the request has failed.
- New backend/tests/test_shareholders.py (15 tests): own-org listing with nullable fields, active/inactive contract, cross-org isolation, empty result, 403 on cross-org detail, 401 unauthenticated, create without certificate (201 + farmer link), 422/400 validation, update capital recalculation, toggle/farmer consistency, Viewer write rejection.
- Verification: focused shareholders 15 passed; full backend suite 128 passed, 34 skipped, 0 failed, 18 subtests; frontend Node tests 6 passed; npm run build passed (535.50 kB chunk advisory); live read-only GET /shareholders/ now 200 with 7 rows for the org-3 FPO Admin; git diff --check passed. No frontend component test runner exists, so UI-level tests were not run. No migration, no database write, no business-data change.

LGD Location Master read-only audit - 2026-12-03
- Read-only scope complete: repository architecture, migrations, active location models/APIs/frontend, and all 15 supplied state ZIPs.
- Report created at `FPO360_LGD_LOCATION_AUDIT_REPORT.md`.
- No product code, migration, source ZIP, or database business record was changed.
- That read-only audit did not authorize implementation. The subsequent user request explicitly authorized the scoped Block Master import and FPO-managed Gram Panchayat implementation, tracked below.

Block Master import and FPO-managed Gram Panchayat — implementation checkpoint 2026-12-03
- Status: In Progress. Added Block-only LGD import parser/planner/CLI and migration 0020; added organization-scoped GP APIs and Village-form integration. No migration or live import was executed.
- Read-only database verification: configured development database revision 0019; 770 Districts, 0 Blocks, 0 GPs, 7 Villages, 0 GP-linked Villages.
- All 15 ZIPs parsed. The dry run found 5,200 Block rows and 4,944 distinct codes; 227 identical duplicate rows; 4,423 district matches; 506 unresolved district rows; 15 conflicting duplicate-code groups; and archive-level state mismatch/duplication errors (ARUNACHAL.zip actually contains Assam). There are no missing source District codes. Import correctly refuses to apply.
- Verification: full backend suite 158 passed, 34 skipped, 0 failed, 35 subtests; focused importer/GP/Village tests were included in the full run; frontend build passed; `git diff --check` passed. PostgreSQL migration/integration behavior remains unverified because no disposable DB test target was configured; frontend test/lint scripts are not configured.
- Next: obtain corrected LGD archive and authoritative District mapping/source for unresolved/conflicting rows; validate 0020 on an authorized disposable PostgreSQL database; rerun dry-run to zero errors/conflicts. No District/State/Block/GP data was written. All changes remain uncommitted and unstaged.

Ministry FPO dataset integration and geographic master initialization — Phase A-C complete, Phase D blocked — 2026-12-07
- Read-only audit and source report: `FPO360_MINISTRY_FPO_INTEGRATION_AUDIT.md`; full CLI dry-run JSON: `FPO360_MINISTRY_FPO_DRY_RUN.json`. Verified the stated 10,000-row workbook counts independently. Original workbook unchanged.
- Added reusable workbook parser/planner and dry-run-by-default CLI for geography-only writes, source SHA-256 provenance, duplicate/code/missing-field reporting, parent-scoped State/District/Block code handling, Organization reconciliation by registration then organization-scoped login email, and no name-only matches or Organization creation.
- Updated the pending 0020 migration and existing Organization form/model/service to use central geographic masters and optional State/District/Block IDs; no parallel master tables. Existing organization-scoped GP/Village workflows remain intact.
- Dry run: 6,386 proposed Blocks for currently mapped Districts; 73 schema/State/District errors; 0 code conflicts; three missing Block Code rows; not applicable. Existing DB has 3 Organizations and no 755-FPO baseline; 0 matches, 3 unmatched.
- Verification: backend 171 passed, 35 skipped, 0 failed, 35 subtests (isolated SQLite); dedicated disposable PostgreSQL migration test 1 passed in a temporary schema; frontend build passed (552.87 kB chunk advisory); `git diff --check` passed. Application DB stayed at 0019; no data or schema changes there.
- Approval gate remains: obtain the authoritative 755 list; resolve State/District mappings, missing Block Codes, and duplicate registration values; rerun to a conflict-free dry run. Do not run live migration/import without explicit approval. Files and all earlier work remain uncommitted and unstaged.

Farmer classification and demo Village completion — claimed 2026-12-08
- Implement approved hectare categories through the existing Farmer workflow, using current total cultivated area as an explicit classification input; document any unresolved owned/leased basis choice.
- Record before-state for seven incomplete demo Villages, then transactionally populate only missing hierarchy/PIN values using existing masters and organization-scoped demo GPs. Preserve IDs, names, organizations and Farmer links; leave the complete eighth Village untouched.
- Verify backend tests, PostgreSQL behavior where available, frontend build, live DB preservation and `git diff --check`; update project status.

Completion — Farmer classification and demo Village task — 2026-12-08
- Implemented hectare threshold classification using current total cultivated acreage as explicit input; category basis remains awaiting business confirmation because owned/leased/cultivated intent is not stated in the existing model.
- Completed seven organization-3 demo Villages transactionally from existing geographic masters; preserved IDs, names, organization, Farmer links and complete Village 8. Before/after JSON snapshots are recorded in project root. Disclaimer recorded in PROJECT_STATUS.md.
- No migration. PostgreSQL remains at 0021. Focused tests 29 passed; full backend 179 passed, 36 skipped; dedicated PostgreSQL integrity test 1 passed; frontend build passed. All work remains uncommitted.
