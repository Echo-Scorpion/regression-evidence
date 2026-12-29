"""An intentionally tiny fictional packaged service, used only by the test producers."""
import json
from pathlib import Path


class Ledger:
    def __init__(self, path):
        self.path=Path(path)
        self.data=json.loads(self.path.read_bytes()) if self.path.exists() else {"revision":8,"qty":0,"ids":[]}

    def post(self,key,qty,*,lose_ack=False):
        if key not in self.data["ids"]:
            self.data["ids"].append(key)
            self.data["revision"]+=1
            self.data["qty"]+=qty
            self.path.write_text(json.dumps(self.data),encoding="utf-8")
        if lose_ack:
            raise ConnectionError("lost acknowledgement")
        return self.data["revision"],self.data["qty"]


def batch(changes):
    return sum(q for _,q in changes),len(changes)
