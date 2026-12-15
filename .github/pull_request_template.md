## Summary

<!-- What changed and why? -->

## Scope and safety

- [ ] This change does not add real user data, secrets, databases, build output, or local paths.
- [ ] The change stays within the current version scope and does not implement unapproved V0.4 work.
- [ ] Statistical definitions, missing-value handling, precision, ordering, and leakage risks are documented where relevant.

## Validation

<!-- List the exact commands and actual results. -->

- [ ] In `backend/` run `.\.venv\Scripts\python.exe -m pytest`
- [ ] In `frontend/` run `npm.cmd test` and `npm.cmd run build`
- [ ] Processing changes include an independent script/export byte comparison.

## Documentation

- [ ] README/API/architecture/progress/changelog updated as needed.
