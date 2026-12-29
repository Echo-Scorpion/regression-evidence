# Adding a fourth runner

A maintainer reviewing `SHIP-1` needs the phone result from the shipment suite. The same title also appears in an unrelated suite. These commands use the committed captures and require only Python 3.13 or 3.14.

```console
python app.py explain demo/node/clean
python app.py explain demo/node/filter
python app.py explain demo/node/fault
python -m unittest tests.test_node
```

Expect a clean pass, a missing requirement and a failed requirement in that order. In the filtered capture the only pass has exactly the desired leaf name. The suite differs. A new filter run cannot borrow a previous pass.

## Profile boundary

`node-25.2.1-events-1` accepts a Node 25.2.1 `node:test` reporter stream collected by [events.mjs](../tools/node/events.mjs). Use one source file per slot and one level of named suites. The report contains ordered leaf and suite completion events. The suite follows its children. A file boundary, an unsupported depth, missing parent, unsuccessful suite, missing final summary or a mismatch between summary and event counts prevents clearance. Suite counts only check completeness. Each required identity still needs an exact leaf.

The identity fields are the runner `node`, declared variant, relative test file, suite and full leaf title. The reporter retains the event index, line, column, failure type, skip and to-do flags. The real clean export has `test:pass` events for a skipped test and a to-do test. The first maps to skipped. A to-do flag alone cannot establish that execution never started, so its result is incomplete. Only a clean unmarked leaf can pass. This profile is for single executions. Put workflow reruns in separate packet generations.

The [adapter](../regression_evidence/adapters/node_test.py) produces rows and warnings through the same interface as the other profiles. Its only registration is in the [profile registry](../regression_evidence/adapters/__init__.py). A caller can also provide a new trusted Python profile directly to `inspect_packet`. Packets cannot name code to import.

## Reproduce from local tools

With Node 25.2.1 already available, run the following command in the project root with an unused output path.

```console
python -m tools.node_controls work/node-repeat
python app.py explain work/node-repeat/filter
```

The producer starts the included fictional tests in a new temporary directory. The clean product chooses the latest revision. The faulty copy always accepts incoming data. The filtered run selects only the unrelated group. No network or package installation is required. The packet reader never launches Node. To retire the adapter, stop requesting the profile and keep the original reader for archived packets. Unsupported versions raise a structural error.
