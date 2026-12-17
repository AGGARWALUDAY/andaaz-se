"""Fabricated protocol fixtures only. These tests measure evaluator behavior."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.stub import Stubber

from evaluation.annotations import Labels
from evaluation.arms import capture_baseline
from evaluation.protocol import file_hash
from evaluation.comparison import baseline_output, rates, score
from test_m0 import fixture_sheet


def prediction():
    return {"title": "Fixture", "steps": [{"instruction": "fixture action", "action_ms": 520,
            "speech_ms": 120, "cue_ms": 400, "cue_description": "fixture cue"}],
            "links": [{"speech_ms": 120, "action_ms": 520}], "ingredients": [], "uncertainties": []}


class ComparisonTests(unittest.TestCase):
    def test_duplicates_abstentions_and_missing_links(self):
        output = prediction()
        output["links"] *= 2
        output["links"].append({"speech_ms": 120, "action_ms": None})
        result = score(output, Labels.model_validate(fixture_sheet()), 0)
        self.assertEqual(rates(result)["link_precision"]["value"], .5)
        self.assertEqual(result["abstentions"], 1)
        self.assertEqual(result["cue_windows_hit"], 1)

    def test_ties_out_of_bounds_and_empty_denominators(self):
        sheet = fixture_sheet()
        sheet["speech"].append(dict(sheet["speech"][0], id="s2"))
        self.assertEqual(score(prediction(), Labels.model_validate(sheet), 0)["correct_links"], 0)
        sheet["links"] = []
        out = prediction()
        out["steps"][0]["action_ms"] = 1010
        counts = score(out, Labels.model_validate(sheet), 1000)
        self.assertIsNone(rates(counts)["link_recall"]["value"])
        self.assertEqual(counts["cue_windows_hit"], 0)

    def test_invalid_response_is_scored(self):
        gold = Labels.model_validate(fixture_sheet())
        for response in ({"stopReason": "max_tokens"}, {"stopReason": "end_turn"},
                         {"stopReason": "end_turn", "output": {"message": {"content": [{"text": "bad"}]}}}):
            counts = score(baseline_output(response), gold, 0)
            self.assertEqual(counts["invalid_outputs"], 1)
            self.assertEqual(rates(counts)["link_recall"]["value"], 0)

    def test_cli_round_trip_and_provenance(self):
        with tempfile.TemporaryDirectory() as folder:
            d = Path(folder)

            def save(name, obj):
                (d / name).write_text(json.dumps(obj))

            def run(*args, ok=True):
                cp = subprocess.run([sys.executable, "-m", "evaluation.comparison", *args],
                                    cwd=d, env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])},
                                    capture_output=True, text=True)
                self.assertEqual(cp.returncode == 0, ok, cp.stderr)

            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=32x32:r=10",
                            "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono", "-t", "1",
                            "-c:v", "mpeg4", "-c:a", "aac", str(d / "fixture.mp4")], check=True)
            save("asr", [{"id":"s-asr", "interval":{"start_ms":100,"end_ms":150}, "text":"fixture utterance"}])
            run("prepare", "fixture.mp4", "asr", "--origin", "fixture", "--split", "development",
                "--model", "fixture-model", "--region", "ap-south-1", "--s3-uri", "s3://fixture/video.mp4",
                "--tolerance-ms", "0", "--out", "pack")
            pack = json.loads((d / "pack").read_bytes())
            sheet = fixture_sheet()
            sheet["source_sha256"] = pack["protocol"]["source_sha256"]
            save("gold", sheet)
            client = boto3.client("bedrock-runtime", region_name="ap-south-1",
                                  aws_access_key_id="fixture", aws_secret_access_key="fixture",
                                  config=Config(retries={"total_max_attempts": 1}))
            response = {"output":{"message":{"role":"assistant","content":[{"text":json.dumps(prediction())}]}},
                        "stopReason":"end_turn","usage":{"inputTokens":3,"outputTokens":2,"totalTokens":5},
                        "metrics":{"latencyMs":1}}
            with Stubber(client) as stub:
                stub.add_response("converse", response, pack["request"])
                a = capture_baseline(pack, client)
                stub.assert_no_pending_responses()
            client.close()
            save("A", a)
            upstream = {"protocol_sha256":pack["protocol_sha256"], "stage":"validated_pre_relook",
                        "pipeline_revision":"fixture", "usage":{"elapsed_ms":None, "model_calls":2,
                        "input_tokens":None,"output_tokens":None}, "prediction": prediction(),
                        "relook_enabled": False, "relook_calls": 0}
            save("upstream", upstream)
            run("no-agent", "pack", "upstream", "--out", "B")
            args = ("compare", "pack", "gold", "A", "B", "upstream")
            run(*args, "--out", "report")
            run(*args, "--out", "repeat")
            self.assertEqual((d / "report").read_bytes(), (d / "repeat").read_bytes())
            report = json.loads((d / "report").read_bytes())
            self.assertEqual(report["origin"], "fixture")
            self.assertEqual(report["arms"]["baseline"]["counts"]["correct_links"], 1)
            run("pool", "report", "--out", "pooled")
            run("pool", "report", "repeat", "--out", "duplicate", ok=False)
            run(*args, "--out", "report", ok=False)
            rubric = {"gold_sha256": file_hash(d / "gold"), "major_steps": {"step1": "fixture action"},
                      "stated_quantities": {"qty1": "fixture supported amount"}}
            save("rubric", rubric)
            for arm in ("A", "B"):
                save(arm+"-review", {"rubric_sha256": file_hash(d / "rubric"),
                     "capture_sha256": file_hash(d / arm), "matched_steps":["step1"],
                     "useful_cue_steps":[0], "recovered_quantity_ids":[],
                     "unsupported_exact_quantities":["fixture unsupported claim"],
                     "unsupported_relative_estimates":[]})
            reviewed_args = (*args, "--rubric", "rubric", "--baseline-review", "A-review",
                             "--no-agent-review", "B-review")
            run(*reviewed_args, "--out", "reviewed")
            run("pool", "reviewed", "--out", "pooled-reviewed")
            human = json.loads((d / "pooled-reviewed").read_bytes())["pooled"]["baseline"]["human"]
            self.assertEqual(human["metrics"]["useful_cue_coverage"]["numerator"], 1)
            self.assertEqual(human["metrics"]["stated_quantity_recall"]["numerator"], 0)
            self.assertEqual(human["counts"]["unsupported_exact_quantities"], 1)
            review = json.loads((d / "A-review").read_bytes())
            save("A-review", dict(review, useful_cue_steps=[7]))
            run(*reviewed_args, "--out", "invalid-cue", ok=False)
            save("A-review", dict(review, capture_sha256="0" * 64))
            run(*reviewed_args, "--out", "stale-review", ok=False)
            altered = json.loads((d / "B").read_bytes())
            altered["prediction"]["links"] = []
            save("B", altered)
            run(*args, "--out", "edited", ok=False)
            for changed in ({"relook_enabled":True}, {"relook_calls":1}, {"protocol_sha256":"0"*64}):
                save("bad-stage", {**upstream, **changed})
                run("no-agent", "pack", "bad-stage", "--out", "bad-arm", ok=False)

class SavedThreeArmReplay(unittest.TestCase):
    def test_reviewed_fixture_matches_saved_report(self):
        folder = Path(__file__).resolve().parents[1] / "evaluation" / "fixtures" / "clear"
        inputs = [folder / f"{name}.json" for name in ("pack", "labels", "baseline", "no-agent", "upstream")]
        command = [sys.executable, "-m", "evaluation.comparison", "compare", *inputs]
        for name in ("events", "relook", "rubric", "baseline-review", "no-agent-review", "relook-review"):
            command.extend([f"--{name}", folder / f"{name}.json"])
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / "report.json"
            subprocess.run([*command, "--out", report], check=True)
            self.assertEqual(json.loads(report.read_bytes()), json.loads((folder / "expected.json").read_bytes()))
