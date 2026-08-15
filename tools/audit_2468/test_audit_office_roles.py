from __future__ import annotations

import json
import subprocess
from pathlib import Path

import yaml

from audit_office_roles import main


CONFIGURED_RECORDS = [
    {
        "id": "1",
        "name": "Clean Person",
        "office": {
            "name": "Mayor",
            "division_ocdid": "ocd-division/country:us/state:tx/place:testville",
        },
        "jurisdiction_ocdid": "ocd-jurisdiction/country:us/state:tx/place:testville/government",
    },
    {
        "id": "2",
        "name": "Mixed Person",
        "office": {
            "name": "Councilmember - Water Wizard",
            "division_ocdid": "ocd-division/country:us/state:tx/place:testville/council_district:1",
        },
        "jurisdiction_ocdid": "ocd-jurisdiction/country:us/state:tx/place:testville/government",
    },
    {
        "id": "3",
        "name": "Unknown Person",
        "office": {"name": "Unknown Office", "division_ocdid": ""},
        "jurisdiction_ocdid": "ocd-jurisdiction/country:us/state:tx/place:testville/government",
    },
    {
        "id": "4",
        "name": "Legacy Include Person",
        "office": {"name": "City Manager", "division_ocdid": "bad-prefix/example"},
        "jurisdiction_ocdid": "ocd-jurisdiction/country:us/state:tx/place:testville/government",
    },
]


def write_yaml(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(value, sort_keys=False), encoding="utf-8")


def init_repo(path: Path) -> str:
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    subprocess.run(
        ["git", "-C", str(path), "config", "user.name", "Audit Test"],
        check=True,
    )
    subprocess.run(
        ["git", "-C", str(path), "config", "user.email", "audit@example.invalid"],
        check=True,
    )
    subprocess.run(["git", "-C", str(path), "add", "."], check=True)
    subprocess.run(
        ["git", "-C", str(path), "commit", "--allow-empty", "-qm", "fixture"],
        check=True,
    )
    return subprocess.check_output(
        ["git", "-C", str(path), "rev-parse", "HEAD"], text=True
    ).strip()


def run_audit(repo: Path, output: Path) -> dict:
    commit = init_repo(repo)
    arguments = [str(repo), "--expected-commit", commit, "--output-dir", str(output)]
    assert main(arguments) == 0
    return json.loads((output / "summary.json").read_text(encoding="utf-8"))


def test_configured_loss_unknown_and_division_shapes(tmp_path: Path) -> None:
    repo = tmp_path / "open-data"
    write_yaml(
        repo / "data_source/local/config.yml",
        {
            "roles": [
                {"role": "mayor"},
                {"role": "council member", "aliases": ["councilmember"]},
                {"role": "city manager", "include": False},
            ]
        },
    )
    write_yaml(repo / "data/tx/local/place_testville.yml", CONFIGURED_RECORDS)

    output = tmp_path / "output"
    summary = run_audit(repo, output)

    assert summary["files_scanned"] == 1
    assert summary["records_scanned"] == 4
    assert summary["resolved_parts"] == 3
    assert summary["unresolved_parts"] == 1
    assert summary["lossy_records"] == 1
    assert summary["unknown_office_records"] == 1
    assert summary["division_shape_counts"] == {
        "bare_jurisdiction": 1,
        "invalid_prefix": 1,
        "missing": 1,
        "subdivision": 1,
    }
    assert "Water Wizard" in (output / "unresolved_parts.csv").read_text(encoding="utf-8")


def test_empty_alias_map_is_passthrough_not_loss(tmp_path: Path) -> None:
    repo = tmp_path / "open-data"
    (repo / "data_source").mkdir(parents=True)
    write_yaml(
        repo / "data/wa/local/place_passthrough.yml",
        [
            {
                "id": "1",
                "name": "Unconfigured Person",
                "office": {
                    "name": "Unusual Local Title - Another Title",
                    "division_ocdid": "ocd-division/country:us/state:wa/place:passthrough",
                },
                "jurisdiction_ocdid": (
                    "ocd-jurisdiction/country:us/state:wa/"
                    "place:passthrough/government"
                ),
            }
        ],
    )

    summary = run_audit(repo, tmp_path / "output")

    assert summary["resolved_parts"] == 0
    assert summary["unresolved_parts"] == 0
    assert summary["passthrough_parts_no_alias_map"] == 2
    assert summary["passthrough_records_no_alias_map"] == 1
    assert summary["drop_rate_percent"] == 0.0


def test_later_config_replaces_role_and_casing_is_reported(tmp_path: Path) -> None:
    repo = tmp_path / "open-data"
    write_yaml(
        repo / "data_source/local/config.yml",
        {
            "roles": [
                {"role": "council member", "aliases": ["councilmember"]},
                {"role": "councilmember at-Large"},
            ]
        },
    )
    write_yaml(
        repo / "data_source/wa/config.yml",
        {"roles": [{"role": "council member", "aliases": ["member"]}]},
    )
    write_yaml(
        repo / "data/wa/local/place_scope.yml",
        [
            {
                "id": "1",
                "name": "Overridden Alias",
                "office": {
                    "name": "Councilmember",
                    "division_ocdid": "ocd-division/country:us/state:wa/place:scope",
                },
                "jurisdiction_ocdid": "ocd-jurisdiction/country:us/state:wa/place:scope/government",
            },
            {
                "id": "2",
                "name": "Casing Person",
                "office": {
                    "name": "Councilmember At-Large",
                    "division_ocdid": "ocd-division/country:us/state:wa/place:scope",
                },
                "jurisdiction_ocdid": "ocd-jurisdiction/country:us/state:wa/place:scope/government",
            },
        ],
    )

    output = tmp_path / "output"
    summary = run_audit(repo, output)

    assert summary["lossy_records"] == 1
    assert summary["clean_records"] == 1
    assert "Councilmember" in (output / "unresolved_parts.csv").read_text(encoding="utf-8")
    casing = (output / "casing_candidates.csv").read_text(encoding="utf-8")
    assert "Councilmember At-Large,councilmember at-Large" in casing


def test_wrong_commit_fails_closed_without_outputs(tmp_path: Path) -> None:
    repo = tmp_path / "open-data"
    (repo / "data").mkdir(parents=True)
    (repo / "data_source").mkdir(parents=True)
    init_repo(repo)
    output = tmp_path / "output"

    assert main([str(repo), "--expected-commit", "0" * 40, "--output-dir", str(output)]) == 2
    assert not output.exists()


def test_dirty_checkout_fails_closed_without_outputs(tmp_path: Path) -> None:
    repo = tmp_path / "open-data"
    (repo / "data").mkdir(parents=True)
    (repo / "data_source").mkdir(parents=True)
    commit = init_repo(repo)
    (repo / "dirty.txt").write_text("uncommitted", encoding="utf-8")
    output = tmp_path / "output"

    assert main([str(repo), "--expected-commit", commit, "--output-dir", str(output)]) == 2
    assert not output.exists()
