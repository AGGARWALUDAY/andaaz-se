# Baseline and no-agent evaluation

All commands below run offline from the repository root. The integration test builds a temporary synthetic MP4, prepares the real request shape, uses a botocore stub with deliberately authored fixture text, freezes a fixture checkpoint, scores both arms and verifies repeatability. Run it with the rest of the suite:

```sh
uv run --locked python -m unittest discover -s tests -v
```

## Freeze the inputs

Keep each recording and its artifacts in a separate private directory. Set the following shell variables for the actual approved recording: `CLIP_DIR`, `SOURCE_S3_URI`, `REGION`, `MODEL_PROFILE`, and `TOLERANCE_MS`. Choose the matching tolerance on development data. Keep it fixed on held-out recordings. Keep footage from the same recording in one split.

Use the source-bound human labels from the annotation editor. In a separate file, export the unedited ASR as a JSON array of segments with `id`, `interval` (integer `start_ms`, `end_ms`) and original `text`. Prepare reads the local MP4, hashes it, probes duration, and builds a request for the full video and ASR. It writes a private pack containing the request, prompt, schema, settings and hashes. The AWS caller must verify that the private S3 object at invocation is the same immutable content as the local file.

```sh
uv run --locked python -m evaluation.comparison prepare \
  "$CLIP_DIR/source.mp4" "$CLIP_DIR/asr.json" --s3-uri "$SOURCE_S3_URI" \
  --model "$MODEL_PROFILE" --region "$REGION" --split development \
  --origin recording --tolerance-ms "$TOLERANCE_MS" --out "$CLIP_DIR/pack.json"
```

Use `--origin fixture` for synthetic material. The v1 protocol covers a complete MP4. If M0 selects a frame-only path, version that protocol separately before collecting comparable results.

## Capture the two arms

**A · Single-prompt baseline.** The versioned prompt and common recipe schema request steps, ingredient quantities, timestamps for both modalities, pre-action cues and explicit abstentions. The only model inputs are the source video, ASR, output schema and instructions. After live processing is authorized, the caller passes the saved pack and an approved Bedrock Runtime client to `evaluation.arms.capture_baseline(pack, client)`, then saves its returned JSON as `baseline.json`. Configure the client with the frozen region and `Config(retries={"total_max_attempts": 1})`. Retain the first raw Converse response even for invalid JSON or truncation. A transport error has no captured response and is an execution failure to record before any retry. The offline suite exercises this same adapter with a stub.

**B · No-agent ablation.** The structured pipeline producer must use the same frozen source, transcript, model and relevant decoding settings. Persist its untouched, validated recipe projection with re-look disabled. The offline adapter reads that stage without running a model. Required upstream JSON fields are:

| Field | Value supplied by the producing pipeline |
| --- | --- |
| `stage`, `protocol_sha256`, `pipeline_revision` | `validated_pre_relook`, the pack fingerprint recorded at run start, and the producing revision |
| `relook_enabled`, `relook_calls` | False and zero, recorded by the producing workflow |
| `usage` | Actual `model_calls` plus `elapsed_ms`, `input_tokens` and `output_tokens` (null where unavailable). Use the same recorded timing boundary when comparing runs. ASR and upload are excluded from A's adapter time. |
| `prediction` | Original recipe projection matching the JSON schema embedded in the baseline request. Capture before user corrections. |

The branch adapter hashes the exact upstream bytes. Scoring reconstructs B from those bytes and rejects edits. These checks establish artifact consistency. Verification of model IDs, traces and actual tool use belongs to the producing pipeline. The live pipeline producer is still pending.

```sh
uv run --locked python -m evaluation.comparison no-agent "$CLIP_DIR/pack.json" \
  "$CLIP_DIR/upstream.json" --out "$CLIP_DIR/no-agent.json"
uv run --locked python -m evaluation.comparison compare "$CLIP_DIR/pack.json" \
  "$CLIP_DIR/labels.json" "$CLIP_DIR/baseline.json" "$CLIP_DIR/no-agent.json" \
  "$CLIP_DIR/upstream.json" --out "$CLIP_DIR/report.json"
```

## Read the scores

A timestamp maps to the uniquely nearest annotated interval within the frozen tolerance. Overlap has zero distance. Ties receive no match. A gold utterance/action pair can earn recall credit once. Duplicate predictions remain in the precision denominator. An explicit null action counts as an abstention. A missing prediction still costs recall. An invalid response receives zero hits and keeps the gold denominator. Ratios with an empty denominator are null. Cue timing coverage counts distinct eligible actions with a prediction in their annotated pre-action window. Visual usefulness requires a reviewer to inspect the source.

**Human review.** Before inference, freeze a rubric JSON with the raw labels file's SHA-256 in `gold_sha256`, plus `major_steps` and `stated_quantities`, each a map from a stable ID to a source-grounded description. Include the ingredient, occurrence, amount and unit in the latter. Give the reviewer both outputs under neutral identifiers when possible. Inspect ingredient rows, step prose, cues and uncertainty notes against the recording. For each arm save:

- `rubric_sha256` and `capture_sha256`, computed over the corresponding files' exact bytes.
- `matched_steps`, an array with one gold major-step ID or null per predicted step in displayed order. Duplicate hits count once for recall and remain in the precision denominator.
- `useful_cue_steps`, zero-based predicted step indices whose source frame visibly shows the required state in the same shot. The scorer also checks the timing window.
- `recovered_quantity_ids`, the gold stated amounts correctly recovered with the right ingredient, occurrence and unit.
- `unsupported_exact_quantities` and `unsupported_relative_estimates`, lists of distinct unsupported claims. Use identical descriptions for repetitions of the same claim and different descriptions for different ingredient occurrences. Audit readable claims in malformed raw responses as well.

Add `--rubric rubric.json --baseline-review a-review.json --no-agent-review b-review.json` to the compare command and use a new output path. Without reviews the report explicitly marks semantic metrics pending. Frozen artifacts support deterministic rescoring. Live inference can vary.

Pool saved reports with `uv run --locked python -m evaluation.comparison pool report1.json report2.json --out pooled.json`. This retains per-recording results and pools counts before dividing. Duplicate recordings, mixed origins or splits, different comparison settings and mixed review status are rejected. Keep raw service timings and usage per arm. Report pricing assumptions separately once the account and geography are known.

## Run the synthetic no-agent pipeline

Choose a new output directory and run:

```sh
uv run --locked python -m evaluation.run_alignment_fixture /tmp/andaaz-alignment-example
```

It writes the synthetic extracted events, frozen pack, independent fixture labels, `upstream.json`, the evaluator's `no-agent.json` capture, and `report.json`. The blank carrier MP4 establishes file identity and duration. Its synthetic events are authored separately. This exercise checks the matcher and scorer with known cases and supplies no baseline response.

To regenerate a snapshot from a frozen pack and its extracted events:

```sh
uv run --locked python -m backend.no_agent pack.json events.json upstream-copy.json
uv run --locked python -m evaluation.comparison no-agent pack.json upstream-copy.json --out no-agent-copy.json
```

The events artifact carries source-bound speech spans, visual intervals with observed frame IDs, frames with timestamps and shot IDs, settings, upstream usage, and a pipeline revision. The snapshot preserves candidate rankings, match types, source hashes and the recipe projection. Quantities remain unspecified in this first projection. A cue needs an observed pre-onset frame from the same shot. The stage depends on the truth of its extracted events and does not derive events from media.

## Verify the Strands re-look offline

```sh
uv run --locked python -m unittest discover -s tests -p test_relook.py -v
```

The fixture drives the installed Strands agent loop with scripted model events. The real tool callbacks inspect two synthetic carrot candidates. Both remain plausible, so the re-look result records an abstention and the prediction stays identical to the no-agent arm. The validation test also submits a forced choice with those same observations, then repeats with distinguishing evidence.

The asynchronous `backend.relook.run_relook` entry point takes the frozen pack and extracted events, an explicit Strands model and a session-bound inspector. The inspector receives time bounds, sampling interval, allowed visual IDs and a frame ceiling. It must return direct observations with new frame IDs and source times. The caller owns authorization, source-specific extraction and the provider retry and timeout configuration. The re-look snapshot records inspection calls, model turn counts, outcomes and elapsed time. Live dense extraction and Bedrock execution remain separate integration work.

## Score the re-look arm

Save the result of `run_relook` as `relook.json` and retain the original `events.json`. Supply both files to the existing compare command:

```sh
uv run --locked python -m evaluation.comparison compare "$CLIP_DIR/pack.json" \
  "$CLIP_DIR/labels.json" "$CLIP_DIR/baseline.json" "$CLIP_DIR/no-agent.json" \
  "$CLIP_DIR/upstream.json" --relook "$CLIP_DIR/relook.json" \
  --events "$CLIP_DIR/events.json" --out "$CLIP_DIR/three-arm-report.json"
```

Use `-` in the baseline position for a paired no-agent/re-look report when there is no baseline capture. The evaluator reconstructs the upstream snapshot from the frozen events, verifies the branch fingerprint, and rebuilds the re-look projection from the recorded resolutions. This provides an artifact consistency check. Review the underlying frames when assessing whether a resolution is correct.

The report includes both arms' scores, net changes in correct links, wrong or duplicate links, abstentions and cue windows hit, and the added review counts, model calls and elapsed time. Token totals for the added work remain unknown. For human scoring, pass a review for every included arm, including `--relook-review`. Pool only reports that use the same arms and frozen settings. The two synthetic carrot variants reuse the same carrier recording and should be inspected as separate scenarios.

Run `uv run --locked python -m unittest discover -s tests -p test_relook.py -v` to exercise the paired and three-arm scoring paths offline.

See the [source annotation rubric and reviewed three-arm command](RUBRIC.md) and [demo and writeup draft](RELEASE.md).

## Replay a saved three-arm fixture without media

From the repository root, install the locked dependencies with `uv sync --locked --python 3.12`. In PowerShell run:

```powershell
$d = "evaluation/fixtures/clear"
uv run --locked --offline python -m evaluation.comparison compare "$d/pack.json" "$d/labels.json" "$d/baseline.json" "$d/no-agent.json" "$d/upstream.json" --events "$d/events.json" --relook "$d/relook.json" --rubric "$d/rubric.json" --baseline-review "$d/baseline-review.json" --no-agent-review "$d/no-agent-review.json" --relook-review "$d/relook-review.json" --out fixture-report.json
```

Choose a new output filename for each replay. The regression test compares every field against [the saved report](fixtures/clear/expected.json). The inputs come from the clear-evidence scenario in `tests/test_relook.py`. The service response, annotations, event times, frame observations and semantic reviews are synthetic. The review rubric was prepared for this replay after inspecting the fixture. No human recording was reviewed.

| Synthetic arm | Link precision | Link recall | Explicit abstentions / decisions | Timed / eligible cues | Useful / eligible cues | Matched / gold steps |
| --- | --- | --- | --- | --- | --- | --- |
| Truncated baseline | 0/0 | 0/4 | 0/0 | 0/1 | 0/1 | 0/5 |
| No-agent | 3/3 | 3/4 | 1/4 | 1/1 | 0/1 | 4/5 |
| Re-look | 4/4 | 4/4 | 0/4 | 1/1 | 0/1 | 4/5 |

The baseline fixture deliberately ends at the token limit with no usable response. An empty denominator yields a null rate. Both structured arms proposed four cues. One fell inside the eligible window. The blank carrier supplies no useful visible cooking state. All three arms have zero stated amounts to recover and zero unsupported exact or relative claims. This scenario exercises empty quantity denominators. The separate comparison integration test exercises a missed stated amount and an unsupported claim.

At 2200 ms the no-agent arm abstained between two candidate additions. Scripted inspection distinguished the carrot at 2400 ms from sugar at 2600 ms. Re-look fixed the link but retained the incorrect second “Add carrot” step. The replay records one resolved review, two tool calls, three scripted model calls and 47 ms of local re-look time. Actual AWS usage and billing are unavailable for this fixture. These counts describe one authored scenario and do not estimate performance on cooking recordings.
