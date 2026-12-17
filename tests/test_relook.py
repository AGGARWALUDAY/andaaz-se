import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from boto3 import Session
from strands.models import BedrockModel

from backend.relook import MAX_MODEL_CALLS, run_relook
from evaluation.protocol import read
from evaluation.run_alignment_fixture import run


class ScriptedModel(BedrockModel):
    """Drive the real Strands tool loop with scripted model stream events."""

    def __init__(self, responses):
        super().__init__(model_id="fixture", boto_session=Session(
            region_name="ap-south-1", aws_access_key_id="offline", aws_secret_access_key="offline"))
        self.responses = iter(responses)
        self.turns = []

    async def count_tokens(self, *args, **kwargs):
        return 0

    async def stream(self, messages, *args, **kwargs):
        self.turns.append(json.loads(json.dumps(messages)))
        name, inputs = next(self.responses)
        yield {"messageStart": {"role": "assistant"}}
        if name:
            yield {"contentBlockStart": {"start": {"toolUse": {
                "toolUseId": f"call{len(self.turns)}", "name": name}}}}
            yield {"contentBlockDelta": {"delta": {"toolUse": {"input": json.dumps(inputs)}}}}
        else:
            yield {"contentBlockDelta": {"delta": {"text": "Review submitted."}}}
        yield {"contentBlockStop": {}}
        yield {"messageStop": {"stopReason": "tool_use" if name else "end_turn"}}


INSPECT = ("inspect_frames", {"start_ms": 2400, "end_ms": 2900, "interval_ms": 500})
ABSTAIN = ("submit_review", {"outcome": "abstain"})
END = (None, None)


class ReLookTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        folder = Path(temporary.name) / "fixture"
        run(folder)
        cls.folder = folder
        cls.pack = read(folder / "pack.json")
        cls.events = read(folder / "events.json")
        cls.before = read(folder / "upstream.json")

    async def exercise(self, responses, second_ingredient="carrot"):
        model = ScriptedModel(responses)
        calls = []

        async def inspect(start, end, interval, candidates, limit):
            calls.append((start, end, interval, candidates, limit))
            return [{"frame_id": "dense-1", "timestamp_ms": 2450,
                     "visual_id": "carrot-1", "visible_ingredient": "carrot"},
                    {"frame_id": "dense-2", "timestamp_ms": 2650,
                     "visual_id": "carrot-2", "visible_ingredient": second_ingredient}]

        result = await run_relook(self.pack, self.events, model, inspect)
        return result, model, calls

    async def test_ambiguous_carrot_still_abstains_after_inspection(self):
        result, model, calls = await self.exercise([INSPECT, ABSTAIN, END])
        self.assertEqual(calls, [(2400, 2900, 500, ("carrot-1", "carrot-2"), 2)])
        self.assertIn("dense-2", json.dumps(model.turns[1]))
        self.assertEqual(result["prediction"], self.before["prediction"])
        decision = next(row for row in result["alignment"] if row["speech_id"] == "ambiguous")
        self.assertEqual(decision["match_type"], "uncertain_match")
        review, = result["relook_reviews"]
        self.assertTrue(review["needs_review"])
        self.assertEqual(review["outcome"], "abstained")
        self.assertEqual(review["reason"], "ambiguous_after_inspection")
        self.assertEqual(review["trace"][0]["frame_ids"], ["dense-1", "dense-2"])

    async def test_validator_rejects_unsupported_proposal_and_accepts_distinguishing_evidence(self):
        propose = ("submit_review", {"outcome": "propose", "visual_id": "carrot-1",
                                     "frame_ids": ["dense-1", "dense-2"]})
        unresolved, _, _ = await self.exercise([INSPECT, propose, END])
        self.assertEqual(unresolved["relook_reviews"][0]["reason"], "unsupported_proposal")
        self.assertEqual(unresolved["prediction"], self.before["prediction"])
        resolved, _, _ = await self.exercise([INSPECT, propose, END], second_ingredient="sugar")
        self.assertEqual(resolved["relook_reviews"][0]["outcome"], "resolved")
        self.assertIn({"speech_ms": 2200, "action_ms": 2400}, resolved["prediction"]["links"])

    async def test_window_and_call_budgets(self):
        invalid = ("inspect_frames", {"start_ms": 0, "end_ms": 2900, "interval_ms": 500})
        result, model, calls = await self.exercise([invalid, INSPECT, INSPECT, INSPECT])
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(model.turns), MAX_MODEL_CALLS)
        self.assertEqual(result["prediction"], self.before["prediction"])
        self.assertTrue(result["relook_reviews"][0]["needs_review"])
        self.assertEqual(result["relook_reviews"][0]["reason"], "limit_turns")


    async def test_evaluator_compares_ambiguous_and_clear_evidence(self):
        propose = ("submit_review", {"outcome": "propose", "visual_id": "carrot-1",
                                     "frame_ids": ["dense-1", "dense-2"]})
        for name, responses, second, expected in (
            ("ambiguous", [INSPECT, ABSTAIN, END], "carrot", 0),
            ("clear", [INSPECT, propose, END], "sugar", 1),
        ):
            with self.subTest(case=name):
                result, _, _ = await self.exercise(responses, second_ingredient=second)
                report = self.compare_fixture(name, result)
                self.assertEqual(report["origin"], "fixture")
                self.assertEqual(report["arms"]["no_agent"]["counts"]["correct_links"], 3)
                self.assertEqual(report["arms"]["relook"]["counts"]["correct_links"], 3 + expected)
                self.assertEqual(report["arms"]["relook"]["counts"]["wrong_or_duplicate_links"], 0)
                self.assertEqual(report["relook_gain"]["count_delta"]["correct_links"], expected)
                self.assertEqual(report["relook_gain"]["count_delta"]["abstentions"], -expected)
                self.assertEqual(report["relook_gain"]["outcomes"]["resolved"], expected)
                self.assertEqual(report["relook_gain"]["added_usage"]["model_calls"], 3)

    def compare_fixture(self, name, result):
        folder = self.folder
        # Clear-case gold is authored from the fixture setup, independently of predictions.
        labels = read(folder / "labels.json")
        if name == "clear":
            labels["links"].append({"speech_id": "ambiguous", "action_id": "carrot-1"})
        gold_path = folder / f"{name}-gold.json"
        capture_path = folder / f"{name}-relook.json"
        report_path = folder / f"{name}-report.json"
        gold_path.write_text(json.dumps(labels))
        capture_path.write_text(json.dumps(result))
        base = [sys.executable, "-m", "evaluation.comparison"]
        command = [*base, "compare", str(folder / "pack.json"), str(gold_path), "-",
                   str(folder / "no-agent.json"), str(folder / "upstream.json"),
                   "--relook", str(capture_path), "--events", str(folder / "events.json")]
        subprocess.run([*command, "--out", str(report_path)], check=True)
        subprocess.run([*base, "pool", str(report_path), "--out", str(folder / f"{name}-pool.json")], check=True)
        baseline = folder / f"{name}-baseline.json"
        baseline.write_text(json.dumps({"arm": "baseline", "protocol_sha256": self.pack["protocol_sha256"],
                                        "elapsed_ms": None, "response": {"stopReason": "max_tokens"}}))
        command[6] = str(baseline)
        three_arm = folder / f"{name}-three-arm.json"
        subprocess.run([*command, "--out", str(three_arm)], check=True)
        self.assertEqual(set(read(three_arm)["arms"]), {"baseline", "no_agent", "relook"})
        result["prediction"]["links"] = []
        capture_path.write_text(json.dumps(result))
        rejected = subprocess.run([*command, "--out", str(folder / f"{name}-invalid.json")],
                                  capture_output=True, text=True)
        self.assertNotEqual(rejected.returncode, 0)
        self.assertIn("differs from its recorded resolutions", rejected.stderr)
        return read(report_path)
