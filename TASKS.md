Task queue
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
