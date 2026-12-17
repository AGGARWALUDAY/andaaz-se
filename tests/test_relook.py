import json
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
