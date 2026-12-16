# DataLens V0.3 · Reproducible CSV preprocessing

<!-- Maintainer: use the final distribution tag described in RELEASE.md.
Confirm LICENSE, THIRD_PARTY_NOTICES.md and verification results in that exact
tree before publishing. Update the verification summary for the tagged commit.
Copy the body below into the GitHub release editor. -->

DataLens v0.3 is a local, single-user CSV data analysis workbench for research
and teaching. It combines preview, descriptive statistics, read-only quality
checks, preprocessing pipelines, derived dataset history, and verified Python
replay.

## Try it on Windows

Extract the source archive. With Python 3.12 and Node.js 24 installed,
run `scripts\start-windows.cmd` in the project root. After startup open
`http://127.0.0.1:5173/`. For manual installation see `README.md` or
`README_zh.md`. The interface is in Simplified Chinese.

Upload `docs/examples/quality_example.csv`, fill `value` with the median,
and deduplicate whole rows. Preview should show 8 → 7 rows and 1 → 0
missing cells. Use the exact parent CSV for Python replay.

## Highlights

- CSV upload with UTF-8/BOM parsing, type inference, pagination, and immutable
  source bytes.
- Missingness, duplicate, outlier, field-variation, and fixed-interval time
  quality analysis.
- Ordered preprocessing for filling, deduplication, outlier actions, column
  management, type conversion, filtering, scaling, and categorical encoding.
- Preview-before-save workflow with parent/child version history, SHA-256
  digests, local recipes, and a standalone Python script.
- Python replay summaries preserve characters supported by the output encoding
  and escape other characters. CSV output remains UTF-8.
- Synthetic penguin data and an eight-row quality example for first-run checks.

## Important limitations

- Keep the application on loopback for a single trusted user. It has no login.
- The default limits are 10 MiB, 100,000 rows, 128 columns, and 500,000 data
  cells. Processing is in memory and performance depends on the host.
- Time continuity uses fixed-second intervals. Preprocessing interpolation and
  directional filling follow current row order, do not sort by a time field,
  and do not infer groups; future-row leakage is possible.
- DataLens is available under the MIT License. See `LICENSE` and
  `THIRD_PARTY_NOTICES.md` in the distribution.

## Verification

The local release review passed 114 backend tests, 45 frontend tests, and the
production frontend build on Windows with Python 3.12.16 and Node.js 24.21.0.
See `docs/VERIFICATION.md` in the source archive for the precise test scope.
