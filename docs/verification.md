# Verification and packaging

## Check the reader

From the source root, use Python 3.13 or 3.14. No third-party packages, browsers or runner installations are required to replay the saved evidence.

```console
python verify.py
python verify.py --show 01-skipped-phone
python verify.py --run python app.py
python -m unittest discover
python -m tools.walkthrough --check
```

The first two commands check file structure and print a reference answer. The third runs the CLI on fresh copies of all 13 XML examples. It checks JSON types, fields and array order and verifies that the input bytes remain unchanged. Unit tests exercise the runner profiles, malformed data, duplicate and stale reports, domains, replay and packaging. The walkthrough check compares the saved HTML with a fresh render.

Run `python -m tools.ci` for the current interpreter’s checks, including the three-build comparison. The [GitHub workflow](https://github.com/Echo-Scorpion/regression-evidence/actions/workflows/ci.yml) runs only on a public repository. It uses a single Ubuntu job to check both supported Python versions sequentially, replay the captures and test the distributions. It does not rerun the external runners, publish packages or make release decisions.

## Build and test the distributions

Use an activated virtual environment with pip. The [lock file](../ci/build-requirements.txt) pins the build backend and its universal wheel hash. Install it once from PyPI or add `--no-index --find-links WHEEL_DIRECTORY` with a trusted local copy. No other build dependency is needed.

```console
python -m pip install --require-hashes --only-binary=:all: --no-deps -r ci/build-requirements.txt
python -m tools.ci --matrix --package --output work/verified
```

Both Python 3.13 and 3.14 must be discoverable through versioned executables on PATH or the Windows `py` launcher. Each needs `venv` and pip. Use a new output directory. Omit `--output work/verified` to discard the build after checking it. For a wheel alone on one interpreter, run `python -m pip wheel --no-build-isolation --no-deps --no-index --wheel-dir work/wheels .` after installing the backend.

The package check stages only the files listed in [MANIFEST.in](../MANIFEST.in), validates the source archive, verifies the wheel’s exact code and legal files, then rebuilds a byte-identical wheel from the source archive in the same environment. It repeats source checks from the unpacked archive. Each interpreter installs the rebuilt wheel without network access, runs [a consumer](../tools/installed_consumer.py) outside the checkout and checks all 13 examples. The second interpreter replays the first one’s sealed bundle. Retained builds include both distributions and `SHA256SUMS`.

To install that verified wheel in a fresh environment, run these commands from the same root.

```console
python -m pip install --no-index --no-deps work/verified/regression_evidence-0.1.0-py3-none-any.whl
regression-evidence --version
regression-evidence explain examples/01-skipped-phone --format brief
```

## Why each control has that answer

| Evidence | Reason for the expectation |
| --- | --- |
| [Original oracle](../expected/) and [independent patterns](../tests/test_oracle.py) | The trusted answers predate the reader. The additional patterns supply explicit outcome labels, including reordered events and changed fields. A runner, suite, class, variant or name change prevents a match |
| [Finite histories and changed claims](../tests/test_invariants.py) | All 363 nonempty histories of at most five attempts must satisfy the clean-pass predicate in either order. Each of 90 singly changed, rehashed claim records must hold even while the associated test stays green |
| [Paired pytest exports](../tests/test_xml_control.py) | The same unexpected success has no special mark in the XML row. The event observer must keep the uncertainty visible |
| [Inventory and aliases](../tests/test_release.py) | Job and test identity are independent. A current result from the wrong shard, run, generation, environment or profile cannot close a required slot. An alias must be explicitly scoped and reviewed |
| [Boundary tests](../tests/test_boundaries.py) | A missing declared partition, conflicting alias, malformed XML or raw error invalidates the apparent green result. Only explicit nonexecution evidence proves that a job did not run |
| [Real sharded controls](../tests/test_shards.py) | The two required titles are identical but belong to different suites and partitions. Delivering one twice is insufficient. A late correction must leave the original sealed decision reproducible |
| [Real captures](../tests/test_captures.py) and [reduced CTRF controls](../tests/test_ctrf.py) | A filter can exclude the intended parameter, a retry can conceal an earlier failure and a detection test can pass on a raw failure |
| [Witness tests](../tests/test_claims.py) | A different subject, scenario, attempt, source digest, generation, location or checkpoint order cannot substantiate the required claim |
| [Proof controls](../tests/test_proof.py) | Only the same specific failure before and after a correction, with all other checks clean, supports the controlled comparison |
| [Replay](../tests/test_replay.py) and [local inputs](../tests/test_data.py) | Corrupt bytes, an extra entry, a different decision or the wrong external digest fail verification. Nonlocal paths and links are outside the packet profile |
| [Node](../tests/test_node.py) | A nested same-name control never fills the required suite. Green events for skipped or to-do checks remain non-clean |

## Regenerate the captures

The [source and provenance notes](../THIRD_PARTY.md) distinguish recorded outputs from synthetic cases. A separate run of the four native runners reproduced the 78 normalized files below byte for byte, including the derived packets. The inputs are fictional. These checks establish reproducibility for these particular cases. They do not measure adoption, reviewer effort or production performance.

| Producer | Saved files | Expected observation |
| --- | --- | --- |
| `tools.capture` | 51 files across [broken](../demo/broken/), [fixed](../demo/fixed/), [relapse](../demo/relapse/) and [disrupted](../demo/disrupted/) | A phone-only failure at the delayed reply, a correction and the same failure again. The separate delivery simulation duplicates the wide report and substitutes an older build label |
| `tools.controls` | [8 selected runner exports](../tests/fixtures/native/) | pytest deselection and retry, Playwright skip, retry, expected failure, filter and listing, Vitest filter |
| `tools.xml_control` | [2 views of one pytest session](../tests/fixtures/paired/) | An unexpected success looks clean in XML. The hook retains its expected-failure flag |
| `tools.shards` | [5 files](../demo/shards/) | Two Playwright partitions each supply the correct same-title test |
| `tools.node_controls` | [12 files](../demo/node/) | The required shipment test passes, goes missing under a filter, then fails against a deliberately faulty function |

For a fresh capture, use a separate trusted installation matching the original environment. It used Python 3.14.0, pytest 9.0.2, Node 25.2.1, Playwright 1.58.2 with its matching Chromium, and Vitest 4.0.18. The producer finds the JavaScript packages through an explicit `NODE_PATH` or project-local `node_modules`. Only Node 25.2.1 and Python are needed for the Node example. Keep the original profiles when replaying old evidence.

These commands **execute the included fictional application and tests** in disposable directories. Choose unused output paths. Each producer refuses to overwrite its outputs.

```console
python -m tools.capture work/repeat
python -m tools.controls work/native-repeat
python -m tools.xml_control work/xml-repeat
python -m tools.shards work/shards-repeat
python -m tools.node_controls work/node-repeat
python app.py prove work/repeat/broken work/repeat/fixed work/repeat/relapse --case VIEW-7 --variant phone --checkpoint "late response" --defect stale-visible
python app.py explain work/node-repeat/filter --format brief
```

Expect `demonstrated` from the comparison and `missing` for the filtered shipment check. Compare the new files with the directories in the table, preserving their exact bytes. The lab assembles the job plan before execution, isolates pytest’s collection root, and records selected fields with hashes. A failed or unavailable fresh execution is separate from a successful replay.

For the optional visual check, run `node tools/report_qa.cjs --screenshots` with Playwright and Chromium installed. It checks the local pages, keyboard controls and links at widths of 360 and 1280 pixels. The README shows the desktop walkthrough from `work/screenshots/index-1280.png`. Review new captures and remove sensitive metadata before sharing.
