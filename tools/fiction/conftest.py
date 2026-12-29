"""External pytest event collector. No log bodies, local paths, clock, or environment dumps."""
import json
from pathlib import Path
import pytest

events=[]
deselected=[]
selected=[]
errors=[]


def pytest_deselected(items):
    deselected.extend(i.nodeid for i in items)


def pytest_collection_finish(session):
    selected.extend(i.nodeid for i in session.items)


def pytest_collectreport(report):
    if report.failed:
        errors.append("collection")


def pytest_runtest_logreport(report):
    events.append(dict(nodeid=report.nodeid,phase=report.when,status=report.outcome,
                       xfail=hasattr(report,"wasxfail")))


def pytest_sessionfinish(session,exitstatus):
    payload=dict(pytest=pytest.__version__,exit=int(exitstatus),selected=selected,
                 deselected=deselected,errors=errors,events=events)
    Path("pytest-session.json").write_text(json.dumps(payload),encoding="utf-8")
