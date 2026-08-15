from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from audit_models import AuditResult, RecordFinding
from audit_rows import (
    aggregate,
    casing_rows,
    office_name_rows,
    office_name_state_rows,
    record_rows,
    state_rows,
    unresolved_rows,
)


def write_csv(
    path: Path, fieldnames: Sequence[str], rows: Iterable[Mapping[str, Any]]
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as destination:
        writer = csv.DictWriter(destination, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def markdown_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    if not rows:
        return "_None._"
    header = "| " + " | ".join(headers) + " |"
    divider = "| " + " | ".join("---" for _ in headers) + " |"
    body = ["| " + " | ".join(str(value) for value in row) + " |" for row in rows]
    return "\n".join([header, divider, *body])


def classification_table(summary: Mapping[str, Any]) -> str:
    return markdown_table(
        ["Status", "Records"],
        [
            ["CLEAN", summary["clean_records"]],
            ["LOSSY", summary["lossy_records"]],
            ["PASSTHROUGH_NO_ALIAS_MAP", summary["passthrough_records_no_alias_map"]],
            ["UNKNOWN_OFFICE", summary["unknown_office_records"]],
            ["MISSING_OFFICE", summary["missing_office_records"]],
        ],
    )


def unresolved_table(rows: list[dict[str, Any]], top_n: int) -> str:
    return markdown_table(
        ["Part", "Occurrences", "Records", "Files", "States"],
        [
            [
                row["part"],
                row["count"],
                row["record_count"],
                row["file_count"],
                row["states"],
            ]
            for row in rows[:top_n]
        ],
    )


def office_table(rows: list[dict[str, Any]], top_n: int) -> str:
    return markdown_table(
        ["Office name", "Count", "Clean", "Lossy", "Passthrough"],
        [
            [
                row["office_name"],
                row["count"],
                row["clean"],
                row["lossy"],
                row["passthrough_no_alias_map"],
            ]
            for row in rows[:top_n]
        ],
    )


def casing_table(rows: list[dict[str, Any]], top_n: int) -> str:
    return markdown_table(
        ["Observed", "Canonical", "Count", "States"],
        [
            [
                row["observed_part"],
                row["canonical_role"],
                row["count"],
                row["states"],
            ]
            for row in rows[:top_n]
        ],
    )


def bottom_line_sections(summary: Mapping[str, Any]) -> list[str]:
    configured_parts = summary["resolved_parts"] + summary["unresolved_parts"]
    return [
        "## Bottom line",
        "",
        f"- Pinned open-data commit: `{summary['commit']}`",
        (
            "- Files / records scanned: "
            f"**{summary['files_scanned']} / {summary['records_scanned']}**"
        ),
        f"- Configured role parts: **{configured_parts}**",
        (
            "- Parts the current configured parser would discard: "
            f"**{summary['unresolved_parts']}**"
        ),
        f"- Configured-part drop rate: **{summary['drop_rate_percent']}%**",
        (
            "- Records using the empty-map passthrough branch: "
            f"**{summary['passthrough_records_no_alias_map']}**"
        ),
        f"- `Unknown Office` records: **{summary['unknown_office_records']}**",
        "",
        (
            "> This run reproduces the public Git fallback taxonomy. It does not claim "
            "the production DB drop rate. The `role_terms` / `role_aliases` inventory "
            "remains a separate read-only gate."
        ),
    ]


def report_sections(
    summary: Mapping[str, Any],
    unresolved: list[dict[str, Any]],
    office_names: list[dict[str, Any]],
    casing: list[dict[str, Any]],
    top_n: int,
) -> list[str]:
    return [
        "# CivicPatch issue #2468 — public-data audit",
        "",
        *bottom_line_sections(summary),
        "",
        "## Record classifications",
        "",
        classification_table(summary),
        "",
        "## Top unresolved role parts",
        "",
        unresolved_table(unresolved, top_n),
        "",
        "## Most common office names",
        "",
        office_table(office_names, top_n),
        "",
        "## Casing candidates",
        "",
        casing_table(casing, top_n),
        "",
        "## Integrity",
        "",
        f"- Source parse errors: **{summary['source_parse_errors']}**",
        f"- Config parse errors: **{summary['config_parse_errors']}**",
        f"- Production DB inventory: **{summary['production_db_inventory']}**",
        "",
    ]


def write_report(
    path: Path,
    summary: Mapping[str, Any],
    unresolved: list[dict[str, Any]],
    office_names: list[dict[str, Any]],
    casing: list[dict[str, Any]],
    top_n: int,
) -> None:
    sections = report_sections(summary, unresolved, office_names, casing, top_n)
    path.write_text("\n".join(sections), encoding="utf-8")


def write_role_csvs(
    output_dir: Path,
    records: list[RecordFinding],
    office_names: list[dict[str, Any]],
    unresolved: list[dict[str, Any]],
    casing: list[dict[str, Any]],
) -> None:
    write_csv(
        output_dir / "office_name_counts.csv",
        [
            "office_name",
            "count",
            "clean",
            "lossy",
            "passthrough_no_alias_map",
            "unknown",
        ],
        office_names,
    )
    write_csv(
        output_dir / "office_name_counts_by_state.csv",
        ["state", "office_name", "count"],
        office_name_state_rows(records),
    )
    write_csv(
        output_dir / "unresolved_parts.csv",
        ["part", "count", "record_count", "file_count", "states"],
        unresolved,
    )
    write_csv(
        output_dir / "casing_candidates.csv",
        ["observed_part", "canonical_role", "count", "states"],
        casing,
    )


def write_summary_csvs(
    output_dir: Path, result: AuditResult, summary: Mapping[str, Any]
) -> None:
    write_csv(
        output_dir / "state_summary.csv",
        [
            "state",
            "file_count",
            "record_count",
            "clean",
            "lossy",
            "passthrough_no_alias_map",
            "unknown",
            "missing",
        ],
        state_rows(result),
    )
    write_csv(
        output_dir / "division_shape_counts.csv",
        ["division_shape", "count"],
        [
            {"division_shape": shape, "count": count}
            for shape, count in summary["division_shape_counts"].items()
        ],
    )
    write_csv(
        output_dir / "record_findings.csv",
        [
            "path",
            "state",
            "record_index",
            "person_id",
            "person_name",
            "office_name",
            "status",
            "parts",
            "resolved_roles",
            "unresolved_parts",
            "division_shape",
            "division_tail",
            "config_paths",
        ],
        record_rows(result.records),
    )


def write_inventory_csvs(output_dir: Path, result: AuditResult) -> None:
    write_csv(
        output_dir / "input_manifest.csv",
        ["path", "state", "record_count", "config_paths", "sha256"],
        [
            {
                **item.model_dump(mode="json"),
                "config_paths": " | ".join(item.config_paths),
            }
            for item in result.files
        ],
    )
    write_csv(
        output_dir / "config_inventory.csv",
        [
            "path",
            "scope",
            "role_count",
            "alias_count",
            "canonical_count",
            "exclusion_count",
            "sha256",
        ],
        [
            item.model_dump(mode="json")
            for item in sorted(result.configs.values(), key=lambda value: value.path)
        ],
    )
    error_rows = [
        {"kind": "source", **error.model_dump(mode="json")}
        for error in result.parse_errors
    ] + [
        {"kind": "config", **error.model_dump(mode="json")}
        for error in result.config_errors
    ]
    write_csv(output_dir / "parse_errors.csv", ["kind", "path", "error"], error_rows)


def write_outputs(result: AuditResult, output_dir: Path, top_n: int) -> str:
    output_dir.mkdir(parents=True, exist_ok=True)
    summary = aggregate(result)
    office_names = office_name_rows(result.records)
    unresolved = unresolved_rows(result.records)
    casing = casing_rows(result.records)
    (output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    write_role_csvs(output_dir, result.records, office_names, unresolved, casing)
    write_summary_csvs(output_dir, result, summary)
    write_inventory_csvs(output_dir, result)
    write_report(output_dir / "report.md", summary, unresolved, office_names, casing, top_n)
    return json.dumps(summary, sort_keys=True)
