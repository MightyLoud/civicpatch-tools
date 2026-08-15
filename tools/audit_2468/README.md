# CivicPatch issue #2468 public-data audit

## Bottom line

This tool runs the public-data portion of `CivicPatch/civicpatch-tools#2468` against a clean, commit-pinned checkout of `CivicPatch/open-data`.

It measures:

- distinct `office.name` values overall and by state;
- records that split cleanly on the literal `" - "` delimiter;
- role parts the current configured parser would silently discard;
- the empty-alias-map passthrough branch separately from actual loss;
- `Unknown Office` and missing-office records;
- likely `.title()` casing mutations;
- `office.division_ocdid` shape distribution.

It does **not** query production. The `role_terms` / `role_aliases` inventory requested by item 6 of the issue remains a separate authorized read-only gate.

## Pinned authorities

- `CivicPatch/open-data@c4ad6838ca0bccf1a90af42c2c7e3f7342567dbf`
- `CivicPatch/civicpatch-tools@6f969c7c5a0229d7b20daf38daf9fb7a4767220f`

The runner fails closed when the checkout commit is wrong or the worktree is dirty.

## Run locally

```bash
git clone https://github.com/CivicPatch/open-data.git
cd open-data
git checkout c4ad6838ca0bccf1a90af42c2c7e3f7342567dbf

uv run --no-project \
  --with-requirements /path/to/tools/audit_2468/requirements.txt \
  python /path/to/tools/audit_2468/audit_office_roles.py . \
  --expected-commit c4ad6838ca0bccf1a90af42c2c7e3f7342567dbf \
  --output-dir ./audit_2468_output
```

Run the fixtures from the `civicpatch-tools` checkout:

```bash
PYTHONPATH=tools/audit_2468 \
  uv run --no-project \
  --with-requirements tools/audit_2468/requirements.txt \
  --with pytest \
  pytest -q tools/audit_2468/test_audit_office_roles.py
```

## Outputs

| File | Purpose |
|---|---|
| `report.md` | Short findings report and top-N lists |
| `summary.json` | Machine-readable headline metrics |
| `state_summary.csv` | State-level file, record, and status counts |
| `office_name_counts.csv` | Distinct office names and classifications |
| `office_name_counts_by_state.csv` | Distinct office names by state |
| `unresolved_parts.csv` | Parts the configured parser would discard |
| `casing_candidates.csv` | Observed values that look title-cased from canonical terms |
| `division_shape_counts.csv` | Bare jurisdiction, subdivision, mismatch, invalid, and missing counts |
| `record_findings.csv` | Record-level evidence trail |
| `input_manifest.csv` | Input paths, record counts, and SHA-256 hashes |
| `config_inventory.csv` | Public Git fallback config inventory and hashes |
| `parse_errors.csv` | Source and config parsing failures |

## Interpretation rules

- Split only on the literal delimiter `" - "`.
- Exact `Unknown Office` values are counted separately.
- With a nonempty alias map, an unmatched part is counted as discarded.
- With an empty alias map, all parts pass through unchanged and are **not** counted as loss.
- `drop_rate_percent` uses only configured records: discarded parts divided by resolved plus discarded parts.
- Public configs merge in current fallback order: global-local → state → state-level → locality.
- A later canonical role entry replaces an earlier entry with the same case-insensitive role value.

## Write safety

The runner reads YAML and Git metadata and writes only to the selected output directory. The workflow uses `contents: read`, checks out a pinned public repository, uploads evidence, and does not edit data, call production APIs, post issue comments, create commits, or merge pull requests.
