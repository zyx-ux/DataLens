# Contributing to DataLens

Thank you for helping improve DataLens. The project is a local, single-user
CSV workbench for research data analysis. Please read `AGENTS.md` and the
architecture document before changing behavior.

## Before opening an issue or pull request

- Reproduce bugs with synthetic or clearly licensed data. Never attach real
  research data, databases, credentials, or local configuration files.
- Check the current roadmap and progress documents. V0.4 and later are planned
  work, not current functionality.
- For statistical or preprocessing changes, describe the denominator, missing
  value treatment, units, precision limits, and any leakage or ordering risk.

## Development setup

On Windows, install Python 3.12, Node.js 22.12 or later, and Git. From the
repository root:

```powershell
Set-Location .\backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt

Set-Location ..\frontend
npm.cmd ci
```

Use two terminals as described in the [README](README.md). For a change,
fork the repository, create a topic branch from `main`, run the checks below
and open a pull request against `main`. Use [private reporting](SECURITY.md)
for security issues.

For Python upgrades, edit the direct requirements, install `requirements-dev.txt`
in a fresh Windows Python 3.12 environment, review `python -m pip freeze`
against the lock and verify `python -m pip check` after a clean locked install.
Commit both frontend manifests together after checking `npm.cmd ci`.

## Validation requirements

```powershell
# backend/
.\.venv\Scripts\python.exe -m pytest

# frontend/
npm.cmd test
npm.cmd run build
```

Changes to processing algorithms must also check that the generated Python
script and the exported CSV are byte-for-byte consistent. Use an isolated,
repository-external `DATALENS_DATA_DIR` for integration or capacity tests.

## Pull requests

- Keep changes focused and use Conventional Commits (`feat`, `fix`, `docs`,
  `test`, `refactor`, `perf`, or `chore`).
- Update affected documentation, tests, `CHANGELOG.md`, and
  `docs/PROGRESS.md`.
- Include commands actually run and their results. Do not claim browser,
  Docker, or high-concurrency validation that was not performed.
- Do not add generated data, `backend/data`, `node_modules`, `.venv`, build
  output, screenshots containing real data, or secrets.

Chinese project guidance is maintained in `AGENTS.md` and `README_zh.md`.
