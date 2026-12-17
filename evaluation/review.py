"""Human judgements for claims that timing alone cannot verify."""
from typing import Annotated

from pydantic import Field

from evaluation.annotations import Record, Text
from evaluation.protocol import Digest, occurrence, ratio


class Rubric(Record):
    gold_sha256: Digest
    # IDs and descriptions written by the annotator before viewing predictions.
    major_steps: dict[Text, Text]
    stated_quantities: dict[Text, Text]


class Review(Record):
    capture_sha256: Digest
    rubric_sha256: Digest
    # One gold ID or null per predicted step in display order.
    matched_steps: list[Text | None]
    useful_cue_steps: list[Annotated[int, Field(ge=0)]]
    recovered_quantity_ids: list[Text]
    # One description per distinct unsupported claim across all displayed fields.
    unsupported_exact_quantities: list[Text]
    unsupported_relative_estimates: list[Text]


def human_counts(review, rubric, steps, gold, tolerance):
    if len(review.matched_steps) != len(steps):
        raise ValueError("review must adjudicate every predicted step")
    correct = {i for i in review.matched_steps if i is not None}
    recovered = set(review.recovered_quantity_ids)
    if correct - rubric.major_steps.keys() or recovered - rubric.stated_quantities.keys():
        raise ValueError("review cites unknown rubric IDs")
    eligible = {a.id: a.cue_window for a in gold.actions if a.cue_window}
    useful = set()
    for i in review.useful_cue_steps:
        if i >= len(steps):
            raise ValueError("review cites an unknown predicted step")
        step = steps[i]
        action = occurrence(step.action_ms, gold.actions, tolerance)
        window = eligible.get(action)
        if (not window or step.cue_ms is None or step.action_ms > gold.duration_ms
                or step.cue_ms >= step.action_ms or not window.start_ms <= step.cue_ms <= window.end_ms):
            raise ValueError("human-approved cue falls outside its annotated pre-action window")
        useful.add(action)
    return {"correct_steps": len(correct), "predicted_steps": len(steps), "gold_steps": len(rubric.major_steps),
            "useful_cues": len(useful), "eligible_cues": len(eligible),
            "correct_stated_quantities": len(recovered), "gold_stated_quantities": len(rubric.stated_quantities),
            "unsupported_exact_quantities": len(set(review.unsupported_exact_quantities)),
            "unsupported_relative_estimates": len(set(review.unsupported_relative_estimates))}


def human_rates(c):
    return {"step_precision": ratio(c["correct_steps"], c["predicted_steps"]),
            "step_recall": ratio(c["correct_steps"], c["gold_steps"]),
            "useful_cue_coverage": ratio(c["useful_cues"], c["eligible_cues"]),
            "stated_quantity_recall": ratio(c["correct_stated_quantities"], c["gold_stated_quantities"])}
