# Screenshots

Captured from the running Simplified Chinese UI on Windows, 2026-12-15.
Start with an empty, repository-external `DATALENS_DATA_DIR`.

1. [Workbench](workbench.jpg) shows the built-in synthetic penguin dataset.
2. [Quality](quality-overview.jpg) shows **数据质量** after uploading the
   [eight artificial station observations](../examples/quality_example.csv).
3. [Processing](processing.jpg) shows **数据预处理** after filling `value`
   with the median and deduplicating whole rows. Capture before saving.

[Workflow demo](workflow.gif) uses browser captures of the running v0.3.1
candidate on Windows. Playwright uploaded the synthetic CSV, opened the quality
overview, set median filling and deduplication, compared the preview, and
downloaded `process.py`. The replay used the exact synthetic parent CSV.

See the [third-party notices](../../THIRD_PARTY_NOTICES.md) for Lucide and
Feather icons visible in the screenshots and demo.

Do not commit screenshots containing real research data, local usernames,
absolute paths, tokens, or database contents.
