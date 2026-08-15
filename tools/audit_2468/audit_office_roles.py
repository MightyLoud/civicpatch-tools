#!/usr/bin/env python3
"""Read-only public-data audit for CivicPatch issue #2468."""

from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

import yaml

from audit_models import (
    AuditResult,
    DivisionShape,
    FileFinding,
    ParseError,
    RecordFinding,
    RecordStatus,
    RoleEntry,
)
from audit_reporting import write_outputs
from audit_taxonomy import (
    build_alias_map,
    config_paths,
    merge_role_entries,
    parse_role_config,
)

OPEN_DATA_COMMIT = "c4ad6838ca0bccf1a90af42c2c7e3f7342567dbf"
UNKNOWN_OFFICE = "Unknown Office"


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Measure office.name role loss in a CivicPatch/open-data checkout."
    )
    parser.add_argument("repo_root", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("audit_2468_output"))
    parser.add_argument("--expected-commit", default=OPEN_DATA_COMMIT)
    parser.add_argument("--states", nargs="*")
    parser.add_argument("--top-n", type=int, default=25)
    parser.add_argument("--allow-dirty", action="store_true")
    return parser.parse_args(argv)


def git_output(repo_root: Path, *arguments: str) -> str:
    try:
        result = subprocess.run(
            ["git", "-C", str(repo_root), *arguments],
            check=True,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    except (FileNotFoundError, subprocess.CalledProcessError) as error:
        detail = getattr(error, "stderr", "") or str(error)
        raise RuntimeError(f"Git command failed: {detail.strip()}") from error
    return result.stdout.strip()


def validate_checkout(
    repo_root: Path, expected_commit: str | None, allow_dirty: bool
) -> str:
    if not (repo_root / "data").is_dir() or not (repo_root / "data_source").is_dir():
        raise RuntimeError("Expected CivicPatch/open-data data/ and data_source/ directories.")
    commit = git_output(repo_root, "rev-parse", "HEAD")
    if expected_commit and commit != expected_commit:
        raise RuntimeError(f"Commit mismatch: expected {expected_commit}, observed {commit}.")
    if not allow_dirty and git_output(repo_root, "status", "--porcelain"):
        raise RuntimeError("Worktree is dirty; run against a clean checkout.")
    return commit


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_yaml(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as source:
        return yaml.safe_load(source)


def normalize_states(states: Sequence[str] | None) -> set[str] | None:
    if not states:
        return None
    normalized = {state.strip().lower() for state in states if state.strip()}
    invalid = sorted(
        state for state in normalized if len(state) != 2 or not state.isalpha()
    )
    if invalid:
        raise RuntimeError(f"Invalid state code(s): {', '.join(invalid)}")
    return normalized


def iter_people_files(repo_root: Path, states: set[str] | None) -> list[Path]:
    files = []
    for path in repo_root.glob("data/*/local/*.yml"):
        state = path.relative_to(repo_root).parts[1].lower()
        if states is None or state in states:
            files.append(path)
    return sorted(files)


def load_alias_map(
    paths: list[Path], result: AuditResult, cache: dict[Path, list[RoleEntry]]
) -> dict[str, RoleEntry]:
    groups = []
    for path in paths:
        if path not in cache:
            relative = path.relative_to(result.repo_root)
            try:
                entries, finding = parse_role_config(
                    read_yaml(path) or {}, relative, sha256_file(path)
                )
                cache[path] = entries
                result.configs[finding.path] = finding
            except (OSError, ValueError, yaml.YAMLError) as error:
                result.config_errors.append(
                    ParseError(path=str(relative), error=str(error))
                )
                cache[path] = []
        groups.append(cache[path])
    return build_alias_map(merge_role_entries(groups))


def split_office_name(office_name: str) -> tuple[str, ...]:
    if not office_name or office_name == UNKNOWN_OFFICE:
        return ()
    return tuple(part.strip() for part in office_name.split(" - ") if part.strip())


def expected_division_base(jurisdiction_ocdid: str) -> str:
    prefix = "ocd-jurisdiction/"
    suffix = "/government"
    if not jurisdiction_ocdid.startswith(prefix) or not jurisdiction_ocdid.endswith(
        suffix
    ):
        return ""
    body = jurisdiction_ocdid[len(prefix) : -len(suffix)]
    return f"ocd-division/{body}"


def classify_division(
    division_ocdid: str, jurisdiction_ocdid: str
) -> tuple[DivisionShape, str]:
    if not division_ocdid:
        return DivisionShape.MISSING, ""
    if not division_ocdid.startswith("ocd-division/"):
        return DivisionShape.INVALID_PREFIX, ""
    base = expected_division_base(jurisdiction_ocdid)
    if not base:
        return DivisionShape.INVALID_JURISDICTION, ""
    if division_ocdid == base:
        return DivisionShape.BARE_JURISDICTION, ""
    if division_ocdid.startswith(f"{base}/"):
        return DivisionShape.SUBDIVISION, division_ocdid[len(base) + 1 :]
    return DivisionShape.JURISDICTION_MISMATCH, ""


def text(value: Any) -> str:
    return "" if value is None else str(value)


def classify_parts(
    office_name: str,
    parts: tuple[str, ...],
    aliases: Mapping[str, RoleEntry],
) -> tuple[
    RecordStatus,
    tuple[str, ...],
    tuple[str, ...],
    tuple[tuple[str, str], ...],
]:
    if not office_name:
        return RecordStatus.MISSING_OFFICE, (), (), ()
    if office_name == UNKNOWN_OFFICE:
        return RecordStatus.UNKNOWN_OFFICE, (), (), ()
    if not aliases:
        return RecordStatus.PASSTHROUGH_NO_ALIAS_MAP, parts, (), ()

    resolved = []
    unresolved = []
    casing = []
    for part in parts:
        match = aliases.get(part.lower())
        if match is None:
            unresolved.append(part)
            continue
        resolved.append(match.role)
        if part != match.role and (
            part.lower() == match.role.lower() or part == match.role.title()
        ):
            casing.append((part, match.role))
    status = RecordStatus.LOSSY if unresolved else RecordStatus.CLEAN
    return status, tuple(resolved), tuple(unresolved), tuple(casing)


def audit_record(
    record: Mapping[str, Any],
    path: Path,
    state: str
    index: int,
    aliases: Mapping[str, RoleEntry],
    used_configs: tuple[str, ...],
    repo_root: Path,
) -> RecordFinding:
    office = record.get("office") if isinstance(record.get("office"), Mapping) else {}
    office_name = text(office.get("name")).strip()
    division_ocdid = text(office.get("division_ocdid")).strip()
    jurisdiction_ocdid = text(record.get("jurisdiction_ocdid")).strip()
    parts = split_office_name(office_name)
    status, resolved, unresolved, casing = classify_parts(office_name, parts, aliases)
    division_shape, division_tail = classify_division(
        division_ocdid, jurisdiction_ocdid
    )
    return RecordFinding(
        path=str(path.relative_to(repo_root)),
        state=state,
        record_index=index,
        person_id=text(record.get("id")),
        person_name=text(record.get("name")),
        office_name=office_name,
        jurisdiction_ocdid=jurisdiction_ocdid,
        division_ocdid=division_ocdid,
        status=status,
        parts=parts,
        resolved_roles=resolved,
        unresolved_parts=unresolved,
        casing_candidates=casing,
        division_shape=division_shape,
        division_tail=division_tail,
        config_paths=used_configs,
    )


def audit_people_file(
    path: Path,
    result: AuditResult,
    config_cache: dict[Path, list[RoleEntry]],
) -> None:
    relative = path.relative_to(result.repo_root)
    state = relative.parts[1].lower()
    paths = config_paths(result.repo_root, path)
    used_configs = tuple(str(item.relative_to(result.repo_root)) for item in paths)
    aliases = load_alias_map(paths, result, config_cache)
    try:
        records = read_yaml(path) or []
        if not isinstance(records, list):
            raise ValueError("top-level YAML value is not a list")
    except (OSError, ValueError, yaml.YAMLError) as error:
        result.parse_errors.append(ParseError(path=str(relative), error=str(error)))
        return

    result.files.append(
        FileFinding(
            path=str(relative),
            state=state,
            record_count=len(records),
            config_paths=used_configs,
            sha256=sha256_file(path),
        )
    )
    for index, record in enumerate(records):
        if not isinstance(record, Mapping):
            result.parse_errors.append(
                ParseError(path=f"{relative}#{index}", error="record is not an object")
            )
            continue
        result.records.append(
            audit_record(
                record,
                path,
                state,
                index,
                aliases,
                used_configs,
                result.repo_root,
            )
        )


def audit_repository(
    repo_root: Path,
    expected_commit: str | None,
    allow_dirty: bool,
    states: set[str] | None,
) => AuditResult:
    result = AuditResult(
        repo_root=repo_root,
        commit=validate_checkout(repo_root, expected_commit, allow_dirty),
        expected_commit=expected_commit,
        generated_at=datetime.now(timezone.utc).isoformat(),
    )
    config_cache: dict[Path, list[RoleEntry]] = {}
    for path in iter_people_files(repo_root, states):
        audit_people_file(path, result, config_cache)
    return result


def main(argv: Sequence[str] | None = None) -> int:
    arguments = parse_args(argv)
    try:
        result = audit_repository(
            arguments.repo_root.resolve(),
            arguments.expected_commit,
            arguments.allow_dirty,
            normalize_states(arguments.states),
        )
        summary = write_outputs(result, arguments.output_dir.resolve(), arguments.top_n)
    except RuntimeError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2

    print(summary)
    return 1 if result.parse_errors or result.config_errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
