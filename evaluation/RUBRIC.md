# Source annotation and adjudication

Use one private directory per original recording. Before opening ASR, predictions, corrections or traces, record the source hash, reviewer, review date and intended split there. Reserve whole independent recordings as holdouts when available. Keep alternate cuts of the same footage in the same split. Freeze the tolerance, prompt, rubric and alignment settings on development data before evaluating holdouts.

## First pass with the recording alone

Use the existing annotation editor from the repository root. Here and below, the paths refer to private local artifacts.

```sh
uv run --locked python -m evaluation.annotations prepare private/dev/source.mp4 private/dev/blank.json
uv run --locked python -m evaluation.annotations edit private/dev/source.mp4 private/dev/blank.json
```

Open the printed file URL, review on the playback clock and save the completed download as `private/dev/labels.json`.

| Label | What earns an entry |
| --- | --- |
| Speech | Mark the interval and transcribe the original words, including negation, units and code-switching. Give repeated instructions distinct IDs. |
| Action | Mark each visible cooking occurrence separately, including repeated additions of one ingredient. Bound the visible action on the source clock. Describe what can be seen. |
| Link | Pair IDs only when the utterance refers to that occurrence. Allow delayed and retrospective links and several utterances about one action. Leave unresolvable pairs absent and explain ambiguity in limitations. |
| Cue window | For an eligible addition or transition, mark the span in the same uninterrupted shot that visibly shows the relevant state before earliest plausible onset. Omit the window for an occlusion, cut or missing state. Record why. |
| Major step | Assign a stable ID to each distinct cooking operation necessary to reproduce the dish. Cite its action or spoken instruction in the description. Retain useful speech-only instructions. |
| Stated quantity | Assign one ID per ingredient occurrence and stated amount. Include original phrase, unit and source ID. Keep household measures as spoken. Record qualitative phrases and unmeasurable amounts in limitations. |

```sh
uv run --locked python -m evaluation.annotations check private/dev/source.mp4 private/dev/labels.json
uv run --locked python -c "import hashlib,pathlib; print(hashlib.sha256(pathlib.Path('private/dev/labels.json').read_bytes()).hexdigest())"
```

Save a private rubric JSON object with that digest in `gold_sha256` and the two ID-to-description maps in `major_steps` and `stated_quantities`. Freeze the exact bytes of both files before opening any arm. Record ambiguities contemporaneously. If adjudication later changes a label, retain the original and version the amendment with its reason.

## Second pass with frozen predictions

Review the first raw baseline, the untouched pre-relook projection and its re-look branch against the same source. Use neutral arm IDs during review where possible. Match each displayed step once in order. Replay every proposed cue, check shot continuity and judge whether the frame helps identify the required state. Audit quantities across ingredient rows and instruction text, deduplicating repeated claims about the same occurrence. Credit a recovered amount only with the correct ingredient, occurrence, value and unit. A relative estimate needs a visible reference and supporting before/after evidence. Record unsupported exact and relative claims separately. Hash each capture and rubric and use the review fields in the [evaluator guide](README.md).

With the dependencies installed, reproduce the fully reviewed per-recording report from the repository root. This example uses a POSIX shell.

```sh
d=private/dev
uv run --locked --offline python -m evaluation.comparison compare "$d/pack.json" "$d/labels.json" "$d/baseline.json" "$d/no-agent.json" "$d/upstream.json" \
  --events "$d/events.json" --relook "$d/relook.json" --rubric "$d/rubric.json" \
  --baseline-review "$d/a-review.json" --no-agent-review "$d/b-review.json" --relook-review "$d/c-review.json" --out "$d/reviewed-report.json"
```

Read each arm's counts alongside its rates. For a failure case retain the private source time, expected observation, raw prediction, affected metric and adjudication reason. Report re-look's extra model calls and elapsed time alongside correct and wrong link deltas. Record any human review time separately. Keep measurements with different timing boundaries separate and show unavailable costs as unknown. Pool within each split and retain every recording row. Identify single-recording development results as a pilot.
