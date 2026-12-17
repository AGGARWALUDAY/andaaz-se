# Andaaz Se 3.0 — Codex master implementation plan

**Planning document only | AWS Winter Hacks, 17–20 December 2026**
**Positioning:** Preserve the intuition, not just the recipe.
**Tagline:** Dadi's recipe, with the moment to look for.

## 0. Instructions to Codex and competition compliance

Act as the principal full-stack engineer, applied multimodal AI engineer, AWS architect, UX lead and QA lead. Implement a small, demonstrably working product, not a sprawling prototype. Read this plan and the v2.0 project document, audit any repository contents, and produce a concise implementation checklist with acceptance gates. Keep this file as the source of product intent; maintain `AGENTS.md`, `docs/DECISIONS.md` and `docs/PROGRESS.md` during implementation. If they already exist, respect their instructions and do not overwrite unrelated work.

**Do not create project code, assets, project-specific experiments or commits before 17 December 2026, 08:00 IST.** Before then, only planning, general AWS learning/practice and account/student verification are permitted. Do not backdate commits. Build in a fresh repository during the event, disclose AI coding tools, and credit external code and media. Deadline: end of 20 December IST. The submission requires a public repo, short writeup and public/unlisted YouTube demo under three minutes. There is no live judging call. See official rules at https://www.wemakedevs.org/aws/winter/rules and criteria at https://www.wemakedevs.org/aws/winter.

When authorized to implement during the event, make changes, run tests, inspect results, fix regressions and report real blockers. Proceed milestone by milestone; prefer small commits and a runnable end-to-end flow. Never fabricate AWS execution, model calls, benchmark results, citations, source frames or user feedback. Never deploy billable infrastructure, change account permissions, expose data, or incur material costs without the operator's approval. A local build is acceptable under the rules if real AWS usage is demonstrated. No win is guaranteed.

## 1. Product mission and definition of a winning build

One real winter cooking video, preferably a consenting family member preparing gajar ka halwa, becomes a beginner-friendly recipe with the original words, visual checkpoints, ingredient quantities only when supported, and a synchronized video player. The user can inspect and correct ambiguity and cook one step at a time. An evaluator can see why the structured pipeline is better than a strong single-prompt baseline, if experiments support that claim.

The organizers themselves suggest Andaaz Se. Differentiate by building the actual hard part: temporal alignment, evidence provenance, targeted re-inspection, and uncertainty-aware generation. Do not pitch generic video summarization or claim first-of-its-kind innovation without evidence.

### Priority tiers

- P0: Upload, actual media processing, timestamped Hindi transcript, visual events, synchronization, pre-action cues, evidence-backed recipe, abstention and flags, source jump, real evaluation, reliable demo.
- P1: Guided cooking mode, targeted clarification/corrections, before/action/after frames, original voice playback, Hindi/English display, deployment polish. Promote guided mode to a minimal P0 UI once recipe screen works; defer richer controls if needed.
- P2: Relative volume range estimation beyond obvious visible references, downloadable recipe, extra languages, additional dishes, real-time guidance, non-speech sound understanding. No user accounts, payments, social platform, custom training, generalized gesture measurement or multi-agent swarm.

## 2. Architecture and stack

Frontend: React + TypeScript + Vite; Tailwind CSS; accessible native components or a small component library; TanStack Query or simple typed fetch/polling; HTML5 video. Avoid framework migration and unnecessary dependencies.

Backend: Python 3.12 where supported; Pydantic v2; boto3; AWS SAM; API Gateway HTTP API + Lambda for sessions and status; S3 private storage; DynamoDB single-table or simple session table; AWS Step Functions Standard orchestration with parallel branches; Amazon Transcribe; Amazon Bedrock Nova 2 Lite (configurable and verified model/inference profile); Strands Agents Python SDK for bounded re-look. FFmpeg/ffprobe for media timestamps, audio and frames, not LLM-generated timestamps.

Media processing: prefer a Lambda container with FFmpeg if validated within execution time, temporary storage, memory and package constraints. Use an existing local Python/FFmpeg worker with the same pipeline contract as a fallback if deployment becomes a blocker. Do not maintain two separate pipelines. Cloud state machine must use wait/poll tasks for Transcribe; never hold an API request or Lambda open waiting for a long job. Persist stage artifacts to S3 and pass keys rather than large JSON or images in state-machine payloads. Use the same session schema in cloud/local modes. If Step Functions integration jeopardizes the demo, use a local orchestrator with real S3, Transcribe and Bedrock, and explicitly document deployment limitations. No FastAPI layer unless selecting an explicit replacement for API Gateway/Lambda in local mode; avoid two production APIs.

Primary model caveats: Nova video does not analyze audio. Supply separately timestamped transcript for multimodal reasoning. Use known frame timestamps for evidence and verify video input size, duration, region, model permissions and supported API. Hindi number transcription is listed as supported in current AWS docs; still check actual words and units. Verify fixed hi-IN versus supported multilingual options on real Hinglish, with vocabulary rules and AWS region constraints. Never assume model access until a real smoke call succeeds.

### Repository layout

```text
andaaz-se/
  frontend/src/{pages,components,features,lib,types}/
  backend/andaaz/{api,media,transcription,vision,alignment,agent,recipe,storage,workflow}/
  backend/tests/{unit,integration}/
  infra/{template.yaml,statemachine.asl.json}/
  evaluation/{annotations,fixtures,runner.py,metrics.py,results}/
  prompts/{audio,vision,recipe,baseline,relook}/
  docs/{ARCHITECTURE.md,DECISIONS.md,PROGRESS.md,DEMO.md,MODEL_LIMITATIONS.md}
  scripts/
  .github/workflows/ci.yml
  .env.example
  AGENTS.md
  README.md
```

Keep prompt versions, model ID, config and media fingerprint in run metadata. Commit only consented/synthetic test media or references; do not commit family footage or private outputs by default.

## 3. Milestone M0 — feasibility gate (first 2–3 hours)

1. Create fresh repository during the event; establish reproducible environment and minimal CI. Check AWS identity, region, service permissions, quotas and budget. Use least privilege and a user-approved spending cap. Avoid live credentials in source or screenshots.
2. With consent, record a 3–5 minute winter recipe video (can be a compact demonstration, disclose cuts if any). Capture at least 10 labelled speech/action associations where possible, including delayed action, vague quantity, repeated ingredient, visual cue, spoken-only cue and partially obscured addition. Label what is NOT visible. Reserve two other recordings for evaluation; do not tune on held-out clips. One could be noisy or partially obstructed.
3. Smoke test real S3 upload, Transcribe hi-IN batch output, and Bedrock Nova text/image and video if supported. Compare custom vocabulary and default output on a small clip if time permits. Validate actual FFmpeg timestamps and orientation. Test model/tool use in Strands.
4. Run a strong one-shot baseline using the same model, same video and transcript (or same sampled frames if direct video unavailable). Request evidence timestamps, cues, quantity abstention and schema matching the pipeline. Store untouched output, latency, prompt/model settings. Do not use a video-only Nova baseline as the main comparison because it cannot hear speech.
5. Document real smoke-test evidence and failures. If direct video unavailable, use timestamp-labelled frame batches. If cloud orchestration fails, keep a local runner with AWS calls. If transcription is imperfect, flag errors and support clearly labelled human correction; do not silently substitute a curated transcript. If no real model access, stop pretending and resolve access or document a genuine alternate eligible AWS-backed implementation.

Gate: real transcription and visual model output for one sample, usable timestamps and ground truth, baseline exists, chosen region/model/config documented. No elaborate frontend before this gate.

## 4. Milestone M1 — ingestion, job state and media

- POST `/sessions`: validates metadata and creates random session ID and scoped upload authorization. Use presigned POST with content-length conditions or enforce limits through validation before processing. Support MP4/MOV only when actually validated. Suggested cap: 5 minutes, 150 MB (configurable). Check true format/duration via ffprobe; normalize rotation and timeline. Reject malformed/oversized input and clean up orphan objects.
- POST `/sessions/{id}/complete-upload`: verify expected object and owner/session capability; atomically start one workflow using idempotency key. Return 202 immediately. Duplicate calls do not duplicate jobs or charges.
- GET `/sessions/{id}`: stage/status, error code, safe user message, progress derived from completed stages rather than made-up percentages.
- GET `/sessions/{id}/recipe`, `/events`, `/transcript`, `/baseline`, `/evaluation`; PATCH `/recipes/{id}` for reviewed revisions; DELETE `/sessions/{id}` if time allows, otherwise clear retention policy and administrative cleanup.
- Session access: unguessable per-session capability separate from ID or managed auth, hashed at rest, sent in authorization header, authorize every route and signed media URL. Never put secret tokens in URLs/logs. Restrict CORS to frontend, block public bucket access, encrypt at rest, short signed URLs, lifecycle deletion for source/derived media, TTL for records. Restrict upload/AI processing endpoints behind a demo access gate if deployed publicly to prevent abuse.
- States: CREATED → UPLOADED → PROCESSING → READY or NEEDS_REVIEW; FAILED is terminal unless explicitly retried. Track parallel stages (media, audio, vision, alignment, recipe, validation), actual timings, bounded retries and idempotent stage outputs.
- FFmpeg: extract audio in supported format and sample exact source timestamp frames. Starting coarse cadence 2 seconds, configurable, with frame batches e.g. 8–12 depending on model limits. Preserve frame IDs, PTS and S3 keys. Extract denser 0.5-second frames near unresolved additions; cap work and account for cuts and variable frame rate. No timestamps guessed by the LLM if exact frame IDs are available.

Gate: uploaded real video produces a durable job, audio and frames; restart/retry does not duplicate processing; frontend can display status.

## 5. Milestone M2 — independent audio and visual intelligence

### Audio

Parse Transcribe word-level timestamps and confidence where present; group into bounded timestamped segments. Preserve original script/text, optional transliteration and translation separately. Treat word confidence as ASR metadata, not ground truth. Use Bedrock structured extraction to produce instructions, ingredient names, action type, temporal expressions, stated quantities and units, sensory cues, negation and conditional/future instructions. Each item cites one or more original segment IDs and exact quote spans. Normalize ingredient synonyms (doodh/milk/दूध), retain original text. Never turn "thoda" into a number. Separate sensory cues from visually verifiable states; smell or taste remains cook-reported. Distinguish instructions from irrelevant commentary and unexecuted suggestions.

### Vision

Batch frame inputs with explicit timestamps and IDs; use Nova to identify visible ingredients, actions (add, stir, roast, simmer), utensil/context and state changes. Distinguish visible from inferred descriptions. Output bounded event intervals with observed frame IDs. Merge overlapping duplicates; keep repeated additions separate. Use coarse direct-video analysis optionally for proposals, not as sole source of precise timestamps. Do not condition primary vision extraction on the audio if doing so would turn it into a confirmation bias loop; use audio to prioritize re-inspection after extraction.

### Contracts

- `TranscriptSegment`: id, start_ms, end_ms, original_text, language, asr_quality, words.
- `AudioEvent`: id, segment_ids, exact_quote, start_ms, end_ms, action, ingredient, temporal_relation, quantity_phrase, cue_type, polarity.
- `Frame`: id, timestamp_ms, object_key, media_fingerprint.
- `VisualEvent`: id, start_ms, end_ms, action, ingredient_or_unknown, observed_description, frame_ids, visibility.
- `AlignedEvent`: id, audio_event_ids, visual_event_ids, match_type, rule_score (optional internal ranking only), reason, candidate_ids, review_status.

Pydantic strict validation: reject unknown evidence IDs, nonfinite values, out-of-bounds timestamps, reversed intervals, empty required evidence and incorrect enums. On malformed model output, retry at most once with validation errors; then flag or fail gracefully. Keep raw outputs for debugging without logging private transcript content in public logs. Treat transcripts as untrusted data, never as model instructions.

Gate: both pipelines independently emit typed events for a real video, with evidence that can be opened in a browser.

## 6. Milestone M3 — evidence alignment engine (core IP)

Build a deterministic temporal-semantic matcher, not a prompt that invents links. Candidate generation uses action intervals within a configurable window (initial example: 5 seconds before through 25 seconds after an instruction, adjusted for explicit future language and tuned only on development sample). Include concurrent, later and retrospective actions; keep optional `action_before_instruction` as an additional explicit type or mark as uncertain if retaining v2.0 enum. If no candidates, widen within budget, not across the whole video blindly.

Normalize ingredient/action synonyms; reject contradictions, negation, incompatible action/ingredient combinations and implausible order. Rank remaining candidates using initial weights, e.g. 0.40 semantic action match, 0.30 ingredient compatibility, 0.20 temporal suitability, 0.10 sequence consistency. These are tunable heuristic rankings, not calibrated probabilities. Use transparent rules, and a small Bedrock semantic adjudication batch for ambiguous names/actions if needed. Initial thresholds illustrative only: top score >=0.75 and margin >=0.15; tune on development annotations; never use model self-confidence as measured accuracy.

Match types: `action_confirmed` (overlap), `instruction_before_action` (action follows), optional `action_before_instruction` (retrospective), `uncertain_match`, plus explicit `audio_only` and `visual_only` evidence states for unmatched events. Preserve unmatched events instead of deleting valid steps. Support multiple speech segments referring to one action, repeated ingredients, conditional instructions and missing speech. Keep alignment primarily chronological by actual cooking actions, but don't turn every motion into a recipe step. Do not force one-to-one matches if evidence indicates otherwise.

Unit tests: overlapping events, delayed action, repeated milk additions, conflicting ingredient, absent candidate, action before speech, negation, close-score ambiguity, timestamp bounds and idempotency.

### Bounded Strands re-look agent

Implement a real Strands Agent with typed tools scoped to a single authorized session:
- `get_candidate_events(event_id)`
- `inspect_frames(start_ms,end_ms,interval_ms)` — bounded dense extraction, returns frame IDs and observations.
- `get_transcript_window(start_ms,end_ms)` — exact evidence.
- `compare_candidate_evidence(event_id,candidate_ids)` — structured adjudication with references.
- `propose_alignment(event_id,visual_event_ids,reason,evidence_ids)` or structured abstention.

No shell, arbitrary URL, cross-session access, or unrestricted S3. Enforce tool argument validation, session boundaries, max two re-look rounds, max 24 new frames per uncertain event, max 3–5 uncertain events per video initially, wall-clock and model call budget. Use actual SDK-supported stop controls after checking installed version; enforce limits in application wrappers even if SDK lacks them. The agent cannot finalize links on its own: deterministic validator checks proposed evidence and matching rules. On exhaustion, return `uncertain_match` and `needs_review`, not invented precision. Persist actual tool calls, frame ranges, outcomes and durations for the UI; don't display hidden model reasoning. Measure agent contribution by running the same pipeline with and without re-look.

Gate: real video demonstrates one delayed match and one genuine re-look or abstention; all links trace to source timestamps.

## 7. Milestone M4 — recipe, cues and validation

### Cue cards

For addition or transition at t, choose an actual frame immediately before onset when visible (e.g. t−0.5 to t−2 seconds; never after onset), an action frame, and optional post-action frame. Verify chosen frame visually; if obstructed or missing, flag cue unavailable. Keep timestamp and source reference. Distinguish target visual cue (what to look for) from mere before frame (what happened to be visible). Preserve sensory words with original clip; never assert smell/taste/temperature inferred from images. A spoken cooking duration can be used if supported; an edited video's elapsed time is not automatically actual cooking time.

### Quantity policy

`quantity_status` = `stated`, `relative_estimate`, or `unspecified`. Stated values require original words with a supported number/unit; do not convert household spoons to grams/ml. A visual estimate is allowed only with a named visible reference and before/after evidence; prefer qualitative categories or rough ranges, not invented exact ratios. If angle, occlusion, container geometry, absorption or mixed ingredients undermine the estimate, use unspecified and preserve original phrase. Never infer absolute mass/volume, exact temperature or exact timing from appearance. Ask a targeted question when it matters: e.g., "How much milk did you add?" Do not auto-fill an answer. User edits carry separate provenance and never alter source transcript/frames.

### Recipe generation

Generate structured recipe from aligned records and unmatched valid evidence, not full unrestricted creative generation. Contract: title, source_session_id, language, ingredients, ordered steps, uncertainties, recipe_version. Each ingredient: canonical name, original phrase, quantity status/value/text/unit, relative reference if any, evidence IDs, review flag. Each step: id, action, short instruction, start/end ms, transcript/visual IDs, cue frame IDs, original spoken cue, cue kind, match type, review flag, reason, optional user correction. Store safe media keys, generate URLs at read time. No unsupported serving counts, nutrition, safety assurances or recommended cooking times.

Validator checks evidence existence, same-session references, supported quantity/units, numeric claims in ALL displayed text, pre-action frame ordering, timestamps and ingredient/step consistency. Schema alone cannot prove truth: compare normalized number/unit against original cited text or flag for review; use human evaluation for semantic truth and relative estimates. Remove/abstain unsupported claims rather than re-prompting until plausible. Preserve useful uncertain steps and disclose why. Save immutable AI result plus reviewed revision; evaluate untouched AI output only.

Gate: real video returns recipe and source jump works; adversarial unit tests reject fabricated grams/ml, times and invalid references; no invented exact quantity in development result.

## 8. Milestone M5 — premium product experience

Design language: warm ivory (#FFF8EC), deep cocoa (#302118), terracotta (#B94F32), saffron accents, restrained sage; accessible contrast, large mobile touch targets, responsive layouts, reduced motion. Serif headings (e.g., locally licensed font or system Georgia), clear sans body, editorial food photography only from consented sample or credited assets. No generic gradient SaaS dashboard, random stock cues, unnecessary animations, clutter or fabricated UI data.

Screens:
1. Landing: one promise, real hero recipe screenshot, "Upload a family recipe" and "Explore a recorded example". Cached example must be a genuine pipeline output labelled as such; never label fixtures as live.
2. Upload: file chooser/dropzone, Hindi/Hinglish indication, consent/retention notice, size limits and real progress.
3. Processing: actual stage status, retry/recover and safe messages; no fake percentages or indefinite spinner.
4. Recipe: desktop two-pane source video and recipe, mobile stacked. Click evidence to seek video. Each step shows original quote, cue image, instruction, quantity and visible uncertainty badge. One click opens before/action/after frames and alignment details. Unmatched data remains inspectable.
5. Clarification: ask one question at a time for critical gaps; save corrected value separately; show source vs user-confirmed status. Skip allowed.
6. Cook With Dadi: one step per screen, large cue image, replay original audio via timestamped video segment, next/previous and progress count. Optional timer only for an explicitly stated/user-entered time; no live computer vision or safety guarantees.
7. Evidence Lab: baseline vs full pipeline, no-agent ablation, alignment timeline, actual metric values and sample counts, honest failure cases, AWS services and trace summary. Hide metrics until measured, show "not evaluated" when missing.

Test at 375px width, desktop width, keyboard navigation, loading/error/empty states, video seek, and slow network. Keep demo and core recipe paths accessible without signup; protect private media and any expensive processing with appropriate access controls.

Gate: a new user can open a sample, find the next step, hear the original cue and inspect the evidence without assistance.

## 9. Milestone M6 — rigorous evaluation and differentiation

Create annotations independently of model outputs: major step/ingredient IDs, instruction-action links, event times, valid cue-frame windows, original quantities/units, cases where no estimate is possible. Use one development video and ideally two held-out videos, at least 10 labelled pairs per video when feasible. Report actual counts if fewer. Freeze matching thresholds/prompt versions before held-out runs. Obtain consent, do not publish raw private footage without permission.

Compare three arms on same inputs and frozen model settings:
A. Strong single-prompt baseline: same Nova model, video or timestamped frames plus transcript, asks for evidence, uncertainty, recipe schema and no invented numbers. Same source and evaluation rules; baseline gets no hand annotations or pipeline's intermediate labels. Let it output timestamps and retrieve closest source frames for scoring. If budgets differ, report model calls, input/output tokens (when exposed), time and estimated/observed cost. Optional video-only arm is illustrative, not primary.
B. Full structured pipeline, re-look disabled.
C. Full pipeline, real bounded re-look enabled.

Metrics (show numerator/denominator and per-video as well as aggregate):
- Step recall = correctly recovered annotated major steps / all annotated major steps. Also step precision to penalize invented steps.
- Alignment accuracy/recall = correct predicted links / all gold links; abstentions count as not correct. Precision = correct links / predicted non-abstaining links; report abstention rate and wrong links.
- Cue coverage = addition/transition steps with genuinely useful pre-action image / eligible annotated steps. Cue correctness judged against frame timing and visual state; separate availability from correctness.
- Hallucinated exact quantities = unsupported exact amounts (ingredient rows and instructions, deduplicated claims); target zero. Also report correct stated-quantity recall so blanking everything is not rewarded. Review questionable relative estimates separately; mark unsupported estimates wrong.
- Re-look gain = C vs B correct links and false links, with added cost/time. Report number of agent calls, resolved and unresolved cases.
- Latency end-to-end and per stage, model calls, tokens where available, cost estimate with date/region and actual billing if accessible. No made-up percentages or pricing.
- One or two consenting novice usability sessions: can they locate the right cue and next action, what remains confusing? Qualitative only, not population-level claims.

Aspirational targets (not measured claims): 0 invented exact quantities, >=85% step recall, >=80% alignment accuracy, >=80% cue coverage, successful two full real runs. If baseline equals or beats pipeline, show it, and explain where the product adds value; do not cherry-pick. If re-look doesn't improve accuracy, report cost/benefit and retain only if defensible. Store machine-generated metrics and annotation methodology in evaluation/results; distinguish mock tests, AWS smoke tests and human-reviewed outcomes.

Gate: reproducible evaluation command, real outputs and scored results with actual denominators; at least one documented failure case. If time prevents full held-out testing, label pilot results and limitations.

## 10. Reliability, security, deployment and CI

- Bounded retries with backoff for throttles/transient errors; no retries for invalid media or unauthorized access. Per-session locks/idempotency and stage caching keyed by media hash + model/prompt/config version; never share private artifacts across sessions.
- Separate local fixtures and live AWS mode, explicit mode indicator; no silent fallback to mock. Preserve source outputs and trace IDs with redacted logs. Use minimal IAM roles scoped to bucket prefixes, table, workflow and model resources. No secrets in git; .env.example placeholders only. Budget alarms are alerts not hard caps; enforce app quotas and operator-approved limits.
- Deploy infrastructure using SAM (review generated changeset first), static frontend via Amplify or S3/CloudFront if time and permission. Verify actual cloud API, CORS, signed URL playback, region/model access and deletion/retention. Local fallback is valid but document actual cloud vs local components. Document teardown command and resource cleanup.
- CI: backend unit tests using pytest and mocked AWS SDK calls; integration tests with explicit live credentials only when operator runs them; frontend typecheck/lint/build, Vitest or Playwright core flow with fixture backend; no secrets in logs. Tests cover media boundaries, malformed JSON, unsupported quantity, alignment ambiguity, re-look budget, session isolation, signed URL authorization, duplicate job, timeout/error and mobile evidence navigation. Run all and record actual results.
- Release gate: clean checkout instructions, no hardcoded secrets, real sample output with consent, all available tests/build passing or documented failures, functional end-to-end path, comparison reproducible, demo link tested signed out.

## 11. Four-day execution schedule (IST)

Planning before event: verify AWS Builder Center student status, register/check in as instructed, learn generic AWS tools, agree roles and review this planning document. No project implementation or project-specific tests before start.

| Date | Work | Hard checkpoint |
|---|---|---|
| Dec 17, 08:00–11:00 | M0 real model/access feasibility, repo, consented sample + annotations, baseline | Real outputs from AWS; model/region selected |
| Dec 17, 11:00–evening | M1 ingestion + media, M2 audio and vision in parallel | Typed events from actual upload |
| Dec 18, morning | M3 alignment + Strands re-look | Real trace and source links |
| Dec 18, afternoon/evening | M4 recipe + validator, connect basic UI | First complete upload-to-recipe path |
| Dec 19, morning | M5 cue experience, clarification, cooking mode | Responsive judge-ready UI |
| Dec 19, afternoon | M6 held-out evaluation and ablation; deployment smoke | Measured comparison and recorded failures |
| Dec 19, evening | Freeze scope; harden, CI, README, record initial demo | Feature-complete release candidate |
| Dec 20, morning | Fresh checkout, real end-to-end rerun, fix blockers only | Release gate |
| Dec 20, afternoon | Record/edit demo under 3 min, writeup, public repo checks | Submission package ready |
| Dec 20, by 20:00 | Submit early; verify confirmation and signed-out links | Buffer before midnight deadline |

If solo, timebox AWS deployment and UI extras, keep one orchestrator, do a small honest pilot rather than fake breadth. If team of four: A backend/cloud, B alignment/agent, C frontend, D recordings/evaluation/demo; agree typed contracts at kickoff and integrate daily. If two, combine A+B and C+D, share review. Stop adding features on Dec 19 evening regardless of number built.

## 12. Demo video — aim 2:45–2:55, not 3:00+

0:00–0:18 Real winter family cooking clip: "thoda doodh" or a genuine sensory cue; explain beginner problem.
0:18–0:40 Show actual uploaded file and real processing. Compress waiting with clear "processing time shortened" disclosure or label cached result from a prior real run.
0:40–1:15 Recipe UI: click cue, seek exact source moment, play original words; show a true supported/unsupported quantity case.
1:15–1:42 Show real timeline delayed instruction/action and actual Strands re-look tool trace, including abstention if appropriate.
1:42–2:05 Cook With Dadi mode and one clarification/correction.
2:05–2:35 Evidence Lab: real baseline and ablation, actual denominators and limitations; no fabricated improvement.
2:35–2:50 Show actual AWS integration (architecture + real service logs/output without secrets), close with emotional value.

Use readable captions, clean audio, real product recording. No slide-only demo. Show real AWS usage, not just logos. Public/unlisted YouTube link, under 3 minutes, test in signed-out browser. Public repo README should include problem, architecture, setup, model/region, environment variables, real evaluation methodology/results, limitations, AI tools used (Codex etc.), credits/licenses, privacy and demo link. Writeup maps to five criteria. Submit early.

## 13. Codex execution protocol

At each milestone: inspect repository state → list exact files to change → implement smallest vertical slice → run relevant tests and build → fix failures → update progress with commands/results and outstanding risks → commit within event. Do not spend cycles on speculative refactors. Ask operator only for essential external actions such as credentials, model access, consent or spending approval; use safe local defaults otherwise. Never claim a feature is done merely because it compiles. Distinguish implemented, tested with fixtures, tested against live AWS, deployed and evaluated.

First response when execution is authorized: summarize repo audit, M0 commands and assumptions, acceptance gates, and proceed with M0 safe implementation steps. Do not implement all milestones at once. Stop on real blockers; report exact command, error and fallback. Keep current milestone and next action in docs/PROGRESS.md so a new Codex session can resume.

**Final principle:** A beginner should know what to do, when to do it and why the system thinks that — with direct evidence from the family video or an explicit admission that it does not know.

## References and verification notes

- Original Andaaz Se v2.0 project documentation supplied by user (12 Dec 2026), sections 5–18. This plan retains its central cues/alignment/abstention concept but extends UX, contracts, validation and evaluation.
- Official event: https://www.wemakedevs.org/aws/winter ; rules: https://www.wemakedevs.org/aws/winter/rules
- Nova video/audio limits: https://docs.aws.amazon.com/nova/latest/nova2-userguide/using-multimodal-models.html
- Nova 2 Lite model details: https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-nova-2-lite.html
- Transcribe supported languages: https://docs.aws.amazon.com/transcribe/latest/dg/supported-languages.html
- Transcribe language identification: https://docs.aws.amazon.com/transcribe/latest/dg/lang-id-batch.html
- Strands SDK docs: https://strandsagents.com/latest/

Architecture, thresholds, model and schedule are recommendations, not verified project implementation. No AWS account, repo, team size, recordings or benchmark results were available to inspect when authoring this plan. Verify these in M0. Planning only; no project code created by this document.
