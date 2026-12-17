import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from backend.aws_adapter import AWSAdapter
from backend.local_api import Jobs
from evaluation.protocol import read


class AWSAdapterTests(unittest.TestCase):
    def test_worker_runs_mocked_services_and_reuses_captures(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "input.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=48x48:r=10",
                            "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono", "-t", "1",
                            "-c:v", "mpeg4", "-c:a", "aac", str(source)], check=True)
            s3, transcribe, bedrock = Mock(), Mock(), Mock()
            s3.get_object.return_value = {"Body": io.BytesIO(json.dumps({"results": {"items": [
                {"type": "pronunciation", "start_time": "0", "end_time": "0.1",
                 "alternatives": [{"content": "milk"}]},
            ]}}).encode())}
            completed = {"TranscriptionJobStatus": "COMPLETED", "Media": {}}
            transcribe.start_transcription_job.side_effect = (
                lambda **kwargs: completed.update(Media=kwargs["Media"]))
            transcribe.get_transcription_job.return_value = {"TranscriptionJob": completed}

            def converse(**kwargs):
                content = kwargs["messages"][0]["content"]
                rows = ([{"id": "utterance", "segment_id": "s1", "quote": "milk",
                          "interval": {"start_ms": 0, "end_ms": 100}, "action": "add", "ingredient": "milk"}]
                        if len(content) == 2 else
                        [{"id": "addition", "frame_id": "frame-001", "description": "Add milk",
                          "interval": {"start_ms": 0, "end_ms": 0}, "action": "add", "ingredient": "milk"}])
                return {"stopReason": "end_turn", "output": {"message": {"content": [{"text": json.dumps(rows)}]}},
                        "usage": {"inputTokens": 10, "outputTokens": 5}}

            bedrock.converse.side_effect = converse
            adapter = AWSAdapter(s3, transcribe, bedrock, "bucket", "private", "ap-south-1",
                                 "approved-profile", 2, poll_seconds=0)
            jobs = Jobs(root / "jobs", adapter)
            with source.open("rb") as stream:
                job = jobs.create("upload", stream, source.stat().st_size)
            jobs.pool.shutdown()
            self.assertEqual(jobs.get(job)["status"], "ready")
            folder = jobs.root / job
            snapshot = read(folder / "upstream.json")
            self.assertEqual(snapshot["prediction"]["links"], [{"speech_ms": 0, "action_ms": 0}])
            self.assertEqual(snapshot["usage"]["model_calls"], 2)
            self.assertEqual(bedrock.converse.call_count, 2)
            self.assertLessEqual(len(read(folder / "events.json")["frames"]), 5)
            jobs.process(job, "upload")
            self.assertEqual(jobs.get(job)["status"], "ready")
            self.assertEqual(bedrock.converse.call_count, 2)
            s3.put_object.assert_called_once()
            transcribe.start_transcription_job.assert_called_once()
            self.assertEqual(transcribe.start_transcription_job.call_args.kwargs["LanguageCode"], "hi-IN")
