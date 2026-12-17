"""Prepare and check a private, human-labelled development recording."""

import argparse
import hashlib
import json
import subprocess
import tempfile
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError, model_validator


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Interval(Record):
    start_ms: int = Field(ge=0)
    end_ms: int = Field(ge=0)

    @model_validator(mode="after")
    def check_order(self):
        if self.end_ms < self.start_ms:
            raise ValueError("interval ends before it begins")
        return self


class Observation(Record):
    id: Text
    description: Text
    interval: Interval


class Action(Observation):
    cue_window: Interval | None = None
    quantity_phrase: Text | None = None

    @model_validator(mode="after")
    def check_cue(self):
        if self.cue_window and self.cue_window.end_ms >= self.interval.start_ms:
            raise ValueError("cue window must precede the earliest visible action onset")
        return self


class Link(Record):
    speech_id: Text
    action_id: Text


class DraftLabels(Record):
    schema_version: Literal[1]
    source_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    duration_ms: int = Field(gt=0)
    speech: list[Observation]
    actions: list[Action]
    links: list[Link]
    limitations: list[Text]

    @model_validator(mode="after")
    def check_evidence(self):
        for observations in (self.speech, self.actions):
            if len({item.id for item in observations}) != len(observations):
                raise ValueError("duplicate observation ID")
            if any(item.interval.end_ms > self.duration_ms for item in observations):
                raise ValueError("observation extends beyond playback duration")
        speech_ids = {item.id for item in self.speech}
        action_ids = {item.id for item in self.actions}
        pairs = set()
        for link in self.links:
            pair = (link.speech_id, link.action_id)
            if pair in pairs or link.speech_id not in speech_ids or link.action_id not in action_ids:
                raise ValueError("duplicate or unknown speech/action link")
            pairs.add(pair)
        return self


class Labels(DraftLabels):
    @model_validator(mode="after")
    def require_observation(self):
        if not (self.speech or self.actions):
            raise ValueError("label at least one observed utterance or action")
        return self


def write_editor(media: Path, labels_path: Path, labels: DraftLabels) -> Path:
    data = {"media": media.resolve().as_uri(), "filename": labels_path.name,
            "sheet": labels.model_dump(exclude_none=True)}
    # Keep user-authored text inert inside the HTML script data element.
    payload = json.dumps(data, ensure_ascii=True).replace("<", r"\u003c")
    template = Path(__file__).with_name("editor.html").read_text(encoding="utf-8")
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", prefix="review-",
                                     suffix=".html", dir=labels_path.parent, delete=False) as stream:
        stream.write(template.replace("__REVIEW_DATA__", payload))
    return Path(stream.name)


def source_metadata(media: Path) -> dict:
    with media.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type",
         "-of", "json", str(media.resolve())],
        check=True, capture_output=True, text=True, timeout=60,
    )
    metadata = json.loads(probe.stdout)
    stream_types = {item["codec_type"] for item in metadata["streams"]}
    if not {"audio", "video"} <= stream_types:
        raise ValueError("the development recording requires both video and audio")
    duration = Decimal(metadata["format"]["duration"])
    if not duration.is_finite() or duration <= 0:
        raise ValueError("media has no finite positive duration")
    return {"source_sha256": digest, "duration_ms": int((duration * 1000).to_integral_value())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["prepare", "edit", "check"])
    parser.add_argument("media", type=Path)
    parser.add_argument("labels", type=Path)
    args = parser.parse_args()
    try:
        metadata = source_metadata(args.media)
        if args.operation == "prepare":
            sheet = {"schema_version": 1, **metadata, "speech": [], "actions": [],
                     "links": [], "limitations": []}
            with args.labels.open("x", encoding="utf-8") as stream:
                stream.write(json.dumps(sheet, indent=2) + "\n")
            print("Blank annotation sheet created. A human reviewer must label the recording.")
            return
        schema = DraftLabels if args.operation == "edit" else Labels
        labels = schema.model_validate_json(args.labels.read_bytes())
        if (labels.source_sha256, labels.duration_ms) != (metadata["source_sha256"], metadata["duration_ms"]):
            raise ValueError("labels and source recording do not match")
        if args.operation == "edit":
            print(write_editor(args.media, args.labels, labels).resolve().as_uri())
            return
        print(f"Validated {len(labels.speech)} utterances, {len(labels.actions)} actions, "
              f"and {len(labels.links)} links.")
    except ValidationError as error:
        parser.exit(1, f"{error.error_count()} invalid label field(s): "
                    f"{error.errors(include_input=False, include_url=False)}\n")
    except (OSError, ValueError, ArithmeticError, KeyError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Annotation check failed: {error}\n")


if __name__ == "__main__":
    main()
