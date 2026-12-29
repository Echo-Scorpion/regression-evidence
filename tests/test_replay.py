import base64
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from regression_evidence import EvidenceError, inspect_packet
from regression_evidence.bundle import replay, seal, write_bundle
from regression_evidence.comparison import history
from regression_evidence.data import canonical, digest
from tests.packets import Inputs, sha, xml
from tests.test_claims import attach, trial


class ReplayTests(unittest.TestCase):
    def test_independent_replay_for_both_formats(self):
        p, w = trial()
        attach(p, w)
        root = Path(__file__).resolve().parents[1]
        for packet in (inspect_packet(root / "examples" / "01-skipped-phone"), p.read()):
            raw = seal(packet)
            self.assertEqual(raw, seal(packet))
            self.assertEqual(packet.details(), replay(raw, expected=digest(raw)).details())
            self.assertEqual(raw, seal(replay(raw)))
            with self.assertRaisesRegex(EvidenceError, "external"):
                replay(raw, expected=sha(b"other"))

    def test_reject_changed_bytes_and_forged_replay_results(self):
        p = Inputs()
        p.add()
        raw = seal(p.read())
        for key, value in (
            ("verifier", "7.8.9"),
            ("decision_sha256", sha(b"stale")),
            ("policy", "anything"),
        ):
            d = json.loads(raw)
            d["payload"][key] = value
            d["sha256"] = digest(canonical(d["payload"]))
            with self.subTest(key=key), self.assertRaises(EvidenceError):
                replay(canonical(d))
        for other in ("unreferenced", "../outside", "result-1.data"):
            d = json.loads(raw)
            d["payload"]["files"][other] = base64.b64encode(xml("<failure/>")).decode()
            raw2 = canonical(d)
            with self.assertRaisesRegex(EvidenceError, "integrity"):
                replay(raw2)
            d["sha256"] = digest(canonical(d["payload"]))
            with self.assertRaises(EvidenceError):
                replay(canonical(d))

    def test_write_once_and_no_new_files_in_packet(self):
        p = Inputs()
        p.add()
        with TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / "source"
            folder.mkdir()
            for name, content in p.contents().items():
                (folder / name).write_bytes(content)
            with self.assertRaises(EvidenceError):
                write_bundle(folder, folder / "new.json")
            self.assertEqual(set(p.contents()), {q.name for q in folder.iterdir()})
            dest = root / "proof.json"
            checksum = write_bundle(folder, dest)
            self.assertEqual(digest(dest.read_bytes()), checksum)
            with self.assertRaises((OSError, EvidenceError)):
                write_bundle(folder, dest)
            self.assertEqual(digest(dest.read_bytes()), checksum)

    def test_changed_in_memory_inputs_cannot_seal_old_answer(self):
        p = Inputs()
        p.add()
        packet = p.read()
        packet.files.contents["result-1.data"] = xml("<failure/>")
        with self.assertRaises(EvidenceError):
            seal(packet)

    def test_history_never_pools_revisions_or_silently_renames(self):
        first = Inputs()
        first.add()
        next_one = Inputs()
        next_one.plan["revision"] = "r3"
        next_one.plan["required"][0]["suite"] = "canvas"
        release = history([first.read(), next_one.read()])
        self.assertEqual(release["current"], "review")
        track = release["tracks"][0]
        self.assertEqual([e["status"] for e in track["entries"]], ["passed", "missing"])
        self.assertTrue(track["entries"][1]["identity_changed"])
        self.assertEqual(track["entries"][1]["history"], [])
        with self.assertRaises(EvidenceError):
            history([first.read()])
