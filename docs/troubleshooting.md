# Troubleshooting a review

Start with `python app.py explain DIRECTORY --format brief`. Use `--format json` for the planned identities, full digests, findings and excluded observations. Quote paths containing spaces.

| Symptom | What to check |
| --- | --- |
| The command exits 0 with a problem | A valid decision exits 0. Read `status` before accepting the evidence. For `prove`, require `demonstrated` for the specific comparison. |
| A known pass shows as `missing` | Compare runner, variant, suite, class and full test name, including parameters. Check selection and job assignment. In [the filtered Node run](../demo/node/filter/events.json) the same title passed in an unrelated suite. |
| A later pass still needs review | Use [the retry packet](../examples/05-retry-pass/) to see why the attempt number takes precedence over file order. Recover the original attempt sequence if the exporter lost it. |
| The revision matches but the result is stale | Compare the build digest and job generation. Inspect [the disrupted packet](../demo/disrupted/manifest.json). Collect a current report and keep earlier decisions separate. |
| Two passes are ambiguous | Look for a repeated upload or duplicate identity at one attempt. Preserve both deliveries and establish the actual assignment from the collector. |
| A file or digest check fails | Keep the original bytes, including line endings. Recover the approved plan or artifact from a trusted source. A replacement digest calculated from the questioned file cannot resolve the discrepancy. |
| The reader rejects an export | Check [exact versions and required fields](profiles.md). Vitest’s ordinary final JSON lacks the observer data. Many JUnit dialects fall outside the small XML contract. |
| A packet cannot be opened | Use a local directory with a readable `manifest.json` and ordinary files directly beside it. Remove links and nested references from the producer’s layout. A declared unreadable file is an error. An absent delivery is a review finding. |
| The CLI is unavailable | Check `python --version` and your virtual environment. Run `python app.py --version` from the source root, or `python -m regression_evidence --version` after installation. |

Windows users can replace `python` with `py -3.13` or `py -3.14`. Use a UTF-8 terminal for human-readable output. The compact JSON form uses ASCII escapes.

For an unexpected result, reduce it to a fictional example and follow [the contribution guide](../CONTRIBUTING.md). Protect original reports, identifiers and sealed bundles.
