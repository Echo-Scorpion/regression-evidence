# Release evidence packets

The reviewer needs three answers. Did the intended test execute? Did all its recorded attempts pass cleanly? Which precise behavioral outcome did the checks support? A complete packet answers the declared questions within its scope. It does not grant permission to ship.

Use the [corrected example](../demo/fixed/) as a complete specimen. Compare its [plan](../demo/fixed/plan.json), [manifest](../demo/fixed/manifest.json), [phone report](../demo/fixed/phone.json) and [behavioral observation](../demo/fixed/phone-view.json). All names and test data are fictional.

## 1. Declare the matrix independently

Before collecting any results, an owner approves a plan. Store the SHA-256 of its exact bytes independently of the packet. Preserve whitespace and line endings. `check DIRECTORY --expect-plan SHA256` rejects a different plan. A digest included only in the same packet is a consistency check. A party able to change every file can replace it.

A version 2 manifest names a separate plan file. Its schema is deliberately small.

| Plan field | Meaning |
| --- | --- |
| `revision` | Exact tested checkout identity. Use a full commit identifier in a connected project. The examples use local revision labels |
| `build` | Lowercase 64-character SHA-256 of the tested artifact bytes |
| `test_sha256` | SHA-256 identifying the unchanged test definitions. The lab hashes a canonical map of relative filenames to source digests |
| `run` and `generation` | Workflow identity and positive execution number. A rerun gets a new generation. Test attempts are numbered within that execution |
| `slots` | Nonempty array of expected jobs. Each declares a unique `slot` ID, `runner`, `variant`, `shard`, `environment` and [versioned profile](profiles.md) |
| `required` | Nonempty ordered array of exact requirements with `case`, `slot`, `suite`, `classname`, `name` and optionally `claim` |
| `aliases` | Optional array of scoped, versioned renames |

Names are nonblank strings without control characters. Matching is case-sensitive without trimming, fuzzy comparison or Unicode normalization. The slot supplies the runner and variant. A release plan requires unique case/variant pairs and unique complete test identities. Each slot needs a requirement. Represent independent parameter cases with distinct IDs or variants. The profile must preserve the parameter that matters.

The one-based `shard` is `index/total`. Include every partition for each runner/variant pair. Use `1/1` for an unsharded job. Missing partitions and disagreeing totals keep the plan under review. An entirely omitted variant cannot be inferred from results. Have a reviewer independently check the required matrix.

### Explicit renames

The following alias translates a reported old suite to its required name in the slot called `phone`.

```json
{
  "version": "rename-2",
  "slot": "phone",
  "from": {"suite": "canvas", "classname": "Sheet", "name": "trace"},
  "to": {"suite": "drawing", "classname": "Sheet", "name": "trace"}
}
```

Place it in the plan's `aliases` array. It is scoped by plan digest, revision, run and slot. Source and target share the same runner and variant. Wildcards, chains, multiple mappings to the same target and aliases that displace another required identity are unsupported. Both names appearing in the same review make that identity ambiguous, even across different attempts. Retain the original file and mapping version in the explanation. Without an alias the old suite remains a different identity.

## 2. Collect observations outside the reader

Write ordinary files in one local directory. Each input is read once and only referenced files are captured. A manifest includes `version` equal to 2, a local `plan` filename, `plan_sha256` and an array of observed `runs`. Optional fields are an `artifact` filename and `witnesses`, an array of objects with `file` and `sha256`.

In each run record the observed slot fields, revision, build, run ID, generation and plan digest. Include the actual report `file`, its `sha256` and these two declarations.

| Declaration | Interpretation |
| --- | --- |
| `state: finished` | The job ran to completion. Individual checks may still fail |
| `state: listed`, `filtered` or `skipped` | The whole declared job supplied explicit nonexecution evidence. A contradictory pass or failure is incomplete. For partial selection use a finished job with per-test selection records |
| `state: interrupted`, `cancelled` or `cached` | Review the job. Its output cannot certify a fresh clean execution |
| `history: single` | Collector asserts exactly one attempt, with no suppressed retry or expected-failure conversion. Required for the small XML profile |
| `history: full` | Profile retains prior attempts or can explicitly detect lost history |
| `history: final-only` or `unknown` | Insufficient history. Never assume the final pass was clean |

The job producer should observe its own checkout and tested binary. Do not copy desired values into the observed run without checking them. Record a separate run for each slot. An absent delivery belongs outside the array. A declared but unreadable file is an input error. Reusing a report's bytes in different slots is conservatively flagged even when a limited exporter emitted identical output. Prefer a format with distinct, auditable job metadata.

If `artifact` is present the reader hashes the supplied bytes. Otherwise the report explicitly labels the digest as reported only. Use the separate `artifact` command for a large binary. Controlled three-build proofs require matching artifact bytes inside all three packets.

JSON files are UTF-8. Duplicate fields, unrecognized fields in the local schemas, booleans in place of integers and non-finite numbers are invalid. Native formats may include additional exporter metadata. References are flat local filenames, never URLs, links, absolute paths, nested paths or commands. The reader also rejects URL schemes, device paths and explicit network-share names at its command boundary. Choose a trusted local volume and stage finalized files before inspection. Filesystem mount configuration and concurrent external changes remain the caller's responsibility. The limits are 1,024 referenced files, 32 MiB per file and 96 MiB total.

## 3. Bind behavioral evidence

An optional `claim` describes the test's `kind`, `scenario`, `subject`, expected disposition `expect` and an ordered, nonempty array of unique `checkpoints`. An external domain test evaluates the behavior. The reader never implements inventory, pricing, serialization or client compatibility logic.

Supply one witness per declared claim. A witness has `version` 1, the run's `revision`, `build`, `run`, `generation`, `slot`, `variant`, `case`, `plan_sha256`, `report_sha256`, positive `attempt` and exact report `locator`. It repeats `kind`, `scenario` and `subject` and supplies the observed `disposition`. Each ordered checkpoint has an `id`, a `status` and a structured `evidence` object. Only a single matching passing checkpoint with nonempty evidence qualifies. Failed, incomplete, skipped, duplicated, out-of-order, extra or absent observations hold the claim.

The reader verifies the binding to the final observed attempt and report bytes. It does not interpret or independently validate the domain facts inside `evidence`. A claim can be missing, ambiguous, blocked by the execution result, unbound, incomplete, out of order, different from the expectation or supported. For controlled negative tests a failure must occur at the stated checkpoint after all preceding controls in the required order. An unrelated crash cannot establish detection.

| External owner | Included exercise | What the verifier associates |
| --- | --- | --- |
| Replay and interface tests | [Delayed response](../demo/fixed/phone-view.json) | Both viewport jobs observe the correct intermediate state as well as the settled screen |
| Compatibility | [Strict old reader](../demo/fixed/clients-strict.json) and [new reader](../demo/fixed/clients-reverse.json) | The old reader rejects the changed payload. The reverse direction accepts the control. A passing detection is evidence of a break |
| Recovery | [Lost reply and restart](../demo/fixed/service-recovery.json) | The independently read durable effect occurs once |
| Benchmark maintainer | [Eligibility](../demo/fixed/service-eligibility.json) | Both inputs and the literal output control were checked. Eligibility establishes no speed advantage |

## 4. Investigate and replay

The verdict requires every check to pass, every requested claim to be supported and no inventory or producer findings. Mismatched generations, profiles, partitions, platforms, digests or reports never silently replace one another. Only exact target observations enter the attempt history. An earlier failure or skip followed by success is retried. Gaps are incomplete. The [small XML profile](../SPEC.md) retains its original, narrower semantics.

Seal the first review before investigating a late delivery. The bundle includes referenced bytes encoded in base64, the verifier and policy versions and the digest of the full decision, including the reviewed plan and input hashes. Replay checks the optional externally held checksum, rejects extra entries, re-parses the bytes and compares the new decision. Use the original reader version and the same trusted extensions. The checksum is not a digital signature. No job is restarted during replay.

For the [duplicate delivery](../demo/disrupted/), retain both wide uploads and recover a phone report tied to the intended build. If the job needs rerunning, create a new generation and review that complete packet. Preserve both snapshots for comparison. The disrupted example deliberately changes a build label and delivery records. It is a delivery fault simulation, separate from the actual broken executable in [the first build](../demo/broken/).

## Optional integration boundary

A CI collector can retain per-shard artifacts and a protected plan even on failure. Let a separate release consumer interpret the JSON decision and domain dispositions. Keep existing dashboards and compare findings before considering enforcement. Reverting an integration means stopping its collector and keeping the old artifacts and reader available. This repository’s workflow tests the reader with saved examples. It does not collect reports from other projects or approve production releases.
