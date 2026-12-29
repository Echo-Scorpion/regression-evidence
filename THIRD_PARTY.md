# Origin of the examples and external tools

Regression Evidence is an independent project. The reader, collectors, example applications and tests are project source. The runtime uses the [Python standard library](https://docs.python.org/3/license.html). No runner, browser, third-party implementation, font file or third-party binary is bundled.

## What the repository contains

- `examples/` and `expected/` are hand-authored fictional XML packets and reference judgments. The additional patterns in `tests/oracle.txt` are synthetic controls.
- The reports in `demo/broken`, `demo/fixed`, `demo/relapse`, `demo/shards`, `demo/node`, `tests/fixtures/native` and `tests/fixtures/paired` record **actual executions of fictional tests**. The inputs, product names, revision labels and scenario identifiers were invented for this project. They do not represent customer or production records.
- The collectors retain selected event fields, relative fixture names and observed checkpoints. They omit hostnames, absolute paths, log bodies, traces, error text and volatile timing data. The plans and manifests come from the project’s producers. `demo/disrupted` simulates delivery faults by changing a copy of the corrected packet.
- Each `sample.zip` contains the example service, screen and client code from `tools/fiction` and a release label. The producer deliberately changes one screen condition in two builds. The Node product files use `tools/node/store.mjs` or its deliberate fault variant.
- `tests/fixtures/ctrf` contains hand-reduced, fictional projections of fields observed with pytest-json-ctrf 0.6.5 and playwright-ctrf-json-reporter 0.4.0. These are limited compatibility examples. The original full reports are unavailable.
- The HTML pages are generated from the supplied packets. The README image is a local browser capture of the project’s own offline walkthrough at 1280 × 880. It displays only the fictional example. Reproduction instructions are in `docs/verification.md`.

## Independently installed software

| Tool | Role and upstream terms |
| --- | --- |
| [pytest 9.0.2](https://github.com/pytest-dev/pytest/blob/9.0.2/LICENSE) | Python service tests, lifecycle events and paired XML |
| [Playwright 1.58.2](https://github.com/microsoft/playwright/blob/v1.58.2/LICENSE) | Browser tests and screenshot capture with its separately installed Chromium |
| [Vitest 4.0.18](https://github.com/vitest-dev/vitest/blob/v4.0.18/LICENSE) | Client compatibility tests and per-case diagnostics |
| [Node.js 25.2.1](https://github.com/nodejs/node/blob/v25.2.1/LICENSE) | JavaScript runtime and built-in test runner |
| [Setuptools 80.9.0](https://pypi.org/project/setuptools/80.9.0/) | Build backend only |
| [Checkout](https://github.com/actions/checkout/blob/v7.0.1/LICENSE) and [Setup Python](https://github.com/actions/setup-python/blob/v7.1.0/LICENSE) | Official GitHub Actions used by the repository workflow |

The project uses the [Apache License 2.0](LICENSE) with its [copyright notice](NOTICE). External tools retain their own licenses.
