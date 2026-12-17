import copy
import tempfile
import unittest
from pathlib import Path

from backend.no_agent import build_snapshot
from evaluation.protocol import read
from evaluation.run_alignment_fixture import run


class NoAgentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.artifacts = Path(folder.name) / "fixture"
        cls.report = run(cls.artifacts)
        cls.pack = read(cls.artifacts / "pack.json")
        cls.events = read(cls.artifacts / "events.json")
        cls.snapshot = read(cls.artifacts / "upstream.json")

    def test_snapshot_scores_only_supported_links(self):
        self.assertEqual(self.report["origin"], "fixture")
        self.assertEqual(self.report["counts"]["correct_links"], 3)
        self.assertEqual(self.report["counts"]["abstentions"], 1)
        self.assertEqual(self.report["counts"]["wrong_or_duplicate_links"], 0)
        self.assertEqual(self.snapshot, build_snapshot(self.pack, self.events))
        self.assertEqual(self.snapshot["usage"]["model_calls"], 0)
        decisions = {row["speech_id"]: row for row in self.snapshot["alignment"] if row["speech_id"]}
        self.assertEqual(decisions["delayed"]["match_type"], "instruction_before_action")
        self.assertEqual(decisions["second"]["visual_id"], "milk-2")
        self.assertEqual(decisions["retrospective"]["match_type"], "action_before_instruction")
        self.assertIsNone(decisions["negated"]["visual_id"])
        self.assertEqual(len(decisions["ambiguous"]["candidates"]), 2)
        self.assertTrue(all(i["quantity_status"] == "unspecified"
                            for i in self.snapshot["prediction"]["ingredients"]))
        sugar = next(step for step in self.snapshot["prediction"]["steps"] if step["action_ms"] == 3800)
        self.assertIsNone(sugar["cue_ms"])

    def test_preserves_multiple_utterances_and_rejects_late_cue(self):
        events = copy.deepcopy(self.events)
        events["speech"].append(dict(events["speech"][0], id="another-observation"))
        events["visual"][0]["cue_frame_id"] = events["visual"][0]["frame_id"]
        snapshot = build_snapshot(self.pack, events)
        decisions = [row for row in snapshot["alignment"] if row["visual_id"] == "milk-1"]
        self.assertEqual({r["speech_id"] for r in decisions}, {"another-observation", "delayed"})
        step = next(step for step in snapshot["prediction"]["steps"] if step["action_ms"] == 600)
        self.assertIsNone(step["cue_ms"])

    def test_rejects_broken_source_evidence(self):
        for collection, field, value in (
            ("speech", "quote", "unsupported quote"),
            ("visual", "frame_id", "missing"),
            ("visual", "cue_frame_id", "missing"),
            ("frames", "timestamp_ms", 5001),
        ):
            with self.subTest(field=field):
                events = copy.deepcopy(self.events)
                events[collection][0][field] = value
                with self.assertRaises(ValueError):
                    build_snapshot(self.pack, events)
        with self.assertRaises(ValueError):
            build_snapshot(self.pack, dict(self.events, protocol_sha256="0" * 64))
