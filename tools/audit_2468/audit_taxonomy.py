from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable, Mapping

from audit_models import ConfigFinding, RoleEntry, RoleKind


def config_paths(repo_root: Path, data_path: Path) -> list[Path]:
    relative = data_path.relative_to(repo_root)
    state, level = relative.parts[1:3]
    locality = data_path.stem
    candidates = [
        repo_root / "data_source" / level / "config.yml",
        repo_root / "data_source" / state / "config.yml",
        repo_root / "data_source" / state / level / "config.yml",
        repo_root / "data_source" / state / level / locality / "config.yml",
    ]
    return [path for path in candidates if path.is_file()]


def config_scope(relative_path: Path) -> str:
    parts = relative_path.parts
    if len(parts) == 3 and parts[1] == "local":
        return "global-local"
    if len(parts) == 3:
        return "state"
    if len(parts) == 4:
        return "state-level"
    return "locality"


def parse_role_config(
    raw: Any, relative_path: Path, sha256: str
) -> tuple[list[RoleEntry], ConfigFinding]:
    roles = raw.get("roles", []) if isinstance(raw, Mapping) else []
    if not isinstance(roles, list):
        raise ValueError("top-level roles must be a list")

    entries = []
    alias_count = canonical_count = exclusion_count = 0
    for index, item in enumerate(roles):
        if not isinstance(item, Mapping):
            raise ValueError(f"roles[{index}] is not an object")
        role = str(item.get("role", "")).strip()
        if not role:
            raise ValueError(f"roles[{index}] has no role")
        aliases = item.get("aliases") or []
        if isinstance(aliases, str):
            aliases = [aliases]
        if not isinstance(aliases, list):
            raise ValueError(f"roles[{index}].aliases is not a list")
        clean_aliases = tuple(
            str(alias).strip() for alias in aliases if str(alias).strip()
        )
        kind = RoleKind(str(item.get("kind", RoleKind.CANONICAL)).strip().lower())
        alias_count += len(clean_aliases)
        canonical_count += kind == RoleKind.CANONICAL
        exclusion_count += kind == RoleKind.EXCLUSION
        entries.append(
            RoleEntry(
                role=role,
                aliases=clean_aliases,
                kind=kind,
                source_path=str(relative_path),
            )
        )

    finding = ConfigFinding(
        path=str(relative_path),
        scope=config_scope(relative_path),
        role_count=len(entries),
        alias_count=alias_count,
        canonical_count=canonical_count,
        exclusion_count=exclusion_count,
        sha256=sha256,
    )
    return entries, finding


def merge_role_entries(groups: Iterable[list[RoleEntry]]) -> list[RoleEntry]:
    merged: dict[str, RoleEntry] = {}
    for entries in groups:
        for entry in entries:
            merged[entry.role.lower()] = entry
    return list(merged.values())


def build_alias_map(entries: Iterable[RoleEntry]) -> dict[str, RoleEntry]:
    aliases: dict[str, RoleEntry] = {}
    for entry in entries:
        if entry.kind != RoleKind.CANONICAL:
            continue
        aliases[entry.role.lower()] = entry
        for alias in entry.aliases:
            aliases[alias.lower()] = entry
    return aliases
