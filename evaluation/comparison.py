"""Prepare and compare saved evaluation artifacts offline."""
import argparse
import json
from collections import Counter
from pathlib import Path

from pydantic import ValidationError

from evaluation.annotations import Labels
from evaluation.arms import capture_no_agent, read_relook
from evaluation.protocol import (
    BaselineCapture, NoAgentCheckpoint, Prediction, Usage, digest, file_hash,
    occurrence, prepare, ratio, read, verify_pack,
)
from evaluation.review import Review, Rubric, human_counts, human_rates


def score(output, gold, tolerance):
    gold_links = {(link.speech_id, link.action_id) for link in gold.links}
    eligible = {action.id: action.cue_window for action in gold.actions if action.cue_window}
    hits, cue_hits = set(), set()
    counts = Counter(gold_links=len(gold_links), eligible_cues=len(eligible), correct_links=0,
                     predicted_links=0, abstentions=0, wrong_or_duplicate_links=0,
                     cue_windows_hit=0, proposed_cues=0, invalid_outputs=0)
    try:
        prediction = Prediction.model_validate(output)
    except ValidationError:
        counts["invalid_outputs"] = 1
        return counts
    for link in prediction.links:
        if link.action_ms is None:
            counts["abstentions"] += 1
            continue
        counts["predicted_links"] += 1
        if max(link.speech_ms, link.action_ms) > gold.duration_ms:
            continue
        pair = (occurrence(link.speech_ms, gold.speech, tolerance),
                occurrence(link.action_ms, gold.actions, tolerance))
        if pair in gold_links:
            hits.add(pair)
    for step in prediction.steps:
        if step.cue_ms is None:
            continue
        counts["proposed_cues"] += 1
        if step.action_ms is None or step.action_ms > gold.duration_ms or step.cue_ms >= step.action_ms:
            continue
        action = occurrence(step.action_ms, gold.actions, tolerance)
        window = eligible.get(action)
        if window and window.start_ms <= step.cue_ms <= window.end_ms:
            cue_hits.add(action)
    counts.update(correct_links=len(hits), cue_windows_hit=len(cue_hits))
    counts["wrong_or_duplicate_links"] = counts["predicted_links"] - len(hits)
    return counts


def rates(c):
    return {"link_precision": ratio(c["correct_links"], c["predicted_links"]),
            "link_recall": ratio(c["correct_links"], c["gold_links"]),
            "explicit_abstention_rate": ratio(c["abstentions"], c["abstentions"] + c["predicted_links"]),
            "cue_timing_coverage": ratio(c["cue_windows_hit"], c["eligible_cues"])}


def baseline_output(response):
    # Schema errors, truncation and refusal are outcomes of the single prompt.
    if response.get("stopReason") != "end_turn":
        return None
    try:
        content = response["output"]["message"]["content"]
        return json.loads("".join(b["text"] for b in content if "text" in b))
    except (TypeError, KeyError, ValueError):
        return None


def compare(args):
    pack = read(args.pack)
    p, fingerprint = verify_pack(pack)
    gold = Labels.model_validate(read(args.gold))
    if (gold.source_sha256, gold.duration_ms) != (p["source_sha256"], p["duration_ms"]):
        raise ValueError("gold and protocol refer to different recordings")
    b = NoAgentCheckpoint.model_validate(read(args.no_agent))
    upstream_bytes = args.upstream.read_bytes()
    if capture_no_agent(pack, upstream_bytes) != b.model_dump():
        raise ValueError("no-agent capture differs from the pre-relook artifact")
    upstream = json.loads(upstream_bytes)
    shared = {"no_agent": (b.prediction, b.usage, args.no_agent)}
    baseline_enabled = args.baseline != Path("-")
    if baseline_enabled:
        a = BaselineCapture.model_validate(read(args.baseline))
        if a.protocol_sha256 != fingerprint:
            raise ValueError("predictions do not share the frozen protocol")
        usage = a.response.get("usage") or {}
        a_usage = Usage(elapsed_ms=a.elapsed_ms, model_calls=1, input_tokens=usage.get("inputTokens"),
                        output_tokens=usage.get("outputTokens"))
        shared = {"baseline": (baseline_output(a.response), a_usage, args.baseline), **shared}
    elif not args.relook:
        raise ValueError("supply a baseline or use '-' with --relook for a paired comparison")
    report = {"protocol_sha256": fingerprint, "source_sha256": gold.source_sha256,
              "origin": p["origin"], "split": p["split"], "tolerance_ms": p["tolerance_ms"],
              "gold_sha256": file_hash(args.gold), "pipeline_revision": b.pipeline_revision,
              "settings_sha256": digest([p[k] for k in ("version", "region", "model_id", "schema_sha256",
                                                        "prompt_sha256", "tolerance_ms")]
                                        + [pack["request"]["inferenceConfig"]]),
              "upstream_sha256": b.upstream_sha256, "arms": {}}
    extra = None
    if bool(args.relook) != bool(args.events):
        raise ValueError("--relook and --events must be supplied together")
    if args.relook:
        snapshot = read(args.relook)
        prediction, extra_usage, outcomes = read_relook(pack, upstream, snapshot, read(args.events))
        # Token totals are unknown because the added inspection does not yet expose usage.
        total = Usage(elapsed_ms=(b.usage.elapsed_ms + extra_usage.elapsed_ms
                                  if b.usage.elapsed_ms is not None else None),
                      model_calls=b.usage.model_calls + extra_usage.model_calls,
                      input_tokens=None, output_tokens=None)
        shared["relook"] = (prediction, total, args.relook)
        extra = {"outcomes": outcomes, "added_usage": extra_usage.model_dump()}
        report["relook_settings_sha256"] = digest(snapshot["relook_settings"])
    if "alignment_settings" in upstream:
        report["settings_sha256"] = digest([report["settings_sha256"], upstream["alignment_settings"]])
    review_paths = {"baseline": args.baseline_review, "no_agent": args.no_agent_review,
                    "relook": args.relook_review}
    review_requested = args.rubric or any(review_paths.values())
    if review_requested and (
        not args.rubric or {arm for arm, path in review_paths.items() if path} != shared.keys()
    ):
        raise ValueError("human scoring requires a rubric and a completed review for every included arm")
    rubric = Rubric.model_validate(read(args.rubric)) if args.rubric else None
    if rubric and rubric.gold_sha256 != report["gold_sha256"]:
        raise ValueError("rubric refers to a different gold file")
    for name, (data, measured, path) in shared.items():
        counts = score(data, gold, p["tolerance_ms"])
        report["arms"][name] = {"counts": dict(counts), "metrics": rates(counts),
                                "usage": measured.model_dump(), "capture_sha256": file_hash(path)}
        if rubric:
            review = Review.model_validate(read(review_paths[name]))
            if review.capture_sha256 != file_hash(path) or review.rubric_sha256 != file_hash(args.rubric):
                raise ValueError("review refers to a different capture or rubric")
            steps = [] if counts["invalid_outputs"] else Prediction.model_validate(data).steps
            semantics = human_counts(review, rubric, steps, gold, p["tolerance_ms"])
            report["arms"][name]["human"] = {"counts": semantics, "metrics": human_rates(semantics),
                                             "review_sha256": file_hash(review_paths[name])}
    if extra is not None:
        report["relook_gain"] = {**extra, "count_delta": count_delta(report["arms"])}
    if rubric:
        report["rubric_sha256"] = file_hash(args.rubric)
        return report
    report["human_review_pending"] = ["major-step precision and recall", "cue usefulness",
                                       "unsupported claims including exact quantities",
                                       "correct stated-quantity recall"]
    return report


def count_delta(arms):
    before = arms["no_agent"]["counts"]
    after = arms["relook"]["counts"]
    return {key: after[key] - before[key]
            for key in ("correct_links", "wrong_or_duplicate_links", "abstentions", "cue_windows_hit")}


def pool(args):
    reports = [read(path) for path in args.reports]
    settings = {(r["origin"], r["split"], r["settings_sha256"], r["pipeline_revision"]) for r in reports}
    if len(settings) != 1 or len({r["source_sha256"] for r in reports}) != len(reports):
        raise ValueError("pool requires unique recordings, the same split, origin and frozen settings")
    arm_protocols = {(tuple(sorted(r["arms"])), r.get("relook_settings_sha256")) for r in reports}
    if len(arm_protocols) != 1:
        raise ValueError("pool requires the same arms and frozen re-look settings")
    reviewed = {"rubric_sha256" in r for r in reports}
    if len(reviewed) != 1:
        raise ValueError("pool reviewed and unreviewed recordings separately")
    arms = {}
    for arm in reports[0]["arms"]:
        counts = Counter()
        for report in reports:
            counts.update(report["arms"][arm]["counts"])
        arms[arm] = {"counts": dict(counts), "metrics": rates(counts)}
        if reviewed == {True}:
            human = Counter()
            for report in reports:
                human.update(report["arms"][arm]["human"]["counts"])
            arms[arm]["human"] = {"counts": dict(human), "metrics": human_rates(human)}
    pooled = {"origin": reports[0]["origin"], "split": reports[0]["split"], "recordings": len(reports),
              "per_recording": reports, "pooled": arms}
    if "relook" in arms:
        outcomes = Counter()
        for report in reports:
            outcomes.update(report["relook_gain"]["outcomes"])
        pooled["relook_gain"] = {"count_delta": count_delta(arms), "outcomes": dict(outcomes),
                                "added_model_calls": sum(r["relook_gain"]["added_usage"]["model_calls"] for r in reports),
                                "added_elapsed_ms": sum(r["relook_gain"]["added_usage"]["elapsed_ms"] for r in reports)}
    return pooled


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare")
    for name in ("media", "transcript"):
        prep.add_argument(name, type=Path)
    for name in ("s3-uri", "region", "model"):
        prep.add_argument("--" + name, required=True)
    prep.add_argument("--origin", choices=["fixture", "recording"], required=True)
    prep.add_argument("--split", choices=["development", "held-out"], required=True)
    prep.add_argument("--tolerance-ms", type=int, required=True)
    comp = commands.add_parser("compare")
    for name in ("pack", "gold", "baseline", "no_agent", "upstream"):
        comp.add_argument(name, type=Path)
    for flag in ("rubric", "baseline-review", "no-agent-review", "relook", "relook-review", "events"):
        comp.add_argument("--" + flag, type=Path)
    branch = commands.add_parser("no-agent")
    branch.add_argument("pack", type=Path)
    branch.add_argument("upstream", type=Path)
    aggregate = commands.add_parser("pool")
    aggregate.add_argument("reports", nargs="+", type=Path)
    for sub in (prep, comp, branch, aggregate):
        sub.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "no-agent":
            result = capture_no_agent(read(args.pack), args.upstream.read_bytes())
        else:
            result = {"prepare": prepare, "compare": compare, "pool": pool}[args.command](args)
        encoded = json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
        with args.out.open("x", encoding="utf-8") as stream:
            stream.write(encoded)
    except (OSError, ValueError, KeyError, TypeError) as error:
        if isinstance(error, ValidationError):
            parser.exit(1, f"Invalid evaluation artifact ({error.error_count()} schema errors).\n")
        parser.exit(1, f"Evaluation failed: {error}\n")


if __name__ == "__main__":
    main()
