"""Generate and score an explicitly synthetic no-agent alignment run."""

import argparse
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

from backend.no_agent import build_snapshot
from evaluation.annotations import Labels
from evaluation.arms import capture_no_agent
from evaluation.comparison import rates, score
from evaluation.protocol import prepare


def run(output):
    output.mkdir()
    media = output / "fixture.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=32x32:r=10",
                    "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono", "-t", "5",
                    "-c:v", "mpeg4", "-c:a", "aac", str(media)], check=True)

    def save(name, data):
        path = output / name
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return path

    def interval(start, end):
        return {"start_ms": start, "end_ms": end}

    segments, speech = [], []
    for name, start, quote, ingredient, intent, timing in (
        ("delayed", 100, "Thoda doodh daalo", "doodh", "affirmed", "future"),
        ("second", 1_800, "Add milk again", "milk", "affirmed", "future"),
        ("ambiguous", 2_200, "Add carrots", "gajar", "affirmed", "future"),
        ("negated", 3_000, "Do not add sugar", "sugar", "negated", "unspecified"),
        ("retrospective", 4_200, "I added sugar", "sugar", "affirmed", "retrospective"),
    ):
        span = interval(start, start + 100)
        segments.append({"id": name, "interval": span, "text": quote})
        speech.append({"id": name, "segment_id": name, "interval": span, "quote": quote,
                       "ingredient": ingredient, "action": "add", "intent": intent, "timing": timing})
    transcript = save("transcript.json", segments)
    pack = prepare(SimpleNamespace(media=media, transcript=transcript, s3_uri="s3://fixture/video.mp4",
                                   region="fixture", model="fixture", origin="fixture",
                                   tolerance_ms=0, split="development"))
    save("pack.json", pack)
    frames, visual = [], []
    for name, start, ingredient, shot in (
        ("milk-1", 600, "milk", "A"), ("milk-2", 2_000, "milk", "A"),
        ("carrot-1", 2_400, "carrot", "A"), ("carrot-2", 2_600, "carrot", "A"),
        ("sugar", 3_800, "sugar", "B"),
    ):
        frames.extend([{"id": name, "timestamp_ms": start, "shot": shot},
                       {"id": name + "-cue", "timestamp_ms": start - 100, "shot": "A"}])
        visual.append({"id": name, "interval": interval(start, start + 100),
                       "ingredient": ingredient, "action": "pour", "description": "Add " + ingredient,
                       "frame_id": name, "cue_frame_id": name + "-cue",
                       "cue_description": "Fixture pre-action state"})

    gold = Labels.model_validate({
        "schema_version": 1, "source_sha256": pack["protocol"]["source_sha256"], "duration_ms": 5_000,
        "speech": [{"id": s["id"], "interval": s["interval"], "description": s["text"]} for s in segments],
        "actions": [{"id": v["id"], "interval": v["interval"], "description": v["description"],
                     "cue_window": interval(450, 550) if v["id"] == "milk-1" else None} for v in visual],
        "links": [{"speech_id": s, "action_id": a} for s, a in (
            ("delayed", "milk-1"), ("second", "milk-2"), ("retrospective", "sugar"),
        )],
        "limitations": ["Hand-authored synthetic events. The carrier video is blank."],
    })
    save("labels.json", gold.model_dump())
    events = {"protocol_sha256": pack["protocol_sha256"], "pipeline_revision": "deterministic-v1",
              "usage": {"elapsed_ms": None, "model_calls": 0, "input_tokens": None, "output_tokens": None},
              "speech": speech, "visual": visual, "frames": frames,
              "settings": {"before_ms": 700, "after_ms": 1_000}}
    save("events.json", events)
    upstream = save("upstream.json", build_snapshot(pack, events))
    capture = capture_no_agent(pack, upstream.read_bytes())
    save("no-agent.json", capture)
    counts = score(capture["prediction"], gold, pack["protocol"]["tolerance_ms"])
    report = {"origin": "fixture", "arm": "no_agent", "protocol_sha256": pack["protocol_sha256"],
              "upstream_sha256": capture["upstream_sha256"], "counts": dict(counts), "metrics": rates(counts)}
    save("report.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New output directory")
    args = parser.parse_args()
    print(json.dumps(run(args.output), indent=2))
