# Contributing

Start with the [skipped phone example](README.md#try-it) and the [matching rules](SPEC.md). For a bug, a small fictional packet with the wrong decision is especially useful. Use [private reporting](SECURITY.md) for security problems and follow the [community expectations](CODE_OF_CONDUCT.md).

## Before opening a pull request

1. Explain which result should count and why. For a changed rule, add a test for both an exact match and a similar result that must stay under review. Derive the expected answers independently of the reader.
2. Keep runner execution outside the library. Document new exporter versions, the identity fields they preserve and what a missing field means. The [Node integration](docs/node-profile.md) is a worked example.
3. Use only material you may share under the project license. Identify real runner output, hand-reduced reports and synthetic inputs separately. Check content, attachments and metadata for private information. Do not attach raw work exports.
4. Include new source files explicitly in [MANIFEST.in](MANIFEST.in) and update `.gitignore` where needed. Preserve the exact bytes of recorded packets. If a report view changes, regenerate the HTML with `python -m tools.walkthrough` and inspect the diff.

Use Python 3.13 or 3.14 from the source root. The reader and saved examples require only the standard library.

```console
python verify.py --run python app.py
python -m unittest discover
python -m tools.walkthrough --check
```

See [verification](docs/verification.md) for build isolation and the two-version checks. State what you ran and what remains unverified. An issue is optional for a focused change.

Contributions are accepted under [Apache License 2.0](LICENSE). Include any required attributions and update [third-party provenance](THIRD_PARTY.md) when applicable.
