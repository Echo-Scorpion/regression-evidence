# Regression Evidence

Review a regression check against its required test, runner, platform and build. This Python library and CLI read local reports with the standard library. They run no jobs and need no service.

With Python 3.13 or 3.14 and a local wheel, use the following commands.

```console
python -m pip install --no-index --no-deps regression_evidence-0.1.0-py3-none-any.whl
regression-evidence --version
regression-evidence explain path-to-packet
```

The source distribution contains fictional examples and reference answers. Run `python app.py examples/01-skipped-phone` there to see a passing wide view and a skipped phone view. The result is `review`. A valid decision returns exit code zero. Inspect the JSON status to distinguish `complete` from `review`.

The test runner profiles accept specific exports and explicit metadata. Treat every decision as scoped to the supplied plan, results and declarations. The people responsible for the release interpret the underlying claims and decide whether to ship.

This is an early advisory tool. Adoption and review-time savings are unverified. See the [guide and examples](https://github.com/Echo-Scorpion/regression-evidence) for the supported profiles, reproduction steps and limits. Licensed under Apache-2.0.
