# FPO360 Codebase Guide

> Primary architecture and navigation reference for future coding agents. Read implementation source before changing behavior. Last inspected: 2026-12-08. This describes the current worktree, which contains substantial pre-existing uncommitted changes.

## Contents

A. Project overview · B. Repository structure · C. Module inventory · D. File-by-file source map · E. API reference · F. Database architecture · G. Migrations · H. Authentication and tenant isolation · I. Frontend architecture · J. Backend architecture · K. Development and testing · L. Current status · M. Conventions · N. Gaps

## A. Project overview

FPO360 is a multi-organization ERP for Farmer Producer Organizations. Source and current project records cover organization/user administration, farmer and geography masters, procurement, payments, inventory, sales, Finance Phase 1, reports, licenses, Item Catalogue, and scoped Production & Packing V1. This is not a production-readiness claim.

| Layer | Verified configuration |
|---|---|
| Frontend | React 18.3.1, TypeScript 5.4.5, React Router 6.24.0, Axios, Vite 5.3.1. See frontend/package.json. |
| UI | Local React components and CSS tokens/styles. Tailwind and ShadCN dependencies were not found in package.json. |
| Backend | FastAPI 0.136.3, SQLAlchemy 2.0.50, Pydantic 2.13.4, Alembic 1.18.4, Uvicorn 0.49.0 per requirements.txt. |
| Database/auth | PostgreSQL via environment-supplied DATABASE_URL; SQLAlchemy/Alembic; JWT bearer authentication and password hashing. No credential values are included. |

Frontend entry: frontend/src/main.tsx mounts App.tsx. Backend entry: backend/app/main.py builds FastAPI and registers routers. Vite config uses port 5173 and proxies /api to localhost:8001 while removing the prefix. Project documentation records API docs at http://127.0.0.1:8001/docs; process liveness was not checked in this documentation task. backend/app/database/database.py creates engine/session and exposes get_db.

Typical request flow: React page → feature API service → shared Axios client → Vite proxy → FastAPI router/dependencies → application service → repository/model → PostgreSQL. Database target is configured through the backend environment; this guide intentionally contains no connection string.

## B. Complete repository structure

    D:\fpo360/
    ├── AGENTS.md, PROJECT_STATUS.md, TASKS.md, DECISIONS.md, ROADMAP.md
    ├── requirements.txt
    ├── backend/
    │   ├── app/{api,auth,database,domain,models,repositories,schemas,services,routers}/
    │   ├── data/                 location source data and Ministry crosswalk
    │   ├── migrations/           Alembic environment and revisions
    │   ├── scripts/              seed and import tools
    │   └── tests/                backend and PostgreSQL tests
    ├── frontend/
    │   ├── src/{components,context,dashboards,layouts,pages,services,styles,types,utils}/
    │   └── tests/                Node test files
    ├── docs/architecture/        historical architecture audit
    ├── database/                 empty at inspection
    ├── deployment/               empty at inspection
    └── CODEBASE_GUIDE.md

backend/app and frontend/src contain application code. backend/migrations is schema history; backend/tests and frontend/tests contain tests; backend/scripts contains operator/developer tools. .venv, frontend/node_modules, frontend/dist, caches and .git are generated/runtime artifacts and excluded. Root README.md was absent. No Docker/compose files, CI configuration, root Python package manifest, frontend test script, or lint script were found. docs/architecture/FPO360_CURRENT_ARCHITECTURE_AUDIT.md is historical and predates current Item Catalogue and Inventory work.

## C. Module inventory

| Module | Evidence-based status | Main source / notes |
|---|---|---|
| Authentication and users | API and UI connected | backend/app/api/auth.py, users.py; auth/user services; Login and Users pages. Registration handler appears public; intended policy not confirmed. |
| Organizations/settings | Connected | organizations and organization_settings routers/services/repos/models; Organizations page and forms. |
| Roles/permissions | Backend APIs/models exist; UI routes render ComingSoon | Role-name checks are visible in dependencies; granular Permission assignment enforcement is not confirmed. |
| Dashboard | Connected | Role-specific dashboard pages and dashboard router/service. |
| Farmers | Connected CRUD/detail/category | Farmer pages, API/service/repository/model/schema; classification service exists. Landholding basis caveat is in section N. |
| Geography, Village and GP | Connected | Shared State/District/Block, organization-scoped Gram Panchayat/Village; older text fields coexist with nullable hierarchy references. |
| Shareholders | Connected | Shareholder API/service/repository/model/schema and frontend. ORM defines one-to-one Farmer profile. |
| Farmer Crops | Connected | Farmer/CropMaster/Organization-linked API/service/repository/model/schema and page. |
| Crop Masters / Item Catalogue | Connected | crop_masters table evolved to typed items; shared commodities and tenant commercial items. |
| Procurement | Connected with inventory lifecycle | Procurement forms/pages/API/service/repository/model; reuse posting service for stock effects. |
| Payments | Connected with optional journal linkage | Legacy router delegates to payment application service; Finance links are tenant-scoped. |
| Inventory | Connected | Ledger, balances, adjustments and idempotency; PostgreSQL integration tests exist. |
| Customers and Sales | Connected | Customer/sale APIs/services/repos/models/pages; sales inventory lifecycle tests exist. |
| Finance | Phase 1 implemented; project docs say not production-ready | Years, accounts, journals, vouchers, setup and reports; further workflow/UAT gaps remain. |
| Licenses | Connected | Lifecycle API/service/repository/model/page; reports include license output. |
| Reports | Connected | Report API/service/repository/page; organization scoping and CSV handling. |
| Production & Packing | V1 with draft/post/cancel/reverse lifecycle (Processing, Packing) | Stock changes only via InventoryPostingService; legacy POST /production/ deprecated; migration 0022 forward-only once lifecycle data exists. Do not expand to full manufacturing without separate task. |
| Ministry FPO integration | Importer/crosswalk/tests present; latest project notes record FDRVC import | Do not rerun without scoped authorization. Source workbook contains personal/contact data. |

A page, route or sidebar item alone does not prove connected behavior or acceptance.

## D. File-by-file source map

The following inventory covers every relevant application Python file, backend test, import/seed script, migration, frontend source file, and frontend test discovered under the source trees. Generated dependencies and build output are excluded. Responsibilities are based on directory and source declarations; inspect the file for exact runtime details.

### Backend API routers

| File | Responsibility |
|---|---|
| backend/app/api/auth.py | Registration, login, token and current-user endpoints. |
| backend/app/api/crop_masters.py | Crop/item master CRUD and status. |
| backend/app/api/customers.py | Customer operations. |
| backend/app/api/dashboard.py | Role-oriented summaries. |
| backend/app/api/farmer_crops.py | Farmer crop records. |
| backend/app/api/farmers.py | Farmer CRUD, list/detail/status. |
| backend/app/api/finance_accounts.py | Finance accounts. |
| backend/app/api/finance_journals.py | Journal lifecycle. |
| backend/app/api/finance_reports.py | Finance books, statements and summaries. |
| backend/app/api/finance_setup.py | Finance initialization/status. |
| backend/app/api/finance_vouchers.py | Guided vouchers and procurement payment voucher. |
| backend/app/api/financial_years.py | Financial year operations. |
| backend/app/api/inventory.py | Balances, ledgers, reconciliation, adjustment. |
| backend/app/api/items.py | Typed Item Catalogue endpoints. |
| backend/app/api/licenses.py | License operations. |
| backend/app/api/masters.py | Shared locations and organization Gram Panchayats. |
| backend/app/api/organization_settings.py | Organization settings. |
| backend/app/api/organizations.py | Organization CRUD. |
| backend/app/api/procurement.py | Procurement operations. |
| backend/app/api/production.py | Production & Packing V1. |
| backend/app/api/reports.py | Operational reports. |
| backend/app/api/roles.py | Roles and permissions APIs. |
| backend/app/api/sales.py | Sales operations. |
| backend/app/api/shareholders.py | Shareholder operations. |
| backend/app/api/users.py | User administration. |
| backend/app/api/villages.py | Village CRUD/status. |
| backend/app/routers/payment.py | Compatibility payments API backed by payment application service. |
| backend/app/main.py | FastAPI construction, CORS, router registration and root response. |

### Backend authentication, database and domain

| File | Responsibility |
|---|---|
| backend/app/auth/dependencies.py | Bearer token/current-user and require_roles dependencies. |
| backend/app/auth/jwt_handler.py | JWT signing/decoding and environment-backed settings. |
| backend/app/auth/password.py | Password hash and verification. |
| backend/app/database/base.py | Declarative Base. |
| backend/app/database/database.py | Engine, session factory, dotenv config, get_db lifecycle/logging. |
| backend/app/database/seed.py | Database seed helpers. |
| backend/app/create_db.py | Database creation/initialization helper; inspect before any use. |
| backend/app/domain/item_catalogue.py | Item type/base unit domain values. |

### Backend service inventory

| Files | Responsibilities |
|---|---|
| backend/app/services/auth_service.py, user_service.py | Authentication and user workflows. |
| backend/app/services/organization_service.py, organization_settings_service.py | Organization and settings workflows. |
| backend/app/services/role_service.py | Role/permission management. |
| backend/app/services/dashboard_service.py | Dashboard aggregation. |
| backend/app/services/farmer_service.py, farmer_classification.py, farmer_crop_service.py | Farmer CRUD, category calculation, farmer crop workflows. |
| backend/app/services/shareholder_service.py | Shareholder workflows. |
| backend/app/services/master_location_service.py, lgd_block_import_service.py, ministry_fpo_import_service.py | Shared geography and source import/reconciliation. |
| backend/app/services/village_service.py | Organization-scoped Village workflows and hierarchy validation. |
| backend/app/services/crop_master_service.py, item_service.py | Commodity and typed item catalogue workflows. |
| backend/app/services/procurement_service.py | Procurement business workflow. |
| backend/app/services/payment_application_service.py | Canonical operational payment and optional journal posting. |
| backend/app/services/inventory_service.py, inventory_posting_service.py, request_idempotency_service.py | Inventory query, posting and request idempotency. |
| backend/app/services/customer_service.py, sale_service.py | Customer and sales workflows. |
| backend/app/services/account_service.py, default_chart.py, finance_service.py, finance_service_base.py, finance_setup_service.py, finance_voucher_service.py, financial_year_service.py, journal_service.py, finance_report_service.py | Finance setup, posting, books, reports and year workflows. |
| backend/app/services/license_service.py | License lifecycle and role constants. |
| backend/app/services/production_service.py | Production & Packing V1 workflow. |
| backend/app/services/reports_service.py | Operational report orchestration. |
| backend/app/services/code_allocator.py | Collision-safe code allocation. |

### Backend repositories

| Files | Responsibility |
|---|---|
| backend/app/repositories/account_repository.py, financial_year_repository.py, journal_repository.py, finance_report_repository.py | Finance persistence and report queries. |
| backend/app/repositories/crop_master_repository.py, item_repository.py | Crop/item catalogue persistence. |
| backend/app/repositories/customer_repository.py, sale_repository.py | Customer and sales queries. |
| backend/app/repositories/farmer_repository.py, farmer_crop_repository.py, shareholder_repository.py | Farmer-related persistence. |
| backend/app/repositories/inventory_repository.py | Inventory ledger and balance persistence. |
| backend/app/repositories/license_repository.py | License persistence. |
| backend/app/repositories/master_location_repository.py | Shared and GP location queries. |
| backend/app/repositories/organization_repository.py, organization_settings_repository.py | Organization persistence. |
| backend/app/repositories/payment_repository.py, procurement_repository.py | Procurement and payments. |
| backend/app/repositories/reports_repository.py | Report data queries. |
| backend/app/repositories/role_repository.py, user_repository.py | Role and user persistence. |
| backend/app/repositories/village_repository.py | Village persistence. |

### Backend models and schemas

Model files in backend/app/models: account.py, crop_master.py, customer.py, farmer.py, farmer_crop.py, financial_year.py, inventory.py, journal.py, license.py, master_block.py, master_district.py, master_gram_panchayat.py, master_state.py, organization.py, organization_settings.py, payment.py, permission.py, procurement.py, production.py, role.py, role_permission.py, sale.py, shareholder.py, user.py, village.py, villages.py. Each declares ORM entities in its domain. Note villages.py has a duplicate Village mapping; current imports use village.py and the duplicate appeared unreferenced.

Schema files in backend/app/schemas: account.py, crop_master.py, customer.py, dashboard.py, farmer.py, farmer_crop.py, finance_report.py, financial_year.py, inventory.py, item.py, journal.py, license.py, master_location.py, organization.py, organization_settings.py, payment.py, procurement.py, production.py, reports.py, role.py, sale.py, shareholder.py, user.py, village.py. These define API contracts; consult router usage for request/response roles.

### Backend scripts, tests, data and migrations

| Files | Purpose |
|---|---|
| backend/scripts/seed_roles.py | Role seeding. |
| backend/scripts/import_locations.py | Location import utility. |
| backend/scripts/import_lgd_blocks.py | LGD Block import. |
| backend/scripts/import_ministry_fpos.py | Ministry FPO dry-run/import CLI. |
| backend/data/locations.csv | Location source data. |
| backend/data/ministry_district_crosswalk.json | Ministry district crosswalk. |
| backend/tests/postgres_test_safety.py | Guard against tests targeting application DB. |
| backend/tests | postgres_test_safety.py; test_database_logging.py; test_farmer_village_integrity_postgres.py; test_farmers.py; test_finance_enhancements.py; test_finance_phase1.py; test_finance_postgres_lifecycle.py; test_inventory.py; test_inventory_api_idempotency.py; test_inventory_postgres.py; test_item_catalogue.py; test_item_catalogue_postgres.py; test_lgd_block_import.py; test_licenses.py; test_master_gram_panchayats.py; test_ministry_fpo_import.py; test_ministry_fpo_migration_postgres.py; test_organization_settings.py; test_organization_settings_api.py; test_postgres_test_safety.py; test_procurement_inventory_lifecycle.py; test_production.py; test_production_postgres.py; test_reports.py; test_sales_inventory_lifecycle.py; test_shareholders.py; test_villages.py. | Domain, API, service, importer, migration and PostgreSQL lifecycle tests. |
| backend/migrations/env.py, script.py.mako | Alembic environment/template. |
| backend/migrations/versions/*.py | 21 sequential schema revisions, listed in section G. |

### Frontend pages

frontend/src/pages contains: ChartOfAccounts.tsx, CropMasters.tsx, Dashboard.tsx, FarmerCrops.tsx, FarmerDetails.tsx, Farmers.tsx, Finance.tsx, FinanceVouchers.tsx, FinancialYears.tsx, GeneralLedger.tsx, Inventory.tsx, InventoryLedger.tsx, Journals.tsx, Licenses.tsx, Login.tsx, Organizations.tsx, PaymentDetail.tsx, PaymentReceipt.tsx, Payments.tsx, ProcurementDetail.tsx, ProcurementReceipt.tsx, Procurements.tsx, Production.tsx, Reports.tsx, Sales.tsx, Settings.tsx, Shareholders.tsx, TrialBalance.tsx, Users.tsx, Villages.tsx.

### Frontend components, services and utilities

| Directory/files | Responsibility |
|---|---|
| frontend/src/App.tsx, main.tsx | Route tree and application entry. |
| frontend/src/components | AccountForm.tsx; ActionsMenu.tsx; CropMasterActionsMenu.tsx; CropMasterForm.tsx; CustomerForm.tsx; DashboardCards.tsx; DropdownPortal.tsx; FarmerActionsMenu.tsx; FarmerCropActionsMenu.tsx; FarmerCropForm.tsx; FarmerForm.tsx; JournalForm.tsx; LicenseForm.tsx; Navbar.tsx; OrganizationActionsMenu.tsx; OrganizationForm.tsx; PaymentForm.tsx; ProcurementActionsMenu.tsx; ProcurementForm.tsx; ProtectedRoute.tsx; RoleBasedSidebar.tsx; RoleGuard.tsx; SaleForm.tsx; ShareholderActionsMenu.tsx; ShareholderForm.tsx; UserActionsMenu.tsx; UserForm.tsx; UserRoleSelector.tsx; UserStatusToggle.tsx; VillageActionsMenu.tsx; VillageForm.tsx. |
| frontend/src/components/ui | Reusable actions, alerts, badges, buttons, checkbox, cards, empty state, fields, icons, inputs, modal, search, select, skeleton, table, textarea and toast primitives. |
| frontend/src/context/AuthContext.tsx | Frontend identity/token state. |
| frontend/src/layouts/MainLayout.tsx | Authenticated page shell. |
| frontend/src/dashboards | DashboardRouter and Accountant/FPO Admin/Manager/Super Admin/Viewer dashboards. |
| frontend/src/services | api.ts, authService.ts, cropMasterService.ts, farmerCropService.ts, farmerService.ts, financeService.ts, inventoryService.ts, licenseService.ts, locationService.ts, organizationSettingsService.ts, paymentService.ts, procurementService.ts, productionService.ts, reportsService.ts, salesService.ts, shareholderService.ts, userService.ts, villageService.ts. |
| frontend/src/styles.css; frontend/src/styles/tokens.css; frontend/src/styles/components | Global styles, design tokens and actions-menu.css, alert.css, badge.css, button.css, dashboard-card.css, empty-state.css, forms.css, modal.css, search-input.css, skeleton.css and table.css. |
| frontend/src/types, utils | Icon types, formatting/stock/unit helpers and error normalization. |
| frontend/tests | dashboardFormatting, inventorySource, inventoryStock, productionForm, productionSubmit, productionUnits, shareholderCapital (*.test.mjs; run `node --test tests/*.test.mjs`). |

Key project files: AGENTS.md (working rules); PROJECT_STATUS.md (dated status, newer append supersedes old header); TASKS.md (queue, not proof); DECISIONS.md; ROADMAP.md; requirements.txt; frontend/package.json/package-lock.json/tsconfig.json/vite.config.ts; backend/alembic.ini; historical docs/architecture/FPO360_CURRENT_ARCHITECTURE_AUDIT.md.

## E. API reference

There are 137 actual handlers, statically extracted from every APIRouter decorator plus root GET. Router prefixes and decorator paths are combined. Parameters lists endpoint signature names; precise types, path/query/header/body semantics, validation and errors are in router schemas and handlers. “Inspect handler” means a universal rule was not confirmed.

| Method | Path | File | Handler | Signature parameters / response model | Authentication | Role | Organization scope |
|---|---|---|---|---|---|---|---|
| POST | /auth/register | backend/app/api/auth.py | register_user | user, db / UserResponse | No handler dependency | Authenticated user / see router | Public login/token; /me authenticated |
| POST | /auth/login | backend/app/api/auth.py | login_user | user, db / Token | No handler dependency | Authenticated user / see router | Public login/token; /me authenticated |
| GET | /auth/me | backend/app/api/auth.py | get_me | current_user / UserResponse | JWT | Authenticated user / see router | Public login/token; /me authenticated |
| POST | /auth/token | backend/app/api/auth.py | token_login | form_data, db / Token | No handler dependency | Authenticated user / see router | Public login/token; /me authenticated |
| POST | /crop-masters/ | backend/app/api/crop_masters.py | create_crop_master | payload, db, current_user / CropMasterResponse | JWT | Authenticated user / see router | Shared State/District/Block; GP scoped |
| GET | /crop-masters/ | backend/app/api/crop_masters.py | list_crop_masters | db, current_user / list[CropMasterResponse] | JWT | Authenticated user / see router | Shared State/District/Block; GP scoped |
| PUT | /crop-masters/{crop_id} | backend/app/api/crop_masters.py | update_crop_master | crop_id, payload, db, current_user / CropMasterResponse | JWT | Authenticated user / see router | Shared State/District/Block; GP scoped |
| PATCH | /crop-masters/{crop_id}/status | backend/app/api/crop_masters.py | toggle_crop_master_status | crop_id, is_active, db, current_user / CropMasterResponse | JWT | Authenticated user / see router | Shared State/District/Block; GP scoped |
| POST | /customers/ | backend/app/api/customers.py | create_customer | payload, db, current_user / CustomerResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /customers/ | backend/app/api/customers.py | list_customers | db, current_user / list[CustomerResponse] | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /customers/active | backend/app/api/customers.py | list_active_customers | db, current_user / list[CustomerResponse] | JWT | Authenticated user / see router | Service/repository; inspect handler |
| PUT | /customers/{customer_id} | backend/app/api/customers.py | update_customer | customer_id, payload, db, current_user / CustomerResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /dashboard/summary | backend/app/api/dashboard.py | get_dashboard_summary | db, current_user / DashboardSummary | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /dashboard/super-admin | backend/app/api/dashboard.py | get_super_admin_dashboard | db, current_user / SuperAdminDashboard | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /dashboard/fpo-admin | backend/app/api/dashboard.py | get_fpo_admin_dashboard | db, current_user / FPOAdminDashboard | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /dashboard/manager | backend/app/api/dashboard.py | get_manager_dashboard | db, current_user / ManagerDashboard | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /dashboard/accountant | backend/app/api/dashboard.py | get_accountant_dashboard | db, current_user / AccountantDashboard | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /dashboard/viewer | backend/app/api/dashboard.py | get_viewer_dashboard | db, current_user / ViewerDashboard | JWT | Authenticated user / see router | Service/repository; inspect handler |
| POST | /farmer-crops/ | backend/app/api/farmer_crops.py | create_farmer_crop | payload, db, current_user / FarmerCropResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /farmer-crops/ | backend/app/api/farmer_crops.py | list_farmer_crops | db, current_user / list[FarmerCropResponse] | JWT | Authenticated user / see router | Service/repository; inspect handler |
| PUT | /farmer-crops/{record_id} | backend/app/api/farmer_crops.py | update_farmer_crop | record_id, payload, db, current_user / FarmerCropResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| PATCH | /farmer-crops/{record_id}/status | backend/app/api/farmer_crops.py | toggle_farmer_crop_status | record_id, is_active, db, current_user / FarmerCropResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| POST | /farmers/ | backend/app/api/farmers.py | create_farmer | payload, db, current_user / FarmerResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /farmers/ | backend/app/api/farmers.py | list_farmers | db, current_user / list[FarmerResponse] | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /farmers/paginated | backend/app/api/farmers.py | list_farmers_paginated | page, page_size, search, village_id, is_active, gender, is_shareholder, farmer_category, organization_id, db, current_user / PaginatedFarmers | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /farmers/{farmer_id} | backend/app/api/farmers.py | get_farmer | farmer_id, db, current_user / FarmerDetailResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| PUT | /farmers/{farmer_id} | backend/app/api/farmers.py | update_farmer | farmer_id, payload, db, current_user / FarmerResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| PATCH | /farmers/{farmer_id}/status | backend/app/api/farmers.py | toggle_farmer_status | farmer_id, is_active, db, current_user / FarmerResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /finance/accounts/ | backend/app/api/finance_accounts.py | accounts | db, user / list[AccountOut] | JWT | ('Super Admin', 'FPO Admin', 'Accountant', 'Manager', 'Viewer') | Service/repository; inspect handler |
| POST | /finance/accounts/ | backend/app/api/finance_accounts.py | create_account | p, db, user / AccountOut | JWT | ('Super Admin', 'FPO Admin', 'Accountant') | Service/repository; inspect handler |
| GET | /finance/accounts/{id} | backend/app/api/finance_accounts.py | account | id, db, user / AccountOut | JWT | ('Super Admin', 'FPO Admin', 'Accountant', 'Manager', 'Viewer') | Service/repository; inspect handler |
| PUT | /finance/accounts/{id} | backend/app/api/finance_accounts.py | update_account | id, p, db, user / AccountOut | JWT | ('Super Admin', 'FPO Admin', 'Accountant') | Service/repository; inspect handler |
| PATCH | /finance/accounts/{id}/status | backend/app/api/finance_accounts.py | account_status | id, p, db, user / AccountOut | JWT | ('Super Admin', 'FPO Admin', 'Accountant') | Service/repository; inspect handler |
| GET | /finance/journals/ | backend/app/api/finance_journals.py | journals | db, user / list[JournalOut] | JWT | ('Super Admin', 'FPO Admin', 'Accountant', 'Manager', 'Viewer') | Service/repository; inspect handler |
| POST | /finance/journals/ | backend/app/api/finance_journals.py | create_journal | p, db, user / JournalOut | JWT | ('Super Admin', 'FPO Admin', 'Accountant') | Service/repository; inspect handler |
| GET | /finance/journals/{id} | backend/app/api/finance_journals.py | journal | id, db, user / JournalOut | JWT | ('Super Admin', 'FPO Admin', 'Accountant', 'Manager', 'Viewer') | Service/repository; inspect handler |
| PATCH | /finance/journals/{id}/void | backend/app/api/finance_journals.py | void_journal | id, p, db, user / JournalOut | JWT | ('Super Admin', 'FPO Admin', 'Accountant') | Service/repository; inspect handler |
| POST | /finance/journals/{id}/reverse | backend/app/api/finance_journals.py | reverse_journal | id, p, db, user / JournalOut | JWT | ('Super Admin', 'FPO Admin', 'Accountant') | Service/repository; inspect handler |
| GET | /finance/reports/general-ledger | backend/app/api/finance_reports.py | general_ledger | account_id, start_date, end_date, db, user / GeneralLedgerOut | JWT | ('Super Admin', 'FPO Admin', 'Accountant', 'Manager', 'Viewer') | Current organization in report service |
| GET | /finance/reports/trial-balance | backend/app/api/finance_reports.py | trial_balance | financial_year_id, as_on_date, include_zero, db, user / TrialBalanceOut | JWT | ('Super Admin', 'FPO Admin', 'Accountant', 'Manager', 'Viewer') | Current organization in report service |
| GET | /finance/reports/income-expenditure | backend/app/api/finance_reports.py | income_expenditure | financial_year_id, start_date, end_date, db, user / — | JWT | ('Super Admin', 'FPO Admin', 'Accountant', 'Manager', 'Viewer') | Current organization in report service |
| GET | /finance/reports/party-outstandings | backend/app/api/finance_reports.py | party_outstandings | as_on_date, db, user / — | JWT | ('Super Admin', 'FPO Admin', 'Accountant', 'Manager', 'Viewer') | Current organization in report service |
| GET | /finance/reports/cash-bank-summary | backend/app/api/finance_reports.py | cash_bank_summary | as_on_date, db, user / — | JWT | ('Super Admin', 'FPO Admin', 'Accountant', 'Manager', 'Viewer') | Current organization in report service |
| GET | /finance/reports/dashboard | backend/app/api/finance_reports.py | financial_dashboard | financial_year_id, start_date, end_date, as_on_date, db, user / — | JWT | ('Super Admin', 'FPO Admin', 'Accountant', 'Manager', 'Viewer') | Current organization in report service |
| GET | /finance/reports/cash-book | backend/app/api/finance_reports.py | cash_book | account_id, start_date, end_date, db, user / GeneralLedgerOut | JWT | ('Super Admin', 'FPO Admin', 'Accountant', 'Manager', 'Viewer') | Current organization in report service |
| GET | /finance/reports/bank-book | backend/app/api/finance_reports.py | bank_book | account_id, start_date, end_date, db, user / GeneralLedgerOut | JWT | ('Super Admin', 'FPO Admin', 'Accountant', 'Manager', 'Viewer') | Current organization in report service |
| GET | /finance/setup/status | backend/app/api/finance_setup.py | setup_status | db, user / — | JWT | ('Super Admin', 'FPO Admin', 'Accountant', 'Manager', 'Viewer') | Service/repository; inspect handler |
| GET | /finance/setup/ | backend/app/api/finance_setup.py | setup_preview | db, user / — | JWT | ('Super Admin', 'FPO Admin', 'Accountant', 'Manager', 'Viewer') | Service/repository; inspect handler |
| POST | /finance/setup/ | backend/app/api/finance_setup.py | setup | db, user / — | JWT | ('Super Admin', 'FPO Admin', 'Accountant') | Service/repository; inspect handler |
| POST | /finance/vouchers/ | backend/app/api/finance_vouchers.py | create_voucher | payload, db, user / JournalOut | JWT | ('Super Admin', 'FPO Admin', 'Accountant') | Service/repository; inspect handler |
| POST | /finance/vouchers/procurement-payment | backend/app/api/finance_vouchers.py | create_procurement_payment | payload, idempotency_key, db, user / PaymentResponse | JWT | ('Super Admin', 'FPO Admin', 'Accountant') | Service/repository; inspect handler |
| GET | /finance/years/ | backend/app/api/financial_years.py | years | db, user / list[FinancialYearOut] | JWT | ('Super Admin', 'FPO Admin', 'Accountant', 'Manager', 'Viewer') | Service/repository; inspect handler |
| POST | /finance/years/ | backend/app/api/financial_years.py | create_year | p, db, user / FinancialYearOut | JWT | ('Super Admin', 'FPO Admin', 'Accountant') | Service/repository; inspect handler |
| PUT | /finance/years/{id} | backend/app/api/financial_years.py | update_year | id, p, db, user / FinancialYearOut | JWT | ('Super Admin', 'FPO Admin', 'Accountant') | Service/repository; inspect handler |
| PATCH | /finance/years/{id}/current | backend/app/api/financial_years.py | current_year | id, db, user / FinancialYearOut | JWT | ('Super Admin', 'FPO Admin', 'Accountant') | Service/repository; inspect handler |
| PATCH | /finance/years/{id}/lock | backend/app/api/financial_years.py | lock_year | id, locked, db, user / FinancialYearOut | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /inventory/balances | backend/app/api/inventory.py | list_balances | db, current_user / list[InventoryBalanceResponse] | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /inventory/reconciliation | backend/app/api/inventory.py | reconcile_inventory | db, current_user / list[InventoryReconciliationResponse] | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /inventory/ledger | backend/app/api/inventory.py | list_ledger | db, current_user / list[InventoryLedgerResponse] | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /inventory/{crop_id}/ledger | backend/app/api/inventory.py | get_ledger | crop_id, db, current_user / list[InventoryLedgerResponse] | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /inventory/items/{item_id}/ledger | backend/app/api/inventory.py | get_item_ledger | item_id, db, current_user / list[InventoryLedgerResponse] | JWT | Authenticated user / see router | Service/repository; inspect handler |
| POST | /inventory/adjust | backend/app/api/inventory.py | adjust_stock | payload, idempotency_key, db, current_user / InventoryLedgerResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /items/ | backend/app/api/items.py | list_items | search, item_type, is_active, db, current_user / list[ItemResponse] | JWT | ('Super Admin', 'FPO Admin', 'Manager', 'Accountant', 'Viewer') | Service/repository; inspect handler |
| GET | /items/next-code | backend/app/api/items.py | get_next_code | item_type, db, current_user / — | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /items/{item_id} | backend/app/api/items.py | get_item | item_id, db, current_user / ItemResponse | JWT | ('Super Admin', 'FPO Admin', 'Manager', 'Accountant', 'Viewer') | Service/repository; inspect handler |
| POST | /items/ | backend/app/api/items.py | create_item | payload, db, current_user / ItemResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| PUT | /items/{item_id} | backend/app/api/items.py | update_item | item_id, payload, db, current_user / ItemResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| PATCH | /items/{item_id}/status | backend/app/api/items.py | set_item_status | item_id, is_active, db, current_user / ItemResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /licenses/ | backend/app/api/licenses.py | list_licenses | status_filter, license_type, expiry_from, expiry_to, expiring_soon, expiring_within_days, db, user / list[LicenseOut] | JWT | Authenticated user / see router | Service/repository; inspect handler |
| POST | /licenses/ | backend/app/api/licenses.py | create_license | payload, db, user / LicenseOut | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /licenses/{license_id} | backend/app/api/licenses.py | get_license | license_id, db, user / LicenseOut | JWT | Authenticated user / see router | Service/repository; inspect handler |
| PUT | /licenses/{license_id} | backend/app/api/licenses.py | update_license | license_id, payload, db, user / LicenseOut | JWT | Authenticated user / see router | Service/repository; inspect handler |
| PATCH | /licenses/{license_id}/active | backend/app/api/licenses.py | set_license_active | license_id, is_active, db, user / LicenseOut | JWT | Authenticated user / see router | Service/repository; inspect handler |
| DELETE | /licenses/{license_id} | backend/app/api/licenses.py | delete_license | license_id, db, user / LicenseOut | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /masters/states | backend/app/api/masters.py | get_states | db, current_user / list[MasterStateResponse] | JWT | Authenticated user / see router | Shared State/District/Block; GP scoped |
| GET | /masters/districts | backend/app/api/masters.py | get_districts | state_id, db, current_user / list[MasterDistrictResponse] | JWT | Authenticated user / see router | Shared State/District/Block; GP scoped |
| GET | /masters/blocks | backend/app/api/masters.py | get_blocks | district_id, db, current_user / list[MasterBlockResponse] | JWT | Authenticated user / see router | Shared State/District/Block; GP scoped |
| GET | /masters/gram-panchayats | backend/app/api/masters.py | get_gram_panchayats | block_id, organization_id, db, current_user / list[MasterGramPanchayatResponse] | JWT | Authenticated user / see router | Shared State/District/Block; GP scoped |
| POST | /masters/gram-panchayats | backend/app/api/masters.py | create_gram_panchayat | payload, organization_id, db, current_user / MasterGramPanchayatResponse | JWT | Authenticated user / see router | Shared State/District/Block; GP scoped |
| PUT | /masters/gram-panchayats/{gp_id} | backend/app/api/masters.py | update_gram_panchayat | gp_id, payload, organization_id, db, current_user / MasterGramPanchayatResponse | JWT | Authenticated user / see router | Shared State/District/Block; GP scoped |
| PATCH | /masters/gram-panchayats/{gp_id}/status | backend/app/api/masters.py | toggle_gram_panchayat_status | gp_id, is_active, organization_id, db, current_user / MasterGramPanchayatResponse | JWT | Authenticated user / see router | Shared State/District/Block; GP scoped |
| GET | /organizations/{organization_id}/settings | backend/app/api/organization_settings.py | get_organization_settings | organization_id, db, current_user / OrganizationSettingsResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| PUT | /organizations/{organization_id}/settings | backend/app/api/organization_settings.py | update_organization_settings | organization_id, payload, db, current_user / OrganizationSettingsResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| POST | /organizations/ | backend/app/api/organizations.py | create_organization | organization, db, current_user / OrganizationResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /organizations/ | backend/app/api/organizations.py | get_organizations | db, current_user / list[OrganizationResponse] | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /organizations/{organization_id} | backend/app/api/organizations.py | get_organization | organization_id, db, current_user / OrganizationResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| PUT | /organizations/{organization_id} | backend/app/api/organizations.py | update_organization | organization_id, organization, db, current_user / OrganizationResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| POST | /procurements/ | backend/app/api/procurement.py | create_procurement | payload, idempotency_key, db, current_user / ProcurementResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /procurements/ | backend/app/api/procurement.py | list_procurements | db, current_user / list[ProcurementResponse] | JWT | Authenticated user / see router | Service/repository; inspect handler |
| PUT | /procurements/{record_id} | backend/app/api/procurement.py | update_procurement | record_id, payload, db, current_user / ProcurementResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| PATCH | /procurements/{record_id}/status | backend/app/api/procurement.py | toggle_procurement_status | record_id, is_active, db, current_user / ProcurementResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| POST | /production/ | backend/app/api/production.py | create_production | payload, idempotency_key, db, current_user / ProductionResponse | JWT | Authenticated user / see router | DEPRECATED: creates a draft and posts it in one transaction; use /production/drafts |
| POST | /production/drafts | backend/app/api/production.py | create draft | ProductionDraftCreate, Idempotency-Key / ProductionDetailResponse | JWT | Authenticated user / see router | ProductionService lifecycle |
| GET | /production/paginated | backend/app/api/production.py | list paginated | kind, status, date range, search, page / PaginatedProduction | JWT | Authenticated user / see router | ProductionService lifecycle |
| PUT | /production/{production_id} | backend/app/api/production.py | update draft | ProductionDraftCreate / ProductionDetailResponse (DRAFT only) | JWT | Authenticated user / see router | ProductionService lifecycle |
| POST | /production/{production_id}/post | backend/app/api/production.py | post | Idempotency-Key / ProductionDetailResponse | JWT | Authenticated user / see router | ProductionService lifecycle |
| POST | /production/{production_id}/cancel | backend/app/api/production.py | cancel | DRAFT only / ProductionDetailResponse | JWT | Authenticated user / see router | ProductionService lifecycle |
| POST | /production/{production_id}/reverse | backend/app/api/production.py | reverse | ProductionReverse(reason) / ProductionDetailResponse (POSTED only) | JWT | Authenticated user / see router | ProductionService lifecycle |
| GET | /production/ | backend/app/api/production.py | list_production | db, current_user / list[ProductionResponse] | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /production/{production_id} | backend/app/api/production.py | get_production | production_id, db, current_user / ProductionResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /reports/procurement | backend/app/api/reports.py | procurement | from_date, to_date, farmer_id, crop_id, status, search, page, page_size, export, db, user / ReportPage | JWT | ('Super Admin', 'FPO Admin', 'Manager', 'Accountant', 'Viewer') | Current organization in report service |
| GET | /reports/payments | backend/app/api/reports.py | payments | from_date, to_date, farmer_id, payment_method, status, search, page, page_size, export, db, user / ReportPage | JWT | ('Super Admin', 'FPO Admin', 'Manager', 'Accountant', 'Viewer') | Current organization in report service |
| GET | /reports/inventory | backend/app/api/reports.py | inventory | from_date, to_date, crop_id, movement_type, page, page_size, export, db, user / ReportPage | JWT | ('Super Admin', 'FPO Admin', 'Manager', 'Accountant', 'Viewer') | Current organization in report service |
| GET | /reports/sales | backend/app/api/reports.py | sales | from_date, to_date, customer_id, crop_id, payment_status, sale_status, search, page, page_size, export, db, user / ReportPage | JWT | ('Super Admin', 'FPO Admin', 'Manager', 'Accountant', 'Viewer') | Current organization in report service |
| GET | /reports/farmers | backend/app/api/reports.py | farmers | status, search, page, page_size, export, db, user / ReportPage | JWT | ('Super Admin', 'FPO Admin', 'Manager', 'Accountant', 'Viewer') | Current organization in report service |
| GET | /reports/villages | backend/app/api/reports.py | villages | status, search, page, page_size, export, db, user / ReportPage | JWT | ('Super Admin', 'FPO Admin', 'Manager', 'Accountant', 'Viewer') | Current organization in report service |
| GET | /reports/finance-summary | backend/app/api/reports.py | finance_summary | db, user / — | JWT | ('Super Admin', 'FPO Admin', 'Manager', 'Accountant', 'Viewer') | Current organization in report service |
| GET | /reports/licenses | backend/app/api/reports.py | licenses | db, user / — | JWT | ('Super Admin', 'FPO Admin', 'Manager', 'Accountant', 'Viewer') | Current organization in report service |
| POST | /roles/ | backend/app/api/roles.py | create_role | role, db, current_user / RoleResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /roles/ | backend/app/api/roles.py | list_roles | db, current_user / list[RoleResponse] | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /roles/permissions | backend/app/api/roles.py | list_permissions | db, current_user / list[PermissionResponse] | JWT | Authenticated user / see router | Service/repository; inspect handler |
| POST | /roles/permissions | backend/app/api/roles.py | create_permission | permission, db, current_user / PermissionResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /roles/{role_id} | backend/app/api/roles.py | get_role | role_id, db, current_user / RoleResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| POST | /roles/{role_id}/permissions | backend/app/api/roles.py | assign_permissions_to_role | role_id, payload, db, current_user / RoleResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| POST | /sales/ | backend/app/api/sales.py | create_sale | payload, idempotency_key, db, current_user / SaleResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /sales/ | backend/app/api/sales.py | list_sales | db, current_user / list[SaleResponse] | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /sales/{sale_id} | backend/app/api/sales.py | get_sale | sale_id, db, current_user / SaleResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| PUT | /sales/{sale_id} | backend/app/api/sales.py | update_sale | sale_id, payload, db, current_user / SaleResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| PATCH | /sales/{sale_id}/status | backend/app/api/sales.py | toggle_sale_status | sale_id, is_active, db, current_user / SaleResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| POST | /shareholders/ | backend/app/api/shareholders.py | create_shareholder | payload, db, current_user / ShareholderResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /shareholders/ | backend/app/api/shareholders.py | list_shareholders | db, current_user / list[ShareholderResponse] | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /shareholders/{shareholder_id} | backend/app/api/shareholders.py | get_shareholder | shareholder_id, db, current_user / ShareholderResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| PUT | /shareholders/{shareholder_id} | backend/app/api/shareholders.py | update_shareholder | shareholder_id, payload, db, current_user / ShareholderResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| PATCH | /shareholders/{shareholder_id}/status | backend/app/api/shareholders.py | toggle_shareholder_status | shareholder_id, is_active, db, current_user / ShareholderResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /users/ | backend/app/api/users.py | list_users | db, current_user / list[UserResponse] | JWT | Authenticated user / see router | Service/repository; inspect handler |
| POST | /users/ | backend/app/api/users.py | create_user | payload, db, current_user / UserResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /users/{user_id} | backend/app/api/users.py | get_user | user_id, db, current_user / UserResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| PUT | /users/{user_id} | backend/app/api/users.py | update_user | user_id, payload, db, current_user / UserResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| PATCH | /users/{user_id}/status | backend/app/api/users.py | toggle_user_status | user_id, is_active, db, current_user / UserResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| POST | /users/{user_id}/reset-password | backend/app/api/users.py | reset_user_password | user_id, db, current_user / PasswordResetResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| PUT | /users/{user_id}/role | backend/app/api/users.py | assign_role_to_user | user_id, payload, db, current_user / UserResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| POST | /villages/ | backend/app/api/villages.py | create_village | payload, db, current_user / VillageResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /villages/ | backend/app/api/villages.py | list_villages | db, current_user / list[VillageResponse] | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /villages/{village_id} | backend/app/api/villages.py | get_village | village_id, db, current_user / VillageResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| PUT | /villages/{village_id} | backend/app/api/villages.py | update_village | village_id, payload, db, current_user / VillageResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| PATCH | /villages/{village_id}/status | backend/app/api/villages.py | toggle_village_status | village_id, is_active, db, current_user / VillageResponse | JWT | Authenticated user / see router | Service/repository; inspect handler |
| GET | /payments/ | backend/app/routers/payment.py | get_payments | db, current_user / list[PaymentResponse] | JWT | ('Super Admin', 'FPO Admin', 'Manager', 'Accountant', 'Viewer') | Service/repository; inspect handler |
| GET | /payments/{payment_id} | backend/app/routers/payment.py | get_payment | payment_id, db, current_user / PaymentResponse | JWT | ('Super Admin', 'FPO Admin', 'Manager', 'Accountant', 'Viewer') | Service/repository; inspect handler |
| POST | /payments/ | backend/app/routers/payment.py | create_payment | payment, idempotency_key, db, current_user / PaymentResponse | JWT | ('Super Admin', 'FPO Admin', 'Manager', 'Accountant') | Service/repository; inspect handler |
| PUT | /payments/{payment_id} | backend/app/routers/payment.py | update_payment | payment_id, payment, db, current_user / PaymentResponse | JWT | ('Super Admin', 'FPO Admin', 'Manager', 'Accountant') | Service/repository; inspect handler |
| PATCH | /payments/{payment_id}/status | backend/app/routers/payment.py | toggle_payment_status | payment_id, is_active, db, current_user / PaymentResponse | JWT | ('Super Admin', 'FPO Admin', 'Manager', 'Accountant') | Service/repository; inspect handler |
| PATCH | /payments/{payment_id}/void | backend/app/routers/payment.py | void_payment | payment_id, payload, db, current_user / PaymentResponse | JWT | ('Super Admin', 'FPO Admin', 'Manager', 'Accountant') | Service/repository; inspect handler |
| GET | / | backend/app/main.py | home | — / dict | Public | None | No tenant scope |

Authorization pattern: require_roles checks user role-name values; get_current_user gives JWT authentication only unless paired with a role dependency. Frontend role visibility is not API authorization.

## F. Database architecture

There are 30 ORM classes across 26 model files (including duplicate Village declaration). Principal tables: accounts, crop_masters, customers, farmers, farmer_crops, financial_years, inventory_ledger, inventory_balances, inventory_create_requests, journal_entries, journal_lines, licenses, master_blocks, master_districts, master_gram_panchayats, master_states, organizations, organization_settings, payments, permissions, procurements, production_records/inputs, roles, role_permissions, sales, shareholders, users, villages.

| Model/table | Main key fields / FK relationships (verify exact types in model) | Scope/constraints |
|---|---|---|
| Organization / organizations | org identity and geography references; related users/farmers/villages and business records | Organization parent for operational data. |
| User / users; Role / roles; Permission / permissions; RolePermission | User links Role and optional Organization; RolePermission links Role/Permission | Role/permission master and tenant user assignment. |
| MasterState, MasterDistrict, MasterBlock | Shared parent hierarchy State→District→Block | District/Block source identifiers and parent uniqueness are defined in models/migrations. |
| MasterGramPanchayat | Block and optional/required organization linkage per migration/model | Tenant scoped; legacy records may be nullable organization. |
| Village / villages | Organization, nullable State/District/Block/GP references; Farmers relationship | GP/name and normalized duplicate guards; legacy text fields retained. |
| Farmer / farmers | Organization and nullable Village; Shareholder, FarmerCrop, Procurement, Payment | Farmer delete blocked by operational dependent records; category and land fields. |
| Shareholder / shareholders | One-to-one Farmer plus Organization | Farmer unique relationship. |
| FarmerCrop / farmer_crops | Farmer, CropMaster, Organization | Tenant-linked farmer crop records. |
| CropMaster / crop_masters | Crop/item code and optional Organization | Check constraints distinguish shared agricultural commodity and owned commercial items. |
| Procurement / procurements | Farmer, CropMaster, Organization | Inventory lifecycle is service-managed. |
| Payment / payments | Farmer, Procurement, Organization; optional tenant-scoped Account/JournalEntry | Idempotency and unique journal linkage; composite organization FKs. |
| InventoryLedger / inventory_ledger | Organization, item (legacy crop_id), reversal self-reference | Numeric quantities, idempotency and source linkage. |
| InventoryBalance / inventory_balances | Organization and item composite identity | Materialized/current balance state. |
| Customer / customers; Sale / sales | Sale to Customer, CropMaster, Organization | Sales inventory lifecycle. |
| Account / accounts; FinancialYear / financial_years | Organization; year/user fields | Composite tenant uniqueness/references. |
| JournalEntry / journal_entries; JournalLine / journal_lines | Entry→Organization/FinancialYear; line→Entry/Account by composite tenant keys | Balanced-posting and lifecycle protections include PostgreSQL migration logic/triggers. Party id is polymorphic with constrained party type, not a normal FK. |
| License / licenses | Organization and user references | Status/active behavior. |
| ProductionRecord/Input | Organization, record/input dependency | Narrow Production & Packing V1. |

Relationship outline supported by ORM declarations: Organization→User/Farmer/operational entities/GP/Village/Finance/License; Farmer→Village/Shareholder/FarmerCrop/Procurement/Payment; State→District→Block→GP→Village; CropMaster→FarmerCrop/Procurement and item use; FinancialYear→JournalEntry→JournalLine→Account; ProductionRecord→ProductionInput. See model relationships for cardinality. No universal tenant query filter was confirmed. Inventory crop_id uses legacy item naming. CropMaster supports shared commodities and organization-owned commercial items.

Duplicate mapping hazard: backend/app/models/villages.py declares a second Village mapping on villages. Current imports found use backend/app/models/village.py and the duplicate appeared unreferenced. Confirm references before editing.

## G. Database migrations

There are 21 revision files, linear source graph to 0021. Latest project status records the development DB at 0021; this task did not query the database.

| Revision | File | Purpose |
|---|---|---|
| 0001 | backend/migrations/versions/0001_initial_schema.py | Initial schema. |
| 0002 | backend/migrations/versions/0002_add_villages_table.py | Villages. |
| 0003 | backend/migrations/versions/0003_add_master_locations.py | Shared location masters. |
| 0004 | backend/migrations/versions/0004_add_farmers_table.py | Farmers. |
| 0005 | backend/migrations/versions/0005_add_shareholders_table.py | Shareholders. |
| 0006 | backend/migrations/versions/0006_add_crop_commodity_tables.py | Crop/commodity masters. |
| 0007 | backend/migrations/versions/0007_add_procurement_table.py | Procurement. |
| 0008 | backend/migrations/versions/0008_add_payments.py | Payments. |
| 0009 | backend/migrations/versions/0009_create_inventory_ledger.py | Inventory ledger. |
| 0010 | backend/migrations/versions/0010_add_customers_and_sales.py | Customers and sales. |
| 0011 | backend/migrations/versions/0011_add_financial_years_and_accounts.py | Finance years/accounts. |
| 0012 | backend/migrations/versions/0012_add_journal_tables.py | Journal tables and controls. |
| 0013 | backend/migrations/versions/0013_add_licenses.py | Licenses. |
| 0014 | backend/migrations/versions/0014_evolve_crop_masters_to_item_catalogue.py | Typed Item Catalogue. |
| 0015 | backend/migrations/versions/0015_upgrade_inventory_ledger.py | Inventory item reference upgrade and preflight. |
| 0016 | backend/migrations/versions/0016_inventory_create_request_keys.py | Inventory idempotency keys. |
| 0017 | backend/migrations/versions/0017_create_production_packing.py | Production/Packing V1. |
| 0018 | backend/migrations/versions/0018_add_finance_vouchers_and_payment_links.py | Voucher metadata and payment links. |
| 0019 | backend/migrations/versions/0019_farmer_land_and_village_hierarchy.py | Farmer land/Village hierarchy. |
| 0020 | backend/migrations/versions/0020_lgd_blocks_and_organization_gram_panchayats.py | LGD blocks and organization GPs. |
| 0021 | backend/migrations/versions/0021_farmer_village_delete_and_duplicate_guards.py | Delete and duplicate safeguards. |

Inspect revision/down_revision and exact operations before migration work. Upgrade/downgrade and PostgreSQL-specific semantics matter; no migration was run for this guide.

## H. Authentication, authorization and tenant isolation

Auth API provides registration, JSON login, OAuth2 form token and current-user lookup. JWT helper reads signing configuration from environment; Passlib password helper uses bcrypt-compatible hashing. OAuth2 tokenUrl is /auth/token. Current-user dependency validates token and loads an active DB user. require_roles checks role names. Registration handler has no authentication dependency; public-registration intent is not confirmed.

Role and Permission models/APIs exist, but inspected route dependencies use role-name checks; do not infer granular Permission enforcement. Frontend ProtectedRoute, RoleGuard and sidebar only control UI. Backend must enforce access independently.

Tenant filtering is per service/repository, not a universal SQLAlchemy filter. Operational services commonly scope by authenticated user organization; selected finance relationships use composite tenant FKs. State/District/Block are shared. GP/Village are organization-scoped. Super Admin behavior varies by endpoint. Validate both related entities’ organization IDs. Reports and Finance services require organization context according to source. This is not a security certification.

## I. Frontend architecture

main.tsx imports global CSS and mounts App. App defines BrowserRouter routes and AuthProvider. Login is public; protected routes use ProtectedRoute and MainLayout. MainLayout combines Navbar/sidebar. RoleGuard is selective; sidebar role filter is visibility only. Roles/permissions pages show ComingSoon although backend APIs exist.

Feature pages call frontend/src/services modules, which use services/api.ts. Axios base URL is /api, attaches JWT from localStorage key fpo360_token, and clears token/redirects after 401. AuthContext restores token through /auth/me. Forms use local state and shared form controls, modal, select, toast and table components. No Redux/query/form-framework dependency found. CSS/token system is present; Tailwind/ShadCN not confirmed. Report page/service handle CSV. Example: Farmers page → FarmerForm → farmerService → Axios → farmers router/service/repository.

## J. Backend architecture

backend/app/main.py creates FastAPI, configures CORS and includes API routers. Router layer defines paths, dependency checks and Pydantic schemas. Services coordinate business validation and multi-entity operations; repositories implement DB queries; SQLAlchemy models define relations. database.py loads environment config, creates engine/session factory and yields/closes session in get_db. Alembic env configures metadata. Transaction ownership varies by service; inspect local pattern. Inventory and finance cross-module effects use application services. DB constraints/triggers enforce selected invariants. Errors use FastAPI HTTPException and service validation. No background scheduler was found.

## K. Development and testing guide

Commands below are derived from configuration and were not run for this documentation task.

| Purpose | Command / directory |
|---|---|
| Install Python deps if authorized | python -m pip install -r requirements.txt (root) |
| Backend dev server | ..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8001 (backend) |
| Frontend dev server | npm run dev (frontend) |
| Frontend build and TS | npm run build (frontend: tsc && vite build) |
| Backend tests | ..\.venv\Scripts\python.exe -m pytest (backend); PostgreSQL tests need safe disposable DB config. |
| Frontend utility tests | node --test tests/*.test.mjs (frontend); no package test script. |
| Alembic current | ..\.venv\Scripts\python.exe -m alembic current (backend, read-only). |
| Alembic upgrade | ..\.venv\Scripts\python.exe -m alembic upgrade head (backend, writes DB; explicit authorization/verified target required). |
| OpenAPI | Start API then http://127.0.0.1:8001/docs; not live checked. |

No Docker commands are documented because Docker files were not found. PostgreSQL tests use backend/tests/postgres_test_safety.py and must target a disposable database, never the application DB.

## L. Current project status

Latest dated project notes (2026-12-08) record Ministry integration and 755 FDRVC Organizations verified; Farmer classification and seven demo Village hierarchy completions without a migration; development DB at 0021; and existing data preserved. These are project records, not fresh DB queries in this documentation task. Notes report backend/PostgreSQL tests and frontend build from that work. Do not rerun Ministry import without a scoped task.

Production & Packing V1 is accepted in narrow scope. Finance Phase 1 exists but docs say not production-ready and list UAT/accounting scope gaps. Next planned work is a read-only Finance audit. Older headers/docs may be stale. Current checkout contains substantial uncommitted work; inspect git status before future edits.

## M. Architecture and implementation conventions

- Reuse existing modules and inspect AGENTS.md/current worktree.
- Keep routers at HTTP boundary, business workflows in services, queries in repositories, persistence in models, contracts in Pydantic schemas.
- Derive tenant identity from authenticated user, never client-supplied organization ID; validate related entity tenant IDs.
- Enforce authorization in backend; route/sidebar guards are not security.
- Preserve history/inactive operational records and honor restrictive foreign keys.
- Reuse canonical inventory/finance posting and idempotency services.
- Follow local CSS tokens, shared components, page/service, loading/error/toast patterns.
- Migrations are numbered and linear; review PostgreSQL semantics, downgrade and data preservation; test on disposable database.
- Backend tests are pytest-compatible with guarded PostgreSQL suites. Frontend utility tests use Node. Report skips and database type accurately.

## N. Known gaps and unresolved questions

| Finding | Evidence / status |
|---|---|
| Registration policy | Register handler has no auth dependency; public intent is unknown. |
| Granular permissions | Models/API exist; observed router checks use role names. |
| Tenant isolation | No global filter; each service/repository requires review. |
| Farmer category basis | Recent implementation/notes use total cultivated acres converted to hectares; owned/leased business meaning remains a caveat. |
| Duplicate Village ORM class | backend/app/models/villages.py and backend/app/models/village.py map the same table; latter appears active. |
| Finance readiness | Project status says not production-ready and lists UAT/scope gaps. |
| Stale docs | Historical architecture audit predates Item Catalogue/Inventory; status header predates later appended updates. |
| Finance cross-org test coverage | Older project notes identify authenticated HTTP tampering gap; revalidate current tests. |
| Runtime verification | No DB query/revision, API liveness, browser, tests or build were run for this documentation task; secret environment file was not opened. |
| Deployment docs | README, Docker/compose, CI/deploy manifests absent; database/deployment directories empty. |
| Untracked source data | Workbook/reports/snapshots are existing user artifacts; do not reproduce personal contacts. |

This guide is a navigation and architecture reference, not a substitute for source review, focused tests, migration review, live database verification, or current Git status. Details marked unknown require inspection rather than assumption.
