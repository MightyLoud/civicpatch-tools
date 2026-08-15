from __future__ import annotations

from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class RoleKind(StrEnum):
    CANONICAL = "canonical"
    EXCLUSION = "exclusion"


class RecordStatus(StrEnum):
    CLEAN = "CLEAN"
    LOSSY = "LOSSY"
    PASSTHROUGH_NO_ALIAS_MAP = "PASSTHROUGH_NO_ALIAS_MAP"
    UNKNOWN_OFFICE = "UNKNOWN_OFFICE"
    MISSING_OFFICE = "MISSING_OFFICE"


class DivisionShape(StrEnum):
    MISSING = "missing"
    INVALID_PREFIX = "invalid_prefix"
    INVALID_JURISDICTION = "invalid_jurisdiction"
    BARE_JURISDICTION = "bare_jurisdiction"
    SUBDIVISION = "subdivision"
    JURISDICTION_MISMATCH = "jurisdiction_mismatch"


class FrozenModel(BaseModel):
    model_config = ConfigDict(frozen=True)


class RoleEntry(FrozenModel):
    role: str
    aliases: tuple[str, ...] = ()
    kind: RoleKind = RoleKind.CANONICAL
    source_path: str = ""


class ConfigFinding(FrozenModel):
    path: str
    scope: str
    role_count: int
    alias_count: int
    canonical_count: int
    exclusion_count: int
    sha256: str


class FileFinding(FrozenModel):
    path: str
    state: str
    record_count: int
    config_paths: tuple[str, ...]
    sha256: str


class RecordFinding(FrozenModel):
    path: str
    state: str
    record_index: int
    person_id: str
    person_name: str
    office_name: str
    jurisdiction_ocdid: str
    division_ocdid: str
    status: RecordStatus
    parts: tuple[str, ...]
    resolved_roles: tuple[str, ...]
    unresolved_parts: tuple[str, ...]
    casing_candidates: tuple[tuple[str, str], ...]
    division_shape: DivisionShape
    division_tail: str
    config_paths: tuple[str, ...]


class ParseError(FrozenModel):
    path: str
    error: str


class AuditResult(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    repo_root: Path
    commit: str
    expected_commit: str | None
    generated_at: str
    records: list[RecordFinding] = Field(default_factory=list)
    files: list[FileFinding] = Field(default_factory=list)
    configs: dict[str, ConfigFinding] = Field(default_factory=dict)
    parse_errors: list[ParseError] = Field(default_factory=list)
    config_errors: list[ParseError] = Field(default_factory=list)
