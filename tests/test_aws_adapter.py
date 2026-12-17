import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from backend.aws_adapter import AWSAdapter
from backend.local_api import Handler, Jobs
from evaluation.protocol import read


class AWSAdapterTests(unittest.TestCase):
    def test_worker_runs_mocked_services_and_reuses_captures(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "input.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=black:s=48x48:r=10:d=1",
                            "-f", "lavfi", "-i", "color=white:s=48x48:r=10:d=1",
                            "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono",
                            "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v]",
                            "-map", "[v]", "-map", "2:a", "-t", "2",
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
                if len(content) > 2:
                    for action, cue in [("frame-002", "frame-001"), ("frame-003", "frame-004"),
                                        ("frame-004", "frame-002")]:
                        rows.append(dict(rows[0], frame_id=action, cue_frame_id=cue,
                                         cue_description="Visible state before adding"))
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
            events = read(folder / "events.json")
            frames = {frame["id"]: frame for frame in events["frames"]}
            self.assertEqual(frames["frame-001"]["shot"], frames["frame-002"]["shot"])
            self.assertNotEqual(frames["frame-002"]["shot"], frames["frame-004"]["shot"])
            self.assertEqual([event["cue_frame_id"] for event in events["visual"]],
                             [None, "frame-001", None, None])
            steps = snapshot["prediction"]["steps"]
            self.assertEqual([step["cue_ms"] for step in steps], [None, 0, None, None])
            self.assertLess(steps[1]["cue_ms"], steps[1]["action_ms"])
            files = Handler.cue_files(folder, "upload", snapshot["prediction"])
            self.assertEqual(files, {0: folder / "frame-001.jpg"})
            self.assertTrue(files[0].read_bytes().startswith(b"\xff\xd8"))
            files[0].unlink()
            self.assertEqual(Handler.cue_files(folder, "upload", snapshot["prediction"]), {})
            self.assertEqual(snapshot["usage"]["model_calls"], 2)
            self.assertEqual(bedrock.converse.call_count, 2)
            self.assertLessEqual(len(read(folder / "events.json")["frames"]), 5)
            jobs.process(job, "upload")
            self.assertEqual(jobs.get(job)["status"], "ready")
            self.assertEqual(bedrock.converse.call_count, 2)
            s3.put_object.assert_called_once()
            transcribe.start_transcription_job.assert_called_once()
            self.assertEqual(transcribe.start_transcription_job.call_args.kwargs["LanguageCode"], "hi-IN")

    def test_worker_captures_baseline_and_inspects_real_fixture_frames_with_mocked_models(self):
        from test_relook import ABSTAIN, END, ScriptedModel
        from evaluation.arms import read_relook
        from evaluation.run_alignment_fixture import run

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            jobs = Jobs(root / "jobs")
            jobs.pool.shutdown()
            folder = jobs.root / "fixture-job"
            run(folder)
            (folder / "fixture.mp4").rename(folder / "source.mp4")
            bedrock = Mock()
            bedrock.meta.region_name = "fixture"
            bedrock.meta.config.retries = {"total_max_attempts": 1}
            baseline = {"stopReason": "max_tokens", "usage": {"inputTokens": 5, "outputTokens": 4}}

            def converse(**kwargs):
                content = kwargs["messages"][0]["content"]
                if "video" in content[0]:
                    return baseline
                self.assertGreater(len(content[1]["image"]["source"]["bytes"]), 0)
                key = content[0]["text"].split()[0]
                return {"stopReason": "end_turn", "output": {"message": {
                    "content": [{"text": json.dumps({key: "carrot"})}]}}}

            bedrock.converse.side_effect = converse
            model = ScriptedModel([
                ("inspect_frames", {"start_ms": 2190, "end_ms": 2210, "interval_ms": 500}),
                ("inspect_frames", {"start_ms": 2690, "end_ms": 2710, "interval_ms": 500}),
                ABSTAIN, END,
            ])
            s3, transcribe = Mock(), Mock()
            jobs.adapter = AWSAdapter(s3, transcribe, bedrock, "fixture", "private", "fixture", "fixture",
                                      2, relook_model=model, baseline=True)
            jobs.process("fixture-job", "upload")
            pack, events = (read(folder / name) for name in ("pack.json", "events.json"))
            upstream, relook = (read(folder / name) for name in ("upstream.json", "relook.json"))
            self.assertEqual(read(folder / "baseline.json")["response"], baseline)
            self.assertEqual(bedrock.converse.call_args_list[0].kwargs, pack["request"])
            self.assertEqual(bedrock.converse.call_count, 3)
            self.assertEqual(relook["prediction"], upstream["prediction"])
            self.assertEqual(relook["inspection_model_calls"], 2)
            outcome, = relook["relook_reviews"]
            self.assertEqual(outcome["reason"], "ambiguous_after_inspection")
            self.assertEqual([entry["frame_ids"] for entry in outcome["trace"][:2]],
                             [["dense-1"], ["dense-2"]])
            self.assertEqual(read_relook(pack, upstream, relook, events)[2]["abstained"], 1)
            jobs.process("fixture-job", "upload")
            self.assertEqual(bedrock.converse.call_count, 3)
            s3.put_object.assert_not_called()
            transcribe.start_transcription_job.assert_not_called()
