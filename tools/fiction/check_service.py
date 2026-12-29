"""Run by the external producer in an isolated fixture directory only."""
import json
import os
from pathlib import Path
import pytest

from inventory import Ledger,batch


def report(name,disposition,points):
    data={"disposition":disposition,"checkpoints":[
        {"id":k,"status":"passed","evidence":v} for k,v in points.items()]}
    Path(name+".json").write_text(json.dumps(data),encoding="utf-8")


def test_recover():
    store=Path("ledger.json")
    server=Ledger(store)
    with pytest.raises(ConnectionError):
        server.post("command-A",3,lose_ack=True)
    committed=json.loads(store.read_bytes())
    assert committed=={"ids":["command-A"],"qty":3,"revision":9}
    restarted=Ledger(store)
    reply=restarted.post("command-A",3)
    assert reply==(9,3)
    after=json.loads(store.read_bytes())
    assert after==committed
    report("recovery","applied-once",{
        "reply lost after commit":committed,"restart and retry":{"revision":reply[0],"quantity":reply[1]},
        "one durable effect":after})


def test_workload():
    left=[("P",1),("Q",2),("R",4)]
    right=list(left)
    assert left==right
    # Compare to an independent literal control before declaring a timing eligible.
    reference=(7,3)
    assert batch(left)==reference
    assert batch(right)==reference
    report("eligibility","eligible-to-measure",{
        "same workload":{"left":left,"right":right},
        "known control":{"quantity":7,"rows":3},
        "candidate output":{"quantity":batch(right)[0],"rows":batch(right)[1]}})


@pytest.mark.parametrize("width",[390,1024],ids=["phone","wide"])
def test_parameter(width):
    if width==390:
        pytest.skip("unavailable")
    assert width==1024


@pytest.mark.xfail(reason="expected mismatch")
def test_expected():
    assert 0==1


@pytest.mark.xfail(reason="unexpected success")
def test_unexpected_success():
    assert 1==1


def test_deliberate_retry():
    if os.environ.get("RETRY_TRIAL")=="first":
        assert False,"first trial"
    assert True
