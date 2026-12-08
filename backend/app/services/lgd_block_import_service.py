"""Read and reconcile LGD Block spreadsheets without modifying source files."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass, field
import re
import unicodedata
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.master_block import MasterBlock
from app.models.master_district import MasterDistrict
from app.models.master_state import MasterState


ARCHIVE_STATE_NAMES = {
    "ARUNACHAL": "Arunachal Pradesh", "ASSAM": "Assam", "BIHAR": "Bihar",
    "CHHATISGARH": "Chhattisgarh", "JHARKHAND": "Jharkhand", "JK": "Jammu and Kashmir",
    "KARNATAK": "Karnataka", "MAHARASHTRA": "Maharashtra", "MP": "Madhya Pradesh",
    "ODISHA": "Odisha", "RAJASTHAN": "Rajasthan", "TELANGANA": "Telangana",
    "UK": "Uttarakhand", "UP": "Uttar Pradesh", "WB": "West Bengal",
}
SS_NS = "urn:schemas-microsoft-com:office:spreadsheet"


def normalize_name(value: str | None) -> str:
    return " ".join(unicodedata.normalize("NFKC", value or "").split()).casefold()


@dataclass(frozen=True)
class BlockSourceRow:
    archive: str
    source_file: str
    row_number: int
    state_name: str | None
    lgd_state_code: str | None
    district_code: str | None
    district_name: str
    block_code: str | None
    block_version: str | None
    block_name: str
    block_name_local: str | None


@dataclass
class BlockImportPlan:
    summary: dict = field(default_factory=dict)
    inserts: list[dict] = field(default_factory=list)
    enrichments: list[dict] = field(default_factory=list)
    unchanged: list[dict] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)
    conflicts: list[dict] = field(default_factory=list)
    duplicate_rows: list[dict] = field(default_factory=list)
    warnings: list[dict] = field(default_factory=list)

    @property
    def can_apply(self) -> bool:
        return not self.errors and not self.conflicts

    def as_dict(self):
        return asdict(self) | {"can_apply": self.can_apply}


class LgdBlockImportService:
    def __init__(self, db: Session | None = None):
        self.db = db

    @staticmethod
    def _row_cells(row: ET.Element) -> dict[int, str]:
        values = {}
        next_index = 1
        for cell in row.findall(f"{{{SS_NS}}}Cell"):
            index_value = cell.get(f"{{{SS_NS}}}Index")
            if index_value:
                next_index = int(index_value)
            data = cell.find(f"{{{SS_NS}}}Data")
            values[next_index] = "" if data is None or data.text is None else data.text.strip()
            next_index += 1
        return values

    @staticmethod
    def _physical_row(row: ET.Element, fallback: int) -> int:
        value = row.get(f"{{{SS_NS}}}Index")
        return int(value) if value else fallback

    @classmethod
    def parse_workbook(cls, content: bytes, archive: str, source_file: str) -> tuple[list[BlockSourceRow], list[dict]]:
        errors: list[dict] = []
        try:
            root = ET.fromstring(content)
        except ET.ParseError as exc:
            return [], [{"archive": archive, "source_file": source_file, "row_number": None,
                         "reason": f"Invalid Excel 2003 XML: {exc}"}]

        rows = root.findall(f".//{{{SS_NS}}}Row")
        parsed = [(cls._physical_row(row, i + 1), cls._row_cells(row)) for i, row in enumerate(rows)]

        header_index = None
        header = None
        for i, (_, values) in enumerate(parsed):
            normalized = {column: normalize_name(value) for column, value in values.items()}
            if any(value == "district code" for value in normalized.values()) and any(
                value == "block code" for value in normalized.values()
            ):
                header_index, header = i, normalized
                break
        if header is None:
            return [], [{"archive": archive, "source_file": source_file, "row_number": None,
                         "reason": "Required District Code / Block Code headers were not found"}]

        def find_column(label):
            return next((idx for idx, name in header.items() if name == label), None)

        district_code_col = find_column("district code")
        district_name_col = find_column("district name")
        block_code_col = find_column("block code")
        version_col = find_column("block version")
        name_columns = [idx for idx, name in header.items() if name == "block name"]
        english_col, local_col = (name_columns + [None, None])[:2]
        if header_index + 1 < len(parsed):
            subheader = parsed[header_index + 1][1]
            for col in name_columns:
                label = normalize_name(subheader.get(col, ""))
                if "local" in label:
                    local_col = col
                elif "english" in label:
                    english_col = col
        if any(col is None for col in (district_code_col, district_name_col, block_code_col, english_col)):
            return [], [{"archive": archive, "source_file": source_file, "row_number": parsed[header_index][0],
                         "reason": "District Code, District Name, Block Code, or English Block Name column is missing"}]

        output = []
        first_data_index = header_index + 1
        if first_data_index < len(parsed):
            sub = parsed[first_data_index][1]
            if any("english" in normalize_name(sub.get(col, "")) or "local" in normalize_name(sub.get(col, ""))
                   for col in name_columns):
                first_data_index += 1

        archive_state_name = ARCHIVE_STATE_NAMES.get(Path(archive).stem.upper())
        title = None
        title_pattern = re.compile(r"All Blocks of\s+(.+?)\s*\(State Code:\s*([^\)]+)\)", re.IGNORECASE)
        for data in root.findall(f".//{{{SS_NS}}}Data"):
            match = title_pattern.search(data.text or "")
            if match:
                title = (match.group(1).strip(), match.group(2).strip())
                break
        state_name, lgd_state_code = title if title else (None, None)
        if not title:
            errors.append({"archive": archive, "source_file": source_file, "row_number": None,
                           "reason": "Workbook title did not contain an LGD State Name and State Code"})
        elif archive_state_name and normalize_name(archive_state_name) != normalize_name(state_name):
            errors.append({"archive": archive, "source_file": source_file, "row_number": None,
                           "reason": f"Archive name indicates {archive_state_name}, but workbook title identifies {state_name} (LGD State Code {lgd_state_code})"})
        for row_number, values in parsed[first_data_index:]:
            nonempty = [(column, value.strip()) for column, value in values.items() if value.strip()]
            if not nonempty:
                continue  # Spreadsheet spacer row, not a source record.
            if (len(nonempty) == 1 and re.fullmatch(
                r"[A-Z][a-z]{2}\s+\d{1,2},\s+\d{4},\s+\d{1,2}:\d{2}\s+(?:AM|PM)", nonempty[0][1]
            )):
                errors.append({"severity": "warning", "archive": archive, "source_file": source_file,
                               "row_number": row_number, "reason": "Recognized export timestamp footer; excluded from Block rows"})
                continue
            district_code = values.get(district_code_col, "").strip() or None
            district_name = values.get(district_name_col, "").strip()
            block_code = values.get(block_code_col, "").strip() or None
            block_name = values.get(english_col, "").strip()
            block_local = values.get(local_col, "").strip() or None if local_col is not None else None
            version = values.get(version_col, "").strip() or None if version_col is not None else None
            row = BlockSourceRow(
                archive=archive, source_file=source_file, row_number=row_number,
                state_name=state_name, lgd_state_code=lgd_state_code, district_code=district_code,
                district_name=district_name, block_code=block_code,
                block_version=version, block_name=block_name, block_name_local=block_local,
            )
            if not block_code:
                errors.append({**asdict(row), "reason": "Block Code is missing"})
            if not district_name:
                errors.append({**asdict(row), "reason": "District Name is missing"})
            if not block_name:
                errors.append({**asdict(row), "reason": "English Block Name is missing"})
            output.append(row)
        return output, errors

    @classmethod
    def read_archives(cls, source_dir: str | Path):
        directory = Path(source_dir)
        archives = sorted(directory.glob("*.zip"), key=lambda path: path.name.casefold())
        rows: list[BlockSourceRow] = []
        errors: list[dict] = []
        archive_reports = []
        archive_states = defaultdict(list)
        if not directory.is_dir():
            return rows, [{"archive": str(directory), "source_file": None, "row_number": None,
                           "reason": "Source directory does not exist"}], archive_reports
        if len(archives) != 15:
            errors.append({"archive": None, "source_file": None, "row_number": None,
                           "reason": f"Expected 15 state ZIP archives; found {len(archives)}"})

        for archive_path in archives:
            if archive_path.stem.upper() not in ARCHIVE_STATE_NAMES:
                errors.append({"archive": archive_path.name, "source_file": None, "row_number": None,
                               "reason": "Archive name is not in the verified 15-state source manifest"})
            try:
                with zipfile.ZipFile(archive_path) as archive:
                    members = [name for name in archive.namelist()
                               if re.search(r"(?i)(?:^|/)blockof.*\.xls$", name)]
                    archive_reports.append({"archive": archive_path.name, "block_files": members})
                    if len(members) != 1:
                        errors.append({"archive": archive_path.name, "source_file": None, "row_number": None,
                                       "reason": f"Expected exactly one Block spreadsheet; found {len(members)}"})
                        continue
                    member = members[0]
                    content = archive.read(member)
                    parsed, row_errors = cls.parse_workbook(content, archive_path.name, member)
                    rows.extend(parsed)
                    errors.extend(row_errors)
                    workbook_states = {row.state_name for row in parsed if row.state_name}
                    for state_name in workbook_states:
                        archive_states[normalize_name(state_name)].append((archive_path.name, state_name))
            except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
                errors.append({"archive": archive_path.name, "source_file": None, "row_number": None,
                               "reason": f"Could not read archive: {exc}"})
        for entries in archive_states.values():
            archive_names = sorted({archive_name for archive_name, _ in entries})
            if len(archive_names) > 1:
                errors.append({"archive": ", ".join(archive_names), "source_file": None, "row_number": None,
                               "reason": f"Multiple ZIP archives contain the same workbook State: {entries[0][1]}"})
        return rows, errors, archive_reports

    @staticmethod
    def build_plan(rows, parse_errors, states, districts, existing_blocks, archive_reports=None):
        plan = BlockImportPlan(
            errors=[issue for issue in parse_errors if issue.get("severity") != "warning"],
            warnings=[issue for issue in parse_errors if issue.get("severity") == "warning"],
        )
        plan.warnings.extend(
            {**asdict(row), "reason": "Source District Code is blank; used exact District name and archive State for matching"}
            for row in rows if not row.district_code
        )
        states_by_name = defaultdict(list)
        for state in states:
            states_by_name[normalize_name(state.state_name)].append(state)
        districts_by_state_name = defaultdict(list)
        for district in districts:
            districts_by_state_name[(district.state_id, normalize_name(district.district_name))].append(district)
        # Block codes can be reused in another District. Resolve the code only
        # after the source District is mapped and keep uniqueness parent-scoped.
        blocks_by_code = {
            (block.district_id, block.lgd_block_code): block
            for block in existing_blocks if block.lgd_block_code
        }
        blocks_by_district_name = defaultdict(list)
        for block in existing_blocks:
            blocks_by_district_name[(block.district_id, normalize_name(block.block_name))].append(block)

        source_by_code = defaultdict(list)
        for row in rows:
            if row.block_code:
                source_by_code[(normalize_name(row.state_name), normalize_name(row.district_name),
                                row.district_code, row.block_code)].append(row)
        canonical_rows = []
        for source_key, group in source_by_code.items():
            code = source_key[-1]
            signatures = {
                (normalize_name(row.state_name), row.lgd_state_code, row.district_code, normalize_name(row.district_name),
                 row.block_version, normalize_name(row.block_name), normalize_name(row.block_name_local))
                for row in group
            }
            if len(signatures) > 1:
                plan.conflicts.append({"block_code": code, "reason": "Duplicate Block Code has conflicting source values",
                                       "rows": [asdict(row) for row in group]})
            else:
                canonical_rows.append(group[0])
                if len(group) > 1:
                    plan.duplicate_rows.append({"block_code": code, "duplicate_count": len(group) - 1,
                                                "rows": [asdict(row) for row in group]})

        by_state_district_name = defaultdict(list)
        for row in canonical_rows:
            by_state_district_name[(normalize_name(row.state_name), normalize_name(row.district_name),
                                    normalize_name(row.block_name))].append(row)
        for (_, district_name, block_name), group in by_state_district_name.items():
            codes = {row.block_code for row in group}
            if len(codes) > 1:
                plan.conflicts.append({"block_codes": sorted(codes), "district_name": district_name,
                                       "block_name": block_name,
                                       "reason": "Same normalized Block name appears with different Block Codes",
                                       "rows": [asdict(row) for row in group]})

        for row in canonical_rows:
            if not row.block_code or not row.district_name or not row.block_name:
                continue
            state_matches = states_by_name[normalize_name(row.state_name)]
            if len(state_matches) != 1:
                plan.errors.append({**asdict(row), "reason": "Workbook State name has no unique match to an existing State"})
                continue
            state = state_matches[0]
            matches = districts_by_state_name[(state.id, normalize_name(row.district_name))]
            if len(matches) != 1:
                plan.errors.append({**asdict(row), "reason": "District name has no unique match within the archive State",
                                    "candidate_district_ids": [candidate.id for candidate in matches]})
                continue
            district = matches[0]
            row_action = {
                "archive": row.archive, "source_file": row.source_file, "row_number": row.row_number,
                "district_id": district.id, "district_name": district.district_name,
                "district_code": row.district_code, "block_code": row.block_code,
                "block_version": row.block_version, "block_name": row.block_name,
                "block_name_local": row.block_name_local,
            }
            current = blocks_by_code.get((district.id, row.block_code))
            if current:
                if (current.district_id != district.id or normalize_name(current.block_name) != normalize_name(row.block_name)
                        or (current.lgd_district_code and row.district_code and current.lgd_district_code != row.district_code)
                        or (current.lgd_block_version and row.block_version and current.lgd_block_version != row.block_version)
                        or (current.block_name_local and row.block_name_local
                            and normalize_name(current.block_name_local) != normalize_name(row.block_name_local))):
                    plan.conflicts.append({**row_action, "existing_block_id": current.id,
                                           "reason": "Existing LGD Block Code is associated with conflicting master values"})
                elif ((row.district_code and not current.lgd_district_code)
                      or (row.block_version and not current.lgd_block_version)
                      or (row.block_name_local and not current.block_name_local)
                      or not current.source_archive or not current.source_file):
                    plan.enrichments.append({**row_action, "existing_block_id": current.id, "already_has_lgd_code": True})
                else:
                    plan.unchanged.append({**row_action, "existing_block_id": current.id})
                continue
            legacy = blocks_by_district_name[(district.id, normalize_name(row.block_name))]
            if len(legacy) > 1:
                plan.conflicts.append({**row_action, "existing_block_ids": [item.id for item in legacy],
                                       "reason": "Multiple legacy Blocks match this normalized name and District"})
            elif len(legacy) == 1:
                old = legacy[0]
                plan.enrichments.append({**row_action, "existing_block_id": old.id})
            else:
                plan.inserts.append(row_action)

        plan.summary = {
            "archives": len(archive_reports or []),
            "unique_workbook_states": len({normalize_name(row.state_name) for row in rows if row.state_name}),
            "block_files": sum(len(item.get("block_files", [])) for item in (archive_reports or [])),
            "rows_parsed": len(rows),
            "recognized_footer_rows": sum("timestamp footer" in item.get("reason", "") for item in plan.warnings),
            "distinct_block_codes": len(source_by_code),
            "identical_duplicate_codes": len(plan.duplicate_rows),
            "duplicate_block_rows": sum(item["duplicate_count"] for item in plan.duplicate_rows),
            "missing_source_district_codes": sum(not row.district_code for row in rows),
            "validation_error_count": len(plan.errors),
            "invalid_source_rows": len({(issue.get("archive"), issue.get("source_file"), issue.get("row_number"))
                                         for issue in plan.errors if issue.get("row_number") is not None}),
            "archive_level_errors": sum(issue.get("row_number") is None for issue in plan.errors),
            "missing_source_block_codes": sum(issue.get("reason") == "Block Code is missing" for issue in plan.errors),
            "missing_source_district_names": sum(issue.get("reason") == "District Name is missing" for issue in plan.errors),
            "missing_source_block_names": sum(issue.get("reason") == "English Block Name is missing" for issue in plan.errors),
            "unresolved_district_rows": len({(issue.get("archive"), issue.get("source_file"), issue.get("row_number"))
                                              for issue in plan.errors if "no unique match" in issue.get("reason", "")}),
            "matched_district_rows": len(plan.inserts) + len(plan.enrichments) + len(plan.unchanged),
            "new_blocks": len(plan.inserts),
            "legacy_blocks_to_enrich": len(plan.enrichments),
            "already_imported_blocks": len(plan.unchanged),
            "conflicts": len(plan.conflicts),
            "duplicate_block_code_groups": len(plan.duplicate_rows) + sum(
                issue.get("reason") == "Duplicate Block Code has conflicting source values" for issue in plan.conflicts
            ),
            "duplicate_block_name_conflicts": sum(
                issue.get("reason") == "Same normalized Block name appears with different Block Codes"
                for issue in plan.conflicts
            ),
            "apply_allowed": plan.can_apply,
        }
        return plan

    @classmethod
    def plan_from_directory(cls, source_dir, states, districts, existing_blocks):
        rows, errors, archive_reports = cls.read_archives(source_dir)
        return cls.build_plan(rows, errors, states, districts, existing_blocks, archive_reports)

    @staticmethod
    def apply_plan(db: Session, plan: BlockImportPlan):
        if not plan.can_apply:
            raise HTTPException(status_code=409, detail="LGD Block import contains validation errors or conflicts; no rows were applied")
        to_insert = []
        to_update = []
        for record in plan.inserts:
            to_insert.append(MasterBlock(
                block_name=record["block_name"], block_name_local=record["block_name_local"],
                district_id=record["district_id"], lgd_district_code=record["district_code"],
                lgd_block_code=record["block_code"], lgd_block_version=record["block_version"],
                source_archive=record["archive"], source_file=record["source_file"],
            ))
        for record in plan.enrichments:
            block = db.query(MasterBlock).filter(MasterBlock.id == record["existing_block_id"]).with_for_update().one()
            block.lgd_district_code = block.lgd_district_code or record["district_code"]
            block.lgd_block_code = block.lgd_block_code or record["block_code"]
            block.lgd_block_version = block.lgd_block_version or record["block_version"]
            block.block_name_local = block.block_name_local or record["block_name_local"]
            block.source_archive = record["archive"]
            block.source_file = record["source_file"]
            to_update.append(block)
        db.add_all(to_insert)
        db.flush()
        return {"inserted": len(to_insert), "enriched": len(to_update), "unchanged": len(plan.unchanged)}
