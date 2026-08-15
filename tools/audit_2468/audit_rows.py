from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from audit_models import AuditResult, RecordFinding, RecordStatus


def aggregate(result: AuditResult) -> dict[str, Any]:
    statuses = Counter(record.status for record in result.records)
    division_shapes = Counter(record.division_shape for record in result.records)
    office_names = Counter(
        record.office_name for record in result.records if record.office_name
    )
    configured = [
        record
        for record in result.records
        if record.status in {RecordStatus.CLEAN, RecordStatus.LOSSY}
    ]
    resolved_parts = sum(len(record.resolved_roles) for record in configured)
    unresolved_parts = sum(len(record.unresolved_parts) for record in configured)
    passthrough_parts = sum(
        len(record.parts)
        for record in result.records
        if record.status == RecordStatus.PASSTHROUGH_NO_ALIAS_MAP
    )
    denominator = resolved_parts + unresolved_parts
    return {
        "generated_at": result.generated_at,
        "commit": result.commit,
        "expected_commit": result.expected_commit,
        "taxonomy_source": "public_git_fallback_config",
        "files_scanned": len(result.files),
        "records_scanned": len(result.records),
        "distinct_office_names": len(office_names),
        "clean_records": statuses[RecordStatus.CLEAN],
        "lossy_records": statuses[RecordStatus.LOSSY],
        "passthrough_records_no_alias_map": statuses[
            RecordStatus.PASSTHROUGH_NO_ALIAS_MAP
        ],
        "unknown_office_records": statuses[RecordStatus.UNKNOWN_OFFICE],
        "missing_office_records": statuses[RecordStatus.MISSING_OFFICE],
        "resolved_parts": resolved_parts,
        "unresolved_parts": unresolved_parts,
        "passthrough_parts_no_alias_map": passthrough_parts,
        "drop_rate_percent": round(unresolved_parts * 100 / denominator, 4)
        if denominator
        else 0.0,
        "division_shape_counts": dict(sorted(division_shapes.items())),
        "source_parse_errors": len(result.parse_errors),
        "config_parse_errors": len(result.config_errors),
        "production_db_inventory": "NOT_RUN",
    }


def office_name_rows(records: list[RecordFinding]) -> list[dict[str, Any]]:
    counts: dict[str, Counter[RecordStatus]] = defaultdict(Counter)
    for record in records:
        if record.office_name:
            counts[record.office_name][record.status] += 1
    return [
        {
            "office_name": name,
            "count": sum(statuses.values()),
            "clean": statuses[RecordStatus.CLEAN],
            "lossy": statuses[RecordStatus.LOSSY],
            "passthrough_no_alias_map": statuses[
                RecordStatus.PASSTHROUGH_NO_ALIAS_MAP
            ],
            "unknown": statuses[RecordStatus.UNKNOWN_OFFICE],
        }
        for name, statuses in sorted(
            counts.items(), key=lambda item: (-sum(item[1].values()), item[0].lower())
        )
    ]


def office_name_state_rows(records: list[RecordFinding]) -> list[dict[str, Any]]:
    counts = Counter(
        (record.state, record.office_name)
        for record in records
        if record.office_name
    )
    return [
        {"state": state, "office_name": name, "count": count}
        for (state, name), count in sorted(
            counts.items(), key=lambda item: (item[0][0], -item[1], item[0][1].lower())
        )
    ]


def unresolved_rows(records: list[RecordFinding]) -> list[dict[str, Any]]:
    details: dict[str, dict[str, Any]] = {}
    for record in records:
        for part in record.unresolved_parts:
            key = part.lower()
            row = details.setdefault(
                key,
                {
                    "part": part,
                    "count": 0,
                    "records": set(),
                    "files": set(),
                    "states": set(),
                },
            )
            row["count"] += 1
            row["records"].add((record.path, record.record_index))
            row["files"].add(record.path)
            row["states"].add(record.state)
    return [
        {
            "part": row["part"],
            "count": row["count"],
            "record_count": len(row["records"]),
            "file_count": len(row["files"]),
            "states": " | ".join(sorted(row["states"])),
        }
        for row in sorted(
            details.values(), key=lambda item: (-item["count"], item["part"].lower())
        )
    ]


def casing_rows(records: list[RecordFinding]) -> list[dict[str, Any]]:
    counts: dict[tuple[str, str], Counter[str]] = defaultdict(Counter)
    for record in records:
        for observed, canonical in record.casing_candidates:
            counts[(observed, canonical)][record.state] += 1
    return [
        {
            "observed_part": observed,
            "canonical_role": canonical,
            "count": sum(states.values()),
            "states": " | ".join(sorted(states)),
        }
        for (observed, canonical), states in sorted(
            counts.items(), key=lambda item: (-sum(item[1].values()), item[0][0].lower())
        )
    ]


def state_rows(result: AuditResult) -> list[dict[str, Any]]:
    files = Counter(item.state for item in result.files)
    records: dict[str, Counter[RecordStatus]] = defaultdict(Counter)
    for record in result.records:
        records[record.state][record.status] += 1
    return [
        {
            "state": state,
            "file_count": files[state],
            "record_count": sum(records[state].values()),
            "clean": records[state][RecordStatus.CLEAN],
            "lossy": records[state][RecordStatus.LOSSY],
            "passthrough_no_alias_map": records[state][
                RecordStatus.PASSTHROUGH_NO_ALIAS_MAP
            ],
            "unknown": records[state][RecordStatus.UNKNOWN_OFFICE],
            "missing": records[state][RecordStatus.MISSING_OFFICE],
        }
        for state in sorted(set(files) | set(records))
    ]


def record_rows(records: list[RecordFinding]) -> list[dict[str, Any]]:
    return [
        {
            "path": record.path,
            "state": record.state,
            "record_index": record.record_index,
            "person_id": record.person_id,
            "person_name": record.person_name,
            "office_name": record.office_name,
            "status": record.status,
            "parts": " | ".join(record.parts),
            "resolved_roles": " | ".join(record.resolved_roles),
            "unresolved_parts": " | ".join(record.unresolved_parts),
            "division_shape": record.division_shape,
            "division_tail": record.division_tail,
            "config_paths": " | ".join(record.config_paths),
        }
        for record in records
    ]
