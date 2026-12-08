"""Validate and plan Ministry FPO workbook geography and organization reconciliation."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
import hashlib
from pathlib import Path
import re
import unicodedata

from openpyxl import load_workbook
from sqlalchemy.orm import Session

from app.models.master_block import MasterBlock
from app.models.master_district import MasterDistrict
from app.models.master_state import MasterState
from app.models.organization import Organization
from app.models.organization_settings import OrganizationSettings


WORKSHEET = "20261202_115152 - Copy"
REQUIRED_COLUMNS = (
    "State Name", "State Code", "District Name", "District code", "Block Name", "Block code",
    "IA Name", "Date Of Incorporation", "FPO Name", "fpo_reg_no", "Fpo_login_id", "FPO_PAN_NO",
    "GSTIN", "FPO_Office_Address", "Primary_crop", "Secondary_crop", "Cbbo Name", "CBBO Unique ID",
    "CBBO Contact Person", "CBBO Contact Email", "CBBO Contact No",
)
IMPORTANT_COLUMNS = REQUIRED_COLUMNS


def normalize(value):
    if value is None:
        return ""
    return " ".join(unicodedata.normalize("NFKC", str(value)).split()).casefold()


def normalize_location_name(value):
    """Canonicalize case, whitespace, and punctuation without fuzzy spelling."""
    return "".join(char for char in unicodedata.normalize("NFKC", str(value or "")).casefold()
                   if char.isalnum())


def display(value):
    return " ".join(str(value).split()) if value is not None else None


@dataclass
class MinistryImportPlan:
    report: dict
    state_updates: list[dict]
    district_updates: list[dict]
    block_inserts: list[dict]
    block_updates: list[dict]
    organization_inserts: list[dict] = field(default_factory=list)
    organization_updates: list[dict] = field(default_factory=list)
    organization_address_updates: list[dict] = field(default_factory=list)
    eligible_rows: list[dict] = field(default_factory=list)
    excluded_rows: list[dict] = field(default_factory=list)

    @property
    def can_apply(self):
        geo = self.report["geography"]
        return geo.get("schema_ready", False) and not geo["conflicts"] and bool(self.eligible_rows)


class MinistryFpoImportService:
    """Validate, plan, and transactionally import Ministry FPO data."""

    @staticmethod
    def read_workbook(path: str | Path):
        source = Path(path)
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        workbook = load_workbook(source, read_only=True, data_only=True)
        if WORKSHEET not in workbook.sheetnames:
            raise ValueError(f"Required worksheet not found: {WORKSHEET}")
        sheet = workbook[WORKSHEET]
        iterator = sheet.iter_rows(values_only=True)
        header = next(iterator, None)
        if not header:
            raise ValueError("Worksheet is empty")
        header = [str(value).strip() if value is not None else "" for value in header]
        required_by_normalized = {normalize(name): name for name in REQUIRED_COLUMNS}
        canonical_header = [required_by_normalized.get(normalize(value), value) for value in header]
        missing_columns = [name for name in REQUIRED_COLUMNS if name not in canonical_header]
        if missing_columns:
            raise ValueError(f"Required workbook columns are missing: {missing_columns}")
        rows = []
        for row_number, values in enumerate(iterator, 2):
            if not any(value is not None and str(value).strip() for value in values):
                continue
            rows.append({"row_number": row_number, **dict(zip(canonical_header, values))})
        workbook.close()
        return rows, {"file_name": source.name, "sha256": digest, "worksheet": WORKSHEET}

    @staticmethod
    def validate_rows(rows):
        missing = {column: 0 for column in IMPORTANT_COLUMNS}
        missing_block_code_rows = []
        for row in rows:
            for column in IMPORTANT_COLUMNS:
                value = row.get(column)
                if value is None or (isinstance(value, str) and not value.strip()):
                    missing[column] += 1
                    if column == "Block code":
                        missing_block_code_rows.append(row["row_number"])

        def unique(column):
            return len({normalize(row.get(column)) for row in rows if normalize(row.get(column))})

        duplicate_ids = {}
        for column in ("fpo_reg_no", "Fpo_login_id", "FPO_PAN_NO", "GSTIN"):
            groups = defaultdict(list)
            for row in rows:
                value = normalize(row.get(column))
                if value:
                    groups[value].append(row["row_number"])
            duplicate_ids[column] = [
                ({"value": value} if column == "fpo_reg_no" else {}) | {"rows": row_numbers}
                for value, row_numbers in groups.items() if len(row_numbers) > 1
            ]

        code_conflicts = {}
        codes_reused_across_parents = {}
        same_parent_name_variants = {}
        location_configs = (
            ("State Code", "State Name", (), "state"),
            ("District code", "District Name", ("State Code",), "district"),
            ("Block code", "Block Name", ("State Code", "District code", "District Name"), "block"),
        )
        for code_column, name_column, parent_columns, label in location_configs:
            by_parent_code = defaultdict(set)
            rows_by_parent_code = defaultdict(list)
            parents_by_code = defaultdict(set)
            by_parent_name = defaultdict(set)
            name_parents = defaultdict(set)
            for row in rows:
                code, name = normalize(row.get(code_column)), normalize(row.get(name_column))
                parent = tuple(normalize(row.get(parent_column)) for parent_column in parent_columns)
                if code and name:
                    by_parent_code[(parent, code)].add(name)
                    rows_by_parent_code[(parent, code)].append(row["row_number"])
                    parents_by_code[code].add(parent)
                    by_parent_name[(parent, name)].add(code)
                    name_parents[name].add(parent)
            code_conflicts[label] = [
                {"parent_codes": parent, "code": code, "names": sorted(names),
                 "rows": rows_by_parent_code[(parent, code)]}
                for (parent, code), names in by_parent_code.items() if len(names) > 1
            ]
            codes_reused_across_parents[label] = [
                {"code": code, "parent_geographies": sorted(parents),
                 "names": sorted({name for (parent, item_code), names in by_parent_code.items()
                                  if item_code == code for name in names})}
                for code, parents in parents_by_code.items() if len(parents) > 1
            ]
            same_parent_name_variants[label] = [
                {"parent_codes": parent, "name": name, "codes": sorted(codes)}
                for (parent, name), codes in by_parent_name.items() if len(codes) > 1
            ]
            same_parent_name_variants[label + "_name_parents"] = [
                {"name": name, "parent_count": len(parents), "parents": sorted(parents)} for name, parents in name_parents.items()
                if len(parents) > 1
            ]

        reg_values = [display(row.get("fpo_reg_no")) for row in rows if display(row.get("fpo_reg_no"))]
        numeric_registration_values = [value for value in reg_values if value.isdigit()]
        short_registration_values = [value for value in reg_values if len(value) <= 3]
        long_registration_values = [value for value in reg_values if len(value) > 30]
        duplicate_names = defaultdict(list)
        for row in rows:
            name = normalize(row.get("FPO Name"))
            if name:
                duplicate_names[name].append(row)
        invalid_dates, future_dates, valid_dates = [], [], []
        for row in rows:
            value = row.get("Date Of Incorporation")
            if value is None:
                continue
            if isinstance(value, datetime):
                parsed = value.date()
            elif isinstance(value, date):
                parsed = value
            else:
                try:
                    parsed = datetime.fromisoformat(str(value)).date()
                except (ValueError, TypeError):
                    invalid_dates.append(row["row_number"])
                    continue
            if parsed > date.today():
                future_dates.append(row["row_number"])
            valid_dates.append(parsed)

        composite_duplicates = {}
        for label, columns in (
            ("registration_and_login", ("fpo_reg_no", "Fpo_login_id")),
            ("name_address_registration", ("FPO Name", "FPO_Office_Address", "fpo_reg_no")),
            ("name_state_district_block", ("FPO Name", "State Name", "District Name", "Block Name")),
        ):
            groups = defaultdict(list)
            for row in rows:
                key = tuple(normalize(row.get(column)) for column in columns)
                if all(key):
                    groups[key].append(row["row_number"])
            composite_duplicates[label] = [row_numbers for row_numbers in groups.values() if len(row_numbers) > 1]

        return {
            "total_rows": len(rows),
            "unique_counts": {
                "state_names": unique("State Name"), "state_codes": unique("State Code"),
                "district_names": unique("District Name"), "district_codes": unique("District code"),
                "block_names_case_space_normalized": unique("Block Name"),
                "block_names_raw_trimmed": len({display(row.get("Block Name")) for row in rows if display(row.get("Block Name"))}),
                "block_codes": unique("Block code"), "registration_numbers": unique("fpo_reg_no"),
                "login_ids": unique("Fpo_login_id"),
            },
            "missing_values": {key: value for key, value in missing.items() if value},
            "missing_block_code_rows": missing["Block code"],
            "missing_block_code_row_numbers": missing_block_code_rows,
            "duplicate_identifiers": duplicate_ids,
            "geography_code_name_conflicts": code_conflicts,
            "codes_reused_across_parent_geographies": codes_reused_across_parents,
            "same_parent_name_with_multiple_codes": same_parent_name_variants,
            "suspicious_registration_values": {
                "numeric_only": {"count": len(numeric_registration_values), "values": numeric_registration_values},
                "at_most_3_characters": {"count": len(short_registration_values), "values": short_registration_values},
                "over_30_characters": {"count": len(long_registration_values), "values": long_registration_values},
            },
            "duplicate_fpo_names": [
                {"name": display(group[0].get("FPO Name")), "rows": [row["row_number"] for row in group],
                 "locations": [{"state": display(row.get("State Name")), "district": display(row.get("District Name")),
                                "block": display(row.get("Block Name"))} for row in group]}
                for group in duplicate_names.values() if len(group) > 1
            ],
            "invalid_incorporation_date_rows": invalid_dates,
            "future_incorporation_date_rows": future_dates,
            "incorporation_date_range": {
                "earliest": min(valid_dates).isoformat() if valid_dates else None,
                "latest": max(valid_dates).isoformat() if valid_dates else None,
            },
            "duplicate_fpo_composite_records": composite_duplicates,
        }

    @classmethod
    def build_plan(cls, rows, provenance, states, districts, blocks, organizations, users=(), *, schema_ready=True,
                   district_aliases=None):
        quality = cls.validate_rows(rows)
        errors, conflicts = [], []
        state_updates, district_updates, block_inserts, block_updates = [], [], [], []
        for entity, items in quality["geography_code_name_conflicts"].items():
            for item in items:
                conflicts.append({"entity": entity, **item,
                                  "reason": f"Source {entity.title()} code has multiple names within its parent geography"})
        if not schema_ready:
            errors.append({"reason": "Migration 0020 schema is not present; geography code columns are unavailable"})

        states_by_name, states_by_code = defaultdict(list), defaultdict(list)
        for item in states:
            states_by_name[normalize(item.state_name)].append(item)
            for code in (getattr(item, "ministry_state_code", None), item.state_code):
                if normalize(code):
                    states_by_code[normalize(code)].append(item)
        district_by_state_name, district_by_state_canonical_name, district_by_state_code = defaultdict(list), defaultdict(list), defaultdict(list)
        for item in districts:
            district_by_state_name[(item.state_id, normalize(item.district_name))].append(item)
            district_by_state_canonical_name[(item.state_id, normalize_location_name(item.district_name))].append(item)
            if normalize(getattr(item, "ministry_district_code", None)):
                district_by_state_code[(item.state_id, normalize(item.ministry_district_code))].append(item)

        states_resolved = {}
        for code, name in {(normalize(r.get("State Code")), normalize(r.get("State Name"))) for r in rows}:
            named = states_by_name[name]
            coded = states_by_code[code]
            if len(named) > 1 or len(coded) > 1 or (named and coded and named[0].id != coded[0].id):
                conflicts.append({"state_code": code, "state_name": name, "reason": "State name and code identify conflicting existing master rows"})
                continue
            match = coded[0] if coded else named[0] if named else None
            if match is None:
                source = next(r for r in rows if normalize(r.get("State Code")) == code and normalize(r.get("State Name")) == name)
                errors.append({"state_code": display(source.get("State Code")), "state_name": display(source.get("State Name")),
                               "reason": "No existing State maps to this Ministry name/code; explicit mapping is required"})
                continue
            states_resolved[(code, name)] = match
            existing_code = normalize(getattr(match, "ministry_state_code", None))
            if existing_code and existing_code != code:
                conflicts.append({"state_id": match.id, "state_name": name, "existing_ministry_code": match.ministry_state_code,
                                  "source_code": code, "reason": "Existing Ministry State Code conflicts"})
            elif not existing_code and schema_ready:
                state_updates.append({"state_id": match.id, "state_name": match.state_name,
                                      "ministry_state_code": display(next(r["State Code"] for r in rows if normalize(r.get("State Code")) == code and normalize(r.get("State Name")) == name))})

        districts_resolved = {}
        district_alias_matches = []
        source_districts = {}
        for row in rows:
            state_key = (normalize(row.get("State Code")), normalize(row.get("State Name")))
            if state_key not in states_resolved:
                continue
            state = states_resolved[state_key]
            dcode, dname = normalize(row.get("District code")), normalize(row.get("District Name"))
            key = (normalize(row.get("State Code")), dcode, normalize_location_name(row.get("District Name")))
            source_districts[key] = (state, row)
        for key, (state, row) in source_districts.items():
            _, code, name = key
            state_id = state.id
            coded = district_by_state_code[(state_id, code)] if code else []
            named = district_by_state_name[(state_id, name)]
            if not named:
                # Punctuation/spacing-only aliases are deterministic within
                # the parent State. Fuzzy spelling matches are never applied.
                named = district_by_state_canonical_name[(state_id, normalize_location_name(row.get("District Name")))]
            alias_key = (normalize(row.get("State Code")), normalize(row.get("District code")))
            alias = (district_aliases or {}).get(alias_key)
            if not named and alias and normalize(alias.get("ministry_district_name")) == normalize(row.get("District Name")):
                alias_name = normalize(alias.get("master_district_name"))
                named = [item for item in districts if item.state_id == state_id
                         and normalize(item.district_name) == alias_name]
                if len(named) == 1:
                    district_alias_matches.append({
                        "state_code": display(row.get("State Code")),
                        "district_code": display(row.get("District code")),
                        "ministry_district_name": display(row.get("District Name")),
                        "master_district_name": named[0].district_name,
                        "district_id": named[0].id,
                    })
            if len(coded) > 1 or len(named) > 1 or (coded and named and coded[0].id != named[0].id):
                conflicts.append({"state_id": state_id, "district_code": code, "district_name": name,
                                  "reason": "District name and parent-scoped code identify conflicting existing master rows"})
                continue
            match = coded[0] if coded else named[0] if named else None
            if match is None:
                affected_rows = [r["row_number"] for r in rows
                                 if normalize(r.get("State Code")) == normalize(row.get("State Code"))
                                 and normalize(r.get("District code")) == normalize(row.get("District code"))
                                 and normalize(r.get("District Name")) == normalize(row.get("District Name"))]
                errors.append({"state_id": state_id, "district_code": display(row.get("District code")), "district_name": display(row.get("District Name")),
                               "source_rows": affected_rows,
                               "reason": "District has no existing name/code mapping; an authoritative mapping or explicit master creation is required"})
                continue
            districts_resolved[key] = match
            existing_code = normalize(getattr(match, "ministry_district_code", None))
            if existing_code and existing_code != code:
                conflicts.append({"district_id": match.id, "district_name": name, "existing_ministry_code": match.ministry_district_code,
                                  "source_code": code, "reason": "Existing Ministry District Code conflicts"})
            elif not existing_code and schema_ready:
                district_updates.append({"district_id": match.id, "district_name": match.district_name,
                                         "ministry_district_code": display(row.get("District code"))})

        blocks_by_parent_code = defaultdict(list)
        blocks_by_parent_name = defaultdict(list)
        for item in blocks:
            code = normalize(getattr(item, "lgd_block_code", None))
            if code:
                blocks_by_parent_code[(item.district_id, code)].append(item)
            blocks_by_parent_name[(item.district_id, normalize(item.block_name))].append(item)

        source_blocks = {}
        for row in rows:
            dkey = (normalize(row.get("State Code")), normalize(row.get("District code")), normalize_location_name(row.get("District Name")))
            district = districts_resolved.get(dkey)
            if district is None:
                continue
            code, name = normalize(row.get("Block code")), normalize(row.get("Block Name"))
            if not code:
                continue
            key = (district.id, code)
            values = source_blocks.setdefault(key, {"district": district, "row": row, "names": set(), "rows": []})
            values["names"].add(name)
            values["rows"].append(row["row_number"])
        for (district_id, code), source in source_blocks.items():
            district, row, names, source_rows = source["district"], source["row"], source["names"], source["rows"]
            if len(names) > 1:
                conflicts.append({"district_id": district_id, "block_code": code, "source_rows": source_rows,
                                  "block_names": sorted(names), "reason": "Block Code has multiple names within the same District"})
                continue
            name = normalize(row.get("Block Name"))
            existing = blocks_by_parent_code[(district_id, code)]
            legacy = blocks_by_parent_name[(district_id, name)]
            if len(existing) > 1 or (existing and legacy and existing[0].id not in {b.id for b in legacy}):
                conflicts.append({"district_id": district_id, "block_code": code,
                                  "reason": "Block Code and name identify conflicting existing master rows"})
                continue
            if existing:
                current = existing[0]
                if normalize(current.block_name) != name:
                    conflicts.append({"block_id": current.id, "district_id": district_id, "block_code": code,
                                      "source_name": display(row.get("Block Name")), "existing_name": current.block_name,
                                      "reason": "Existing Block Code has a different name"})
                else:
                    continue
            elif len(legacy) > 1:
                conflicts.append({"district_id": district_id, "block_code": code,
                                  "reason": "Multiple existing Blocks match this name in the District"})
            elif len(legacy) == 1:
                existing_code = normalize(getattr(legacy[0], "lgd_block_code", None))
                if existing_code and existing_code != code:
                    conflicts.append({"block_id": legacy[0].id, "district_id": district_id,
                                      "source_block_code": display(row.get("Block code")),
                                      "existing_block_code": legacy[0].lgd_block_code,
                                      "reason": "Existing Block name is already associated with a different source code"})
                elif not existing_code:
                    block_updates.append({"block_id": legacy[0].id, "district_id": district_id,
                                          "block_code": display(row.get("Block code")),
                                          "block_name": display(row.get("Block Name")), **provenance})
            else:
                block_inserts.append({"district_id": district_id, "district_name": district.district_name,
                                      "block_code": display(row.get("Block code")),
                                      "block_name": display(row.get("Block Name")), **provenance})

        registrations = defaultdict(list)
        login_ids = defaultdict(list)
        for row in rows:
            code = normalize(row.get("fpo_reg_no"))
            if code:
                registrations[code].append(row)
            login_id = normalize(row.get("Fpo_login_id"))
            if login_id:
                login_ids[login_id].append(row)
        users_by_org = defaultdict(list)
        for user in users:
            if user.organization_id is not None and normalize(user.email):
                users_by_org[user.organization_id].append(user)
        duplicate_registrations = [
            {"registration_number": display(items[0].get("fpo_reg_no")),
             "source_rows": [item["row_number"] for item in items],
             "fpo_names": [display(item.get("FPO Name")) for item in items]}
            for items in registrations.values() if len(items) > 1
        ]
        source_by_reg = registrations
        reconciled, unmatched, multiple = [], [], []
        for org in organizations:
            candidates = source_by_reg.get(normalize(org.registration_number), [])
            match_method = "registration_number"
            if not candidates:
                login_candidates = {
                    row["row_number"]: row
                    for user in users_by_org.get(org.id, [])
                    for row in login_ids.get(normalize(user.email), [])
                }
                candidates = list(login_candidates.values())
                match_method = "login_id_to_user_email"
            if len(candidates) == 1:
                row = candidates[0]
                source_state_key = (normalize(row.get("State Code")), normalize(row.get("State Name")))
                source_district_key = (normalize(row.get("State Code")), normalize(row.get("District code")), normalize_location_name(row.get("District Name")))
                expected_state = states_resolved.get(source_state_key)
                expected_district = districts_resolved.get(source_district_key)
                expected_blocks = blocks_by_parent_code.get(
                    (expected_district.id, normalize(row.get("Block code"))) if expected_district else (-1, ""), []
                )
                existing_location = {
                    "state": getattr(org, "state", None), "district": getattr(org, "district", None),
                    "state_id": getattr(org, "state_id", None), "district_id": getattr(org, "district_id", None),
                    "block_id": getattr(org, "block_id", None),
                }
                comparisons = {
                    "state_name": None if not existing_location["state"] else normalize(existing_location["state"]) == normalize(row.get("State Name")),
                    "district_name": None if not existing_location["district"] else normalize(existing_location["district"]) == normalize(row.get("District Name")),
                    "state_id": None if not existing_location["state_id"] or not expected_state else existing_location["state_id"] == expected_state.id,
                    "district_id": None if not existing_location["district_id"] or not expected_district else existing_location["district_id"] == expected_district.id,
                    "block_id": None if not existing_location["block_id"] or not expected_blocks else existing_location["block_id"] == expected_blocks[0].id,
                }
                geo_differences = [field for field, matches in comparisons.items() if matches is False]
                reconciled.append({"organization_id": org.id, "organization_name": org.organization_name,
                                   "source_row": row["row_number"], "source_fpo_name": display(row.get("FPO Name")),
                                   "registration_number": display(row.get("fpo_reg_no")),
                                   "match_method": match_method,
                                   "existing_location": existing_location, "geography_comparison": comparisons,
                                   "geographic_difference_fields": geo_differences,
                                   "source_state": display(row.get("State Name")),
                                   "source_state_code": display(row.get("State Code")),
                                   "source_district": display(row.get("District Name")),
                                   "source_district_code": display(row.get("District code")),
                                   "source_block": display(row.get("Block Name")),
                                   "source_block_code": display(row.get("Block code"))})
            elif len(candidates) > 1:
                multiple.append({"organization_id": org.id, "organization_name": org.organization_name,
                                 "registration_number": org.registration_number,
                                 "source_rows": [row["row_number"] for row in candidates]})
            else:
                unmatched.append({"organization_id": org.id, "organization_name": org.organization_name,
                                  "registration_number": org.registration_number})

        duplicate_reg_values = {normalize(group["value"]): set(group["rows"])
                                for group in quality["duplicate_identifiers"]["fpo_reg_no"]}
        duplicate_login_rows = {row for group in quality["duplicate_identifiers"]["Fpo_login_id"]
                                for row in group["rows"]}
        organizations_by_reg = defaultdict(list)
        for org in organizations:
            organizations_by_reg[normalize(org.registration_number)].append(org)
        users_by_email = defaultdict(set)
        for user in users:
            if user.organization_id is not None and normalize(user.email):
                users_by_email[normalize(user.email)].add(user.organization_id)
        planned_block_keys = set(blocks_by_parent_code)
        planned_block_keys.update((item["district_id"], normalize(item["block_code"])) for item in block_inserts)
        planned_block_keys.update((item["district_id"], normalize(item["block_code"])) for item in block_updates)
        organization_inserts, organization_updates, organization_address_updates = [], [], []
        eligible_rows, excluded_rows = [], []
        field_discrepancies = []

        for row in rows:
            row_number = row["row_number"]
            reg = normalize(row.get("fpo_reg_no"))
            login = normalize(row.get("Fpo_login_id"))
            def exclude(reason):
                excluded_rows.append({"row_number": row_number,
                                      "registration_number": display(row.get("fpo_reg_no")),
                                      "fpo_name": display(row.get("FPO Name")), "reason": reason})

            if any(row_number in source_rows for source_rows in duplicate_reg_values.values()):
                exclude("Duplicate registration number within selected source scope")
                continue
            if row_number in duplicate_login_rows:
                exclude("Duplicate login ID within selected source scope")
                continue
            if not reg or not display(row.get("FPO Name")):
                exclude("Required Organization name or registration number is missing")
                continue
            too_long = [(column, limit) for column, limit in (
                ("FPO Name", 255), ("fpo_reg_no", 100), ("FPO_PAN_NO", 20), ("GSTIN", 20),
                ("FPO_Office_Address", 500),
            ) if display(row.get(column)) and len(display(row.get(column))) > limit]
            if too_long:
                exclude("Source value exceeds destination field length: " + ", ".join(f"{col}>{limit}" for col, limit in too_long))
                continue

            state_key = (normalize(row.get("State Code")), normalize(row.get("State Name")))
            district_key = (normalize(row.get("State Code")), normalize(row.get("District code")),
                            normalize_location_name(row.get("District Name")))
            state = states_resolved.get(state_key)
            district = districts_resolved.get(district_key)
            if state is None:
                exclude("State does not resolve unambiguously to a shared State master")
                continue
            if district is None:
                exclude("District unresolved under the source State; no matching Block/Organization created")
                continue
            block_code = normalize(row.get("Block code"))
            if not block_code:
                exclude("Block Code is missing")
                continue
            if (district.id, block_code) not in planned_block_keys:
                exclude("Block does not resolve or has an unsafe source/master conflict")
                continue

            reg_orgs = organizations_by_reg.get(reg, [])
            login_org_ids = users_by_email.get(login, set()) if login else set()
            if len(reg_orgs) > 1 or len(login_org_ids) > 1:
                exclude("Stable identifier maps to multiple existing Organizations")
                continue
            reg_org = reg_orgs[0] if reg_orgs else None
            login_org = next((org for org in organizations if org.id in login_org_ids), None)
            if reg_org and login_org and reg_org.id != login_org.id:
                exclude("Registration number and Organization-scoped login identify different Organizations")
                continue
            organization = reg_org or login_org
            if organization is None:
                organization_inserts.append({"row": row, "state_id": state.id, "district_id": district.id,
                                            "block_code": block_code, "state_name": state.state_name,
                                            "district_name": district.district_name})
                eligible_rows.append({"row_number": row_number, "registration_number": display(row.get("fpo_reg_no")),
                                      "match_method": "new_organization", "state_id": state.id,
                                      "district_id": district.id, "block_code": display(row.get("Block code"))})
                continue

            existing_geo = (getattr(organization, "state_id", None), getattr(organization, "district_id", None),
                            getattr(organization, "block_id", None))
            expected_geo = (state.id, district.id, None)
            expected_blocks = blocks_by_parent_code.get((district.id, block_code), [])
            if expected_blocks:
                expected_geo = (state.id, district.id, expected_blocks[0].id)
            geo_field_conflicts = [name for name, old, new in zip(("state_id", "district_id", "block_id"), existing_geo, expected_geo)
                                   if old is not None and new is not None and old != new]
            if geo_field_conflicts:
                exclude("Existing Organization has conflicting geographic links: " + ", ".join(geo_field_conflicts))
                field_discrepancies.append({"organization_id": organization.id, "source_row": row_number,
                                            "fields": geo_field_conflicts, "reason": "Existing links preserved"})
                continue
            updates = {}
            for field_name, source_value in (("pan_number", display(row.get("FPO_PAN_NO"))),
                                             ("gst_number", display(row.get("GSTIN")))):
                current = getattr(organization, field_name, None)
                if source_value and current is None:
                    updates[field_name] = source_value
                elif source_value and current and normalize(current) != normalize(source_value):
                    field_discrepancies.append({"organization_id": organization.id, "source_row": row_number,
                                                "field": field_name, "reason": "Existing manually maintained value preserved"})
            for field_name, source_value in (("state_id", state.id), ("district_id", district.id)):
                if getattr(organization, field_name, None) is None:
                    updates[field_name] = source_value
            if expected_blocks and getattr(organization, "block_id", None) is None:
                updates["block_id"] = expected_blocks[0].id
            for field_name, source_value in (("state", state.state_name), ("district", district.district_name)):
                if not getattr(organization, field_name, None):
                    updates[field_name] = source_value
            organization_updates.append({"organization_id": organization.id, "values": updates,
                                         "row": row, "block_code": display(row.get("Block code")),
                                         "state_id": state.id, "district_id": district.id})
            if display(row.get("FPO_Office_Address")):
                organization_address_updates.append({"organization_id": organization.id,
                                                     "address": display(row.get("FPO_Office_Address")),
                                                     "source_row": row_number})
            eligible_rows.append({"row_number": row_number, "registration_number": display(row.get("fpo_reg_no")),
                                  "organization_id": organization.id,
                                  "match_method": "registration_number" if reg_org else "login_id_to_user_email",
                                  "state_id": state.id, "district_id": district.id,
                                  "block_code": display(row.get("Block code"))})

        report = {
            "provenance": provenance,
            "quality": quality,
            "geography": {
                "state_updates": state_updates, "district_updates": district_updates,
                "block_inserts": block_inserts, "block_updates": block_updates,
                "district_alias_matches": district_alias_matches,
                "errors": errors, "conflicts": conflicts,
                "schema_ready": schema_ready,
                "summary": {"existing_states": len(states), "existing_districts": len(districts),
                            "existing_blocks": len(blocks), "state_codes_to_record": len(state_updates),
                            "district_codes_to_record": len(district_updates), "new_blocks": len(block_inserts),
                            "existing_blocks_to_enrich": len(block_updates), "errors": len(errors),
                            "conflicts": len(conflicts),
                            "apply_allowed": schema_ready and not conflicts and bool(eligible_rows)},
            },
            "fpo_reconciliation": {
                "existing_fpo_count": len(organizations), "matched_by_registration_number": reconciled,
                "geographic_discrepancies": [item for item in reconciled if item["geographic_difference_fields"]],
                "unmatched_existing_fpos": unmatched, "multiple_possible_matches": multiple,
                "duplicate_registration_numbers": duplicate_registrations,
                "name_match_used": False,
                "login_match_used": any(item["match_method"] == "login_id_to_user_email" for item in reconciled),
                "note": "Registration number is matched first. Login ID is matched only to an existing user email within that Organization; no FPO name-only matches are used.",
            },
            "organization_import": {
                "new_organizations_planned": len(organization_inserts),
                "existing_organizations_planned_for_update": len(organization_updates),
                "eligible_rows": eligible_rows, "excluded_rows": excluded_rows,
                "field_discrepancies": field_discrepancies,
                "unsupported_fields": ["IA Name", "Date Of Incorporation", "Primary_crop", "Secondary_crop",
                                       "Cbbo Name", "CBBO Unique ID", "CBBO Contact Person", "CBBO Contact Email", "CBBO Contact No"],
                "address_mapping": "FPO_Office_Address maps to OrganizationSettings.address; existing non-empty values are preserved.",
                "login_policy": "Fpo_login_id matches only an existing Organization-scoped User.email; no user accounts or passwords are created.",
            },
        }
        return MinistryImportPlan(report, state_updates, district_updates, block_inserts, block_updates,
                                  organization_inserts, organization_updates, organization_address_updates,
                                  eligible_rows, excluded_rows)

    @staticmethod
    def apply_geography(db: Session, plan: MinistryImportPlan):
        if not plan.can_apply:
            raise ValueError("Geographic import contains unresolved source, mapping, or conflict issues")
        for item in plan.state_updates:
            db.query(MasterState).filter(MasterState.id == item["state_id"]).with_for_update().one().ministry_state_code = item["ministry_state_code"]
        for item in plan.district_updates:
            db.query(MasterDistrict).filter(MasterDistrict.id == item["district_id"]).with_for_update().one().ministry_district_code = item["ministry_district_code"]
        for item in plan.block_updates:
            block = db.query(MasterBlock).filter(MasterBlock.id == item["block_id"]).with_for_update().one()
            block.lgd_block_code = item["block_code"]
            block.source_archive = item["file_name"]
            block.source_file = item["worksheet"]
            block.source_sha256 = item["sha256"]
        for item in plan.block_inserts:
            db.add(MasterBlock(block_name=item["block_name"], district_id=item["district_id"],
                               lgd_block_code=item["block_code"], source_archive=item["file_name"],
                               source_file=item["worksheet"], source_sha256=item["sha256"]))
        db.flush()
        return {"state_codes_recorded": len(plan.state_updates), "district_codes_recorded": len(plan.district_updates),
                "blocks_inserted": len(plan.block_inserts), "blocks_enriched": len(plan.block_updates)}

    @classmethod
    def apply_import(cls, db: Session, plan: MinistryImportPlan):
        """Apply safe geography and FPO Organization changes in caller transaction."""
        if not plan.can_apply:
            raise ValueError("Import plan is not safe to apply")
        geography = cls.apply_geography(db, plan)
        db.flush()

        def resolve_block(district_id, block_code):
            return (db.query(MasterBlock).filter(
                MasterBlock.district_id == district_id,
                MasterBlock.lgd_block_code == block_code,
            ).with_for_update().one())

        created = updated = address_created = address_filled = 0
        organization_by_id = {}
        for item in plan.organization_updates:
            organization = (db.query(Organization).filter(Organization.id == item["organization_id"])
                            .with_for_update().one())
            changed = False
            for field_name, value in item["values"].items():
                if getattr(organization, field_name, None) is None:
                    setattr(organization, field_name, value)
                    changed = True
            block = resolve_block(item["district_id"], item["block_code"])
            for field_name, value in (("state_id", item["state_id"]),
                                      ("district_id", item["district_id"]), ("block_id", block.id)):
                if getattr(organization, field_name, None) is None:
                    setattr(organization, field_name, value)
                    changed = True
            if not organization.state:
                organization.state = item["values"].get("state")
                changed = changed or bool(organization.state)
            if not organization.district:
                organization.district = item["values"].get("district")
                changed = changed or bool(organization.district)
            organization_by_id[organization.id] = organization
            updated += int(changed)

        for item in plan.organization_inserts:
            row = item["row"]
            block = resolve_block(item["district_id"], display(row.get("Block code")))
            organization = Organization(
                organization_name=display(row.get("FPO Name")),
                registration_number=display(row.get("fpo_reg_no")),
                pan_number=display(row.get("FPO_PAN_NO")),
                gst_number=display(row.get("GSTIN")),
                state=item["state_name"], district=item["district_name"],
                state_id=item["state_id"], district_id=item["district_id"], block_id=block.id,
            )
            db.add(organization)
            db.flush()
            address = display(row.get("FPO_Office_Address"))
            if address:
                db.add(OrganizationSettings(organization_id=organization.id, address=address))
                address_created += 1
            organization_by_id[organization.id] = organization
            created += 1

        for item in plan.organization_address_updates:
            organization = (db.query(Organization).filter(Organization.id == item["organization_id"])
                            .with_for_update().one())
            settings = (db.query(OrganizationSettings)
                        .filter(OrganizationSettings.organization_id == organization.id)
                        .with_for_update().one_or_none())
            if settings is None:
                db.add(OrganizationSettings(organization_id=organization.id, address=item["address"]))
                address_created += 1
            elif not settings.address:
                settings.address = item["address"]
                address_filled += 1

        db.flush()
        linked = sum(1 for item in plan.eligible_rows if item.get("organization_id") or item.get("match_method") == "new_organization")
        return {
            "geography": geography,
            "organizations_created": created,
            "organizations_updated": updated,
            "organizations_matched": len([item for item in plan.eligible_rows if item.get("organization_id")]),
            "organization_geography_links": linked,
            "organization_settings_address_created": address_created,
            "organization_settings_address_filled": address_filled,
            "rows_excluded": len(plan.excluded_rows),
        }
