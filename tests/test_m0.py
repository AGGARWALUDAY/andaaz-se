import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

import boto3
from pydantic import ValidationError
from strands.hooks import BeforeModelCallEvent, BeforeToolCallEvent
from strands.models import BedrockModel

from evaluation.annotations import Labels


def fixture_sheet():
    return {
        "schema_version": 1, "source_sha256": "0" * 64, "duration_ms": 1000,
        "speech": [{"id": "s1", "description": "fixture utterance",
                    "interval": {"start_ms": 100, "end_ms": 150}}],
        "actions": [{"id": "a1", "description": "fixture action",
                     "interval": {"start_ms": 500, "end_ms": 600},
                     "cue_window": {"start_ms": 300, "end_ms": 450}}],
        "links": [{"speech_id": "s1", "action_id": "a1"}], "limitations": [],
    }


class M0Checks(unittest.TestCase):
    def test_sdk_contracts_without_credentials_or_network(self):
        session = boto3.Session(region_name="ap-south-1", aws_access_key_id="offline",
                                aws_secret_access_key="offline")
        expected = {"bedrock-runtime": {"Converse", "ConverseStream"},
                    "transcribe": {"StartTranscriptionJob", "GetTranscriptionJob"},
                    "s3": {"PutObject", "GetObject", "DeleteObject"}}
        for service, operations in expected.items():
            with closing(session.client(service)) as client:
                self.assertTrue(operations.issubset(client.meta.service_model.operation_names))
        model = BedrockModel(model_id="global.amazon.nova-2-lite-v1:0", boto_session=session)
        self.assertEqual(model.get_config()["model_id"], "global.amazon.nova-2-lite-v1:0")
        self.assertTrue(hasattr(BeforeModelCallEvent, "__dataclass_fields__"))
        self.assertTrue(hasattr(BeforeToolCallEvent, "__dataclass_fields__"))

    def test_delayed_link_and_unmatched_action(self):
        sheet = fixture_sheet()
        sheet["actions"].append({"id": "a2", "description": "second occurrence",
                                 "interval": {"start_ms": 800, "end_ms": 900}})
        self.assertEqual(len(Labels.model_validate(sheet).actions), 2)

    def test_invalid_gold_is_rejected(self):
        edits = [
            lambda sheet: sheet["links"][0].update(action_id="missing"),
            lambda sheet: sheet["links"].append(sheet["links"][0]),
            lambda sheet: sheet["actions"][0]["interval"].update(end_ms=1001),
            lambda sheet: sheet["actions"][0]["cue_window"].update(end_ms=500),
            lambda sheet: sheet["speech"][0]["interval"].update(end_ms=20),
        ]
        for edit in edits:
            sheet = fixture_sheet()
            edit(sheet)
            with self.subTest(sheet=sheet), self.assertRaises(ValidationError):
                Labels.model_validate(sheet)

    def test_annotation_cli_with_synthetic_media(self):
        with tempfile.TemporaryDirectory() as directory:
            media = Path(directory) / "fixture.mp4"
            labels = Path(directory) / "labels.json"
            subprocess.run(
                ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=32x32:r=10",
                 "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono", "-t", "1",
                 "-c:v", "mpeg4", "-c:a", "aac", str(media)], check=True,
            )
            def run(operation):
                return subprocess.run([sys.executable, "-m", "evaluation.annotations", operation,
                                       str(media), str(labels)], capture_output=True, text=True)

            self.assertEqual(run("prepare").returncode, 0)
            self.assertEqual(run("edit").returncode, 0)
            self.assertNotEqual(run("prepare").returncode, 0)
            self.assertNotEqual(run("check").returncode, 0)
            sheet = json.loads(labels.read_text())
            self.assertEqual(sheet["duration_ms"], 1000)
            for field in ("speech", "actions", "links"):
                sheet[field] = fixture_sheet()[field]
            labels.write_text(json.dumps(sheet))
            self.assertEqual(run("check").returncode, 0)
            sheet["limitations"] = ["</script><p>literal reviewer text</p>"]
            labels.write_text(json.dumps(sheet))
            editor = run("edit")
            self.assertEqual(editor.returncode, 0)
            rendered = max(Path(directory).glob("review-*.html"), key=lambda p: p.stat().st_mtime_ns).read_text()
            self.assertNotIn(sheet["limitations"][0], rendered)
            self.assertIn(r"\u003c/script>", rendered)
            sheet["source_sha256"] = "0" * 64
            labels.write_text(json.dumps(sheet))
            self.assertNotEqual(run("check").returncode, 0)
            self.assertNotEqual(run("edit").returncode, 0)
