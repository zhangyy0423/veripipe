# Changelog

All notable changes to this project are documented here. The format is based on
the "Keep a Changelog" convention and the project aims to follow semantic
versioning.

## [Unreleased]

## [0.1.2] - 2026-12-27

### Added
- MCP `run_batch` supports offline `external` replay. It requires explicit
  `dry_run=true` and non-empty `adapter`, `semantic_map`, and `report` paths.
  The same checks apply to `run_loop` so neither tool runs the adapter command.
- Sampling-time contract (`expected_terminal_state.observed_when` + executor
  `observed_at`): when the semantic-map entry declares the moment a terminal
  state must be read at, a missing or different sampling method withholds the
  scenario fail-closed with an `observed_when` reason instead of silently
  judging a possibly-stale state.
- Console entry points: `veripipe` (run a batch), `veripipe-report` (funnel
  summary), `veripipe-mcp` (stdio server), so `pip install veripipe` puts the
  tools on PATH.
- Scoped hold-back reasons: when the L2 oracle withholds a scenario as
  `inconclusive`, the batch result now carries `inconclusive_count` and a
  `frustration_reasons` map (bucket: `contract` / `observation` / `opaque`).
  `veripipe-report` renders them, so "nothing filed, no defect" explains
  exactly why instead of one opaque no-signal number.
- The demo prints the L2 reason for every withheld verdict.

### Fixed
- Re-verification preserves `observed_at` so a reproduced failure sampled at
  the required time can be reported.
- `oracle_l2` retains `observed_when` and `observed_at` on pass, fail, and
  inconclusive results.
- The Windows installer skips directory fsync in `atomic_write` while keeping
  file flush, fsync, and atomic replacement. Other platforms still sync the directory.

### Changed
- The bundled adapters declare `framework_version` 0.1.2 to match `VERSION`.

## [0.1.1] - 2026-10-09

### Added
- First release on PyPI: `pip install veripipe`.
- `.github/workflows/release.yml`: on a published GitHub release, builds the
  sdist and wheel, checks the wheel imports and that the tag matches `VERSION`.
  Publishing through PyPI trusted publishing runs only when the repository
  variable `PYPI_TRUSTED_PUBLISHING` is `true`.
- Project URLs and author in the package metadata.

### Changed
- The README opens with the agent that reports "done" without the task being
  complete, then narrows to web/HTTP product testing; the demo paragraph names
  all three outcomes. Chinese name (执簿判官), slogan, and banner line added.
- Install instructions lead with PyPI.
- Adapters must declare `framework_version: "0.1.1"`; the installer still
  requires an exact match with `VERSION`. The neutral fixtures are updated.
- `docs/dsh-plugin.md` points to the separate `dsh-veripipe` host plugin for
  turn-end receipts.

## [0.1.0] - 2026-09-20

Everything in this section is in the `v0.1.0` tag and its GitHub release
assets. The first two lists were recorded under "Unreleased" before the tag was
cut and were never moved.

### Added
- **`external` executor.** A product-neutral `--executor external` that runs a
  product-provided command (from the owner-gated `adapter.external` block)
  returning structured `observed_state` JSON; judged by the standard L2
  `machine_check` oracle. A `--dry-run --report` fixture replays recorded states
  offline. Lets a product with a custom transport (e.g. a WebSocket RPC mux)
  join the pipeline through the standard CLI without adding product code to the
  core.
- **`publish-github` skill.** Turns machine-verified queue `bug_report` events
  into GitHub Discussion/Issue drafts. Dry-run by default (posting needs
  `--post` and `--yes`); eligible findings are `bug_report` with
  `oracle_level ∈ {L1,L2,L3}` and `llm_involvement == none`; deduped by
  fingerprint, capped, neutral bodies, automated-disclosure footer. The `gh`
  boundary is injectable and covered by offline unit tests.
- **Methodology.** `docs/methodology.md` writes up the anti-false-positive
  method on its own terms (the one rule, the L1–L3 ladder with L4 quarantined,
  veto-only models, fail-closed, structured-state-not-text, neutral engine,
  low-noise publishing, worked examples).
- **Runnable demo.** `examples/demo.py` walks one contract through three agent
  runs (pass / machine-verified failure / inconclusive) on neutral fixtures,
  with an offline test.
- **Funnel summary.** `pipeline_v2.fp_report` aggregates orchestrator result
  JSON(s) into an auditable number: candidate checks executed, filed as
  machine-verified findings, and withheld (with rates).
- **GitHub Action.** A composite `action.yml` writes the funnel summary to the
  CI job summary and can fail a step on any filed finding (`fail-on-filed`).
- **Second neutral product.** A `notes` fixture and `second-product.sh` contract
  drive a second, unrelated product end-to-end through the same core.
- **Docs.** `docs/adapters.md` documents the executor matrix and the
  bring-your-own-transport pattern; `docs/publish-github.md` and
  `docs/github-action.md` added; README carries a Documentation index and a
  60-second demo in the Quickstart.
- **Adoption guide.** `docs/adoption.md` (try / install / run / wire an MCP host
  / point at a product / gate CI) plus a `CONTRIBUTING.md` and issue/PR
  templates; the README first screen states value, audience, and a one-command
  try.
- **Demo material.** `examples/demo.cast` (an asciinema recording of the real
  demo) and `examples/record-demo.sh`.
- **Funnel trend.** `pipeline_v2.fp_report --trend` shows filed/withheld per
  batch over time with an aggregate row.
- **CI.** Contract gates `tests/contract/external.sh`,
  `tests/contract/second-product.sh`, and `tests/contract/third-product.sh`
  exercise the `external` executor end-to-end against three differently-shaped
  neutral fixtures (`notes`: count/contains_key; `svc`: all_true/eq).

### Changed
- Declared **PyYAML** as the single runtime dependency (used to load
  semantic/code maps) and install it in CI; corrected the earlier
  "standard-library only (core)" wording. The MCP server remains
  standard-library only (zero third-party dependencies).

### Added (initial cut)
- Product-neutral verification core (`pipeline_v2`): L1–L3 oracle chain,
  structured L2 terminal-state oracle, asymmetric LLM veto, fail-closed
  behaviour, SQLite ledger, funnel, one-page batch brief.
- Guarded two-phase publishing to an offline JSONL queue.
- Zero-dependency MCP stdio server (`pipeline_v2_mcp`).
- Manifest-driven, fail-closed installer with symmetric Claude Code / Codex /
  dsh host thin-shells.
- Executors: `mock`, `playwright` (spec-as-oracle), `http` (L3 + bounded L1),
  `l1-fuzz`.
- CI gates: bash-syntax, python-syntax, secret-scan, contract, unit; GitHub
  Actions matrix across Python 3.9–3.12.
