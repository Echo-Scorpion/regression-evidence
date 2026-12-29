# Regression Evidence

[![Evidence checks on main](https://github.com/Echo-Scorpion/regression-evidence/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Echo-Scorpion/regression-evidence/actions/workflows/ci.yml)

**The wide test passed. Did the phone test run?** A green job can hide a skipped device, a retry or a report from yesterday’s build. Regression Evidence compares a local test plan with the reports you collected and points to the files behind each decision.

For release reviewers, test engineers and CI maintainers. The Python library and CLI work offline with the standard library. Your CI system chooses and runs the tests.

## Try it

Use Python 3.13 or 3.14. From a clone or unpacked source archive, run this command at the project root. No installation or runner is needed.

```console
python app.py explain examples/01-skipped-phone --format brief
```

```text
REVIEW · v9
DRAW-2 / wide · passed · run-1.xml
DRAW-2 / phone · skipped · run-2.xml
```

The [plan](examples/01-skipped-phone/manifest.json) requires two variants of the same drawing check. [The phone report](examples/01-skipped-phone/run-2.xml) records a skip. Ask for a current phone execution even though [the wide report](examples/01-skipped-phone/run-1.xml) passed.

For JSON, run `python app.py examples/01-skipped-phone` and compare the [expected answer](expected/01-skipped-phone.json). **Read the top-level status.** Both `review` and `complete` exit 0. Invalid input or a command error exits nonzero with a diagnostic on stderr.

To install the command in an activated virtual environment, run `python -m pip install --no-deps .` from the source root. Pip needs access to the pinned build backend. Then try `regression-evidence --version`. The installed command and `python -m regression_evidence` accept the same arguments as `python app.py`. The [build guide](docs/verification.md) covers offline wheel installation.

## Inspect a realistic release

A fictional stock screen reconnects and shows three items. A delayed reply for an older revision briefly resets the phone to zero. The wide view stays correct. The same Playwright test caught the defect, passed on the correction and failed when the defect was deliberately reintroduced.

![Three captured phone checks after the delayed reply. The original and reintroduced defects show revision 8 with zero items. The corrected build keeps revision 9 with three items.](docs/phone-regression.png)

Open [the walkthrough](demo/index.html) locally in a browser or compare the recorded builds from the CLI.

```console
python app.py prove demo/broken demo/fixed demo/relapse --case VIEW-7 --variant phone --checkpoint "late response" --defect stale-visible
```

Expect `"status":"demonstrated"` with no findings. The verifier checks three distinct artifacts, unchanged test definitions and requirements, the same failure at the named checkpoint on either side of the correction and five other clean checks.

| Try another question | Command | Expected evidence |
| --- | --- | --- |
| Did a retry hide a failure? | `python app.py explain examples/05-retry-pass --format brief` | `retried` points to the first failure in `run-2.xml` |
| What if a report arrived twice? | `python app.py explain demo/disrupted --format brief` | Duplicate wide result, stale phone build, missing current phone job |
| Does the right title suffice? | `python app.py explain demo/node/filter` | The pass belongs to another suite. The required check is missing |
| Can a passing test reveal a break? | `python app.py explain demo/fixed` | All six checks pass. The old client rejects a changed payload, exactly what one test detects |

The supplied [pytest, Playwright, Vitest and Node captures](docs/profiles.md) come from real runs against fictional applications. The small XML examples are synthetic, the CTRF cases are hand-reduced, and the delivery faults are simulated. [See the provenance](THIRD_PARTY.md) and [how to reproduce the captures](docs/verification.md#regenerate-the-captures).

## Use your own evidence

- Start with the [small XML contract](SPEC.md) for exact runner, variant, suite, class, test name and revision matching. Look through the [13 example directories](examples/) and [answers](expected/).
- Use [release packets](docs/release-packets.md) to check build digests, job generations, shards and behavioral claims against an independently reviewed plan.
- See the [CLI and Python API](docs/usage.md) for explanations, replay, artifact checks, history and custom adapters. The [Node profile](docs/node-profile.md) shows a working collector.
- See [troubleshooting](docs/troubleshooting.md) for missing checks, unsupported exports and digest mismatches. [Verification](docs/verification.md) covers tests and packaging.

## Maturity and limits

This is an early, advisory tool. Adoption and any reduction in human review time remain unverified. The examples establish specific behaviors on fictional inputs. They do not establish production performance or compatibility with arbitrary reports.

Only the documented exporter profiles are supported. A final-only report can lose retries and expected failures. The reader cannot recover omitted requirements, authenticate a producer or judge a domain assertion. Keep the approved plan digest separately. There is no hosted collector, job scheduler, nextest profile or production application integration. Release owners decide whether to ship.

[Contributing](CONTRIBUTING.md) · [Community expectations](CODE_OF_CONDUCT.md) · [Security](SECURITY.md) · [Apache License 2.0](LICENSE) · [Notice](NOTICE)
