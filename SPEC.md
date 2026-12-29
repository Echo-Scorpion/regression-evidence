# Regression evidence across test runners

A release reviewer needs to know exactly which required tests ran on a given revision. The same name at another width, under another runner or in a different suite cannot satisfy the requirement.

## Manifest and reports

Read `manifest.json`. It supplies the target `revision`, an ordered nonempty `required` list and zero or more `runs`. Each requirement has a case ID and a full result identity. The pair `case` and `variant` is unique in these examples.

- The run contributes `runner` and `variant`. It also identifies the actual revision, positive integer `attempt` and a local XML `file`. The file order carries no timing information.
- A report has one `testsuite` root or a `testsuites` wrapper containing direct suites. Each test is a direct `testcase` child of its suite. Take `suite` from the enclosing suite’s `name`, then `classname` and `name` from the test case.
- Match `(runner, variant, suite, classname, name)` exactly. A label match alone is insufficient. Never substitute suite-level counts, guess a renamed test or reuse a passing result from another revision.
- For a case with a `failure` or `error` child, record `failed`. Otherwise a `skipped` child gives `skipped`. Otherwise record `passed`. The input is a deliberately small report profile. Unknown shapes or a named but unreadable file are input errors. Process only the local data files in the supplied folder.

## Join and classify

For each required entry in input order, keep only exact identity matches.

1. No matching identity in any run gives `missing`. An identity found only on other revisions gives `stale`.
2. On the target revision, two results with the same identity and attempt give `ambiguous`, even if both pass. This includes duplicates inside one file.
3. For these three statuses return an empty `history`. Otherwise ignore stale results, sort current attempts by number, and use the complete ascending list of outcome strings as `history`.
4. A final failed or skipped attempt keeps that status. A final pass after any earlier failure or skip gives `retried`. A history of only passes gives `passed`.

Return `checks` in requirement order. Each object has `case`, `variant`, `status` and `history`. Top-level `status` is `complete` only if all requirements are `passed`. Otherwise use `review`. This is a conservative evidence policy, separate from any release approval.

## Worked review

[The first manifest](examples/01-skipped-phone/manifest.json) requires the drawing test at wide and phone sizes. The wide run passes while the phone run is skipped. Keep both entries and return review. [The retry example](examples/05-retry-pass/manifest.json) lists attempt 2 first. Reorder it by attempt and retain both failure and success. A stale result cannot erase a current skip.

## Extend carefully

Keep parser, identity mapping and release policy independent. A human-facing report should point back to exact filenames, suite and attempt, and list missing evidence separately. Offer it as a separate command so the JSON contract stays stable. This profile covers selected JUnit-style exports. Compare representative reports from each intended runner before claiming general compatibility.

## CLI and acceptance checks

The command `python app.py` takes one directory argument, which may be an absolute path containing spaces. Read only that packet’s input files. The directory name is arbitrary. Preserve its contents and send exactly one UTF-8 JSON object to stdout. Send ordinary diagnostics to stderr. Return zero for every specified outcome, including review findings, failures within a simulated system and modeled invalid inputs. Use a nonzero status with a clear message for structural or runtime errors outside the profile.

From the library root, `python verify.py --run python app.py` runs the implementation on fresh copies of all 13 inputs. The checker compares key presence, JSON types, values and array order. Object key order and whitespace do not matter. Each tiny example has a 30-second timeout. `python verify.py` by itself checks readability only. The [verification guide](docs/verification.md) lists the commands.

A separate test should cover this change. Reverse the manifest order of the runs and verify identical output. Add a pass on the wrong runner with an otherwise identical name and ensure the original check remains missing.
