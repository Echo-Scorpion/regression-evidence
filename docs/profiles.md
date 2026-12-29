# What the runner reports preserve

A profile identifies the exact exporter and the interpretation used for its fields. Select it in both the independently reviewed plan and the observed job declaration. Unknown profiles, invalid shapes and unrecognized pinned versions produce an input error. A recognized gap or contradictory observation produces a review.

| Profile | Required runner | Exact suite, class and name | Proof available |
| --- | --- | --- | --- |
| `junit-1` | Supplied by the run | Suite name, testcase classname, testcase name | The [small XML contract](../SPEC.md) for an independently attested single attempt |
| `pytest-9.0.2-events-1` | `pytest` | Literal `pytest`, module path, entire node ID including parameter ID | Collection, explicit deselection, setup, call, teardown, expected-failure flags and separate ordered sessions |
| `playwright-1.58.2-json` | `playwright` | Spec file, nested describe titles, spec title | One named project per job, numeric retries, expected status, raw result, worker and native shard where supplied |
| `vitest-4.0.18-observer-1` | `vitest` | Module file, group titles, title including case parameter | Reporter state, expected failure, retry count, repeat count and flaky marker |
| `node-25.2.1-events-1` | `node` | Relative file, one top-level suite, leaf name | Skip, to-do, failure, file position, suite completion and final counts |
| `pytest-json-ctrf-0.6.5` | `pytest` | Literal `pytest`, single file, node ID with optional parameters as described below | Selected CTRF 1.0.0 fields, ordered prior attempts and raw expected failures |
| `playwright-ctrf-json-reporter-0.4.0` | `playwright` | File and groups from the suite array, leaf name | Selected CTRF 0.3.0 fields, declared project, raw result and prior attempts |

The plan records the platform variant, including device, dependency set or runner configuration whenever these change the required identity. Only Playwright's named project is checked directly against a variant in these native profiles. Other variants are declarations by the collector. Never infer them from the report filename. Use distinct variants or test IDs for independent parameter sets.

The group encoding joins nested titles with `/` and escapes `~` as `~0` and `/` as `~1`. A root-level test uses `~root`. The name `a/b` inside a single group cannot match nested groups `a` and `b`. A renamed test requires a declared mapping in the reviewed plan.

## Live controls kept in this project

The source tree includes [fictional producer code](../tools/fiction/), [captured controls](../tests/fixtures/native/) and [three packaged releases](../demo/). The browser exports retain the native decision fields. A whitelist drops volatile timing, machine paths, logs, attachments and error bodies. Session and diagnostic exports use the supplied hooks. Test locations in JSON use zero-based array indices. The compact JUnit profile numbers the suite and child from one. These are scoped examples rather than a promise of universal reporter compatibility.

- **pytest.** The [collector](../tools/fiction/conftest.py) records selected and deselected IDs and phase outcomes. A skipped setup, call failure, teardown error or unexpected success cannot establish a clean pass. The captured retry uses two complete sessions in declared order. The filter control explicitly deselects the phone parameter while running the wide one.
- **Playwright.** A native project must equal the variant. The exporter starts retries at zero. The evaluator translates to one-based attempts before sorting. An expected failure still records a failure. The list-only report contains no execution attempts. On its own this gives incomplete evidence. An independently recorded list-only job establishes nonexecution. The filter control leaves a same-title pass in another suite. The [shard experiment](../tools/shards.py) assigns two such titles to separate jobs before either starts.
- **Vitest.** The [observer](../tools/fiction/observer.mjs) uses per-case diagnostics. A final green result with retries, repeats, missing diagnostics or an expected failure is held. A count cannot reconstruct the missing attempts. Use a versioned richer adapter if those attempts become available. Standard final-only JSON is outside this profile.
- **Node.** The [fourth integration](node-profile.md) checks both a skipped and a to-do test reported as `test:pass`. A filtered run containing only the unrelated suite cannot clear the required row.

### The same pytest session, two different answers

The [paired capture](../tests/fixtures/paired/) retains seven tests from one local pytest 9.0.2 run. The XML keeps the wide pass and the phone skip. The test named `test_unexpected_success` has no child marker, so the narrow XML contract reads it as passed. The hook recorded the expected-failure marker, so the event profile holds it as incomplete. This is an observable limit of the exporter. Never assert single, unconverted outcomes for a pipeline where expectation markers can be lost.

### Conflicting completion records

Each native Playwright test must carry its own complete retry sequence beginning at zero. Two records with the same title and complementary gaps cannot provide a single history.

The pytest observer compares exit codes 0 and 1 against the presence of failed phases in that session. The Vitest observer checks a passed or failed completion reason against the recorded cases. A run reporting failure without a failed event can indicate a missing row or a problem outside a test. A successful run reporting a failed event is also inconsistent. Either conflict holds the packet for review. Actual failures remain visible and purported passes lose clean status.

## Reduced CTRF compatibility cases

The [CTRF fixtures](../tests/fixtures/ctrf/) are hand-reduced projections of fields observed in earlier local exporter experiments. The original temporary reports were removed. These projections have fictional identifiers and reduced summaries. They test a narrow compatibility contract. They are separate from the four captured native runner profiles. Recheck full exports and the producer version in the actual environment before relying on a CTRF integration.

Use one project per Playwright report. The suite array begins with project and file, followed by group names. Each test needs a unique `testId`. The raw status is required to trust a reported Playwright pass. A raw failure wins even if a detection test was expected to fail. Supply a matching run ID and revision when the document records `runId` and `environment.commit`. The operator declares the exporter version through the profile. The document independently supplies the tool name and specification version.

A pytest row uses its complete node ID. If a parameters object exists, use the ASCII JSON encoding of the pair `[name, parameters]` with sorted object keys and compact separators as its name. For example, the wide fixture uses `["test_drawing.py::test_trace[wide]",{"size":1024}]`. This prevents a new value with a reused parameter ID from matching the old requirement.

Prior retry entries are ordered and exclude the final result. If present, their attempt numbers must agree with their one-based positions. The recorded retry count must agree with the number of entries. A missing prior result, contradictory raw status, repeated producer ID or inconsistent total cannot clear the packet. The reader also checks any supplied passed, failed, skipped, pending and other counts against the exporter's final status labels. Counts never substitute for a row.

## Choosing a format

Use [version 1](../examples/01-skipped-phone/) when the producer reliably preserves single attempts and the only question is the original revision-and-test contract. Use [version 2](release-packets.md) when build identity, shard inventory, generation, checkpoints or archive replay matter. A producer that suppresses attempts or expected failures cannot recover those facts by relabeling a final-only XML file as a single execution. Preserve it for diagnosis and collect a richer report.

No nextest profile, hosted collector or remote tracker is installed. A future integration must first identify the native attempt, filtering and interruption fields and add its own conformance cases.
