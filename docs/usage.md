# Reviewing an evidence packet

Run these examples from the source root with Python 3.13 or 3.14. Replace `python app.py` with `regression-evidence` after installing the local wheel. The CLI works on local data only. It never invokes the runner, fetches a build or imports a reporter named by the input.

## Decide what needs attention

```console
python app.py examples/01-skipped-phone
python app.py explain examples/05-retry-pass --format brief
python app.py explain examples/05-retry-pass
python app.py explain demo/disrupted --format json
python app.py explain demo/fixed --format html
```

The first command prints the [original contract](../SPEC.md). The brief review identifies the decisive file in one line per check. In the retry example it names `run-2.xml`, the first non-pass, even though `run-1.xml` is a later success. For duplicates, it lists the files and how many records share each repeated attempt number. Stale rows show the observed revision and a short identifier for a different build. A missing match has no source file. Detailed text shows the exact identities and every attempt. JSON adds the underlying plan, excluded observations and full file digests. HTML provides a self-contained, script-free report. To save it without shell-specific encoding choices, run the Python snippet below in a directory where `review.html` does not exist.

```python
from regression_evidence import inspect_packet
from regression_evidence.report import html_report

packet = inspect_packet("demo/disrupted")
assert packet.review.status == "review"
assert {c.status for c in packet.review.checks} == {"passed", "ambiguous", "stale"}
with open("review.html", "x", encoding="utf-8") as output:
    output.write(html_report(packet))
```

Check the planned slot, source locator, excluded rows and expected claim for each hold. A name from another suite appears as a clue only. A missing input row leaves execution unknown. A recorded skip does not tell you whether part of the test body ran. A producer that explicitly records deselection can establish nonexecution for that run.

| Decision | Evidence | Action |
| --- | --- | --- |
| `passed` | Every admitted attempt passed | Check the packet findings and behavioral claim before relying on it |
| `failed` | Final failure or error | Inspect the indicated attempt |
| `skipped` | Final skip | Check why the test was skipped |
| `retried` | Final pass after a failure or skip | Review earlier attempts and the first non-pass |
| `missing` | No exact current or stale row in scope | Check selection, identity, shard and delivery |
| `stale` | Only other builds or revisions matched | Collect the intended target |
| `ambiguous` | Duplicate identity at an attempt | Compare the original deliveries and preserve both |
| `not-run` | Explicit nonexecution record in a release packet | Run the required check externally |
| `incomplete` | Lost history, conflicts or insufficient evidence | Recover the original evidence or perform a new run |

Every valid decision returns exit code 0, including `review`. A structural or command error returns nonzero with a diagnostic on stderr. An external CI policy may separately decide which statuses need manual review. Keep the reader advisory during evaluation.

## Reproduce a decision

```console
python app.py seal demo/disrupted evidence-bundle.json
python app.py replay evidence-bundle.json
python app.py artifact demo/fixed demo/broken/sample.zip
python app.py history demo/broken demo/fixed demo/disrupted
```

Use a new file outside the input directory for sealing. It contains every referenced byte, including any supplied binary and raw reports. Protect it like the source packet. No archive entries are extracted during replay. Store the printed SHA-256 in an independent, trusted location. Supply that value via `replay FILE --expect SHA256` when checking a recipient's copy. Use `--expect-plan SHA256` on `check`, `explain`, `artifact`, `seal` or `replay` to require a previously approved version 2 plan digest.

The artifact command compares a separately supplied local binary with the target digest and returns `mismatch` in this example. It streams the file without executing it. The packet's decision is reported separately. Integrity checks detect changes relative to the digests you retain. They cannot authenticate the producer.

`history` accepts directories from oldest to newest. A case and variant identify a track. Entries preserve each identity, revision, outcome, attempt history, notes and claim status. A changed identity is flagged. A requirement absent from a later plan is `not-required`. The final packet owns the current decision. No results are carried forward. The [controlled comparison](../README.md#inspect-a-realistic-release) also requires a specific failed checkpoint and an unchanged test plan across distinct builds.

## Call the pure evaluator

```python
from regression_evidence import Identity, Observation, Policy, Requirement, evaluate

key = Identity("browser", "phone", "drawing", "Sheet", "fresh")
matrix = [Requirement("VIEW-7", key)]
reports = [
    Observation(key, "r9", 2, "passed", "second.xml", "row 1", build="build-9"),
    Observation(key, "r9", 1, "failed", "first.xml", "row 1", build="build-9"),
]
review = evaluate(matrix, reports, target="r9", build="build-9",
                  policy=Policy(require_contiguous=True))
assert review.status == "review"
assert review.checks[0].status == "retried"
assert review.checks[0].history == ("failed", "passed")
```

These immutable values contain no paths to be opened or commands to run. The caller owns their provenance. A revision-only comparison requires observations without build IDs. If matching results specify a build, supply the target `build`. If they identify a job, supply the planned `slot` on the requirement. Omitting either scope in that situation raises `EvidenceError`. Two attempts on different binaries or in different jobs cannot form a clean history together.

The default policy follows the original XML examples. Set `require_contiguous=True` to hold gaps or `review_repeats=True` to require review even for repeated passes. Packet version 2 always requires contiguous attempts. Use `inspect_packet` for the build, inventory, aliases, digests and claims described in the [packet guide](release-packets.md).

## Add a trusted profile

Use a deliberately small producer format as a starting point. An adapter receives the bytes and source context. It returns observations in the producer's original order. The evaluator owns the target, joins and verdict. Version a new profile whenever the supported shape or its interpretation changes.

```python
from regression_evidence import EvidenceError, inspect_packet
from regression_evidence.adapters import Extraction, Profile, Row, Source

def read_meter(raw: bytes, source: Source) -> Extraction:
    if raw not in (b"ok", b"bad"):
        raise EvidenceError("Unknown meter outcome")
    status = "passed" if raw == b"ok" else "failed"
    return Extraction((Row("meter", "reading", "current", status, "line 1"),))

profiles = {"meter-1": Profile("meter", read_meter)}
# A trusted caller with a matching packet would use the following function.
def read_packet(path):
    return inspect_packet(path, adapters=profiles)
```

Supply the same trusted profiles to the bundle functions when sealing and replaying custom formats. Built-in profile names cannot be replaced. An adapter can attach warnings to an extraction. Every warning holds the packet for review. Test missing, wrong-platform, repeated, interrupted and ambiguous cases before relying on any new profile. The [Node example](node-profile.md) includes its collector and captured controls.
