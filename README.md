# Andaaz Se

Andaaz Se is being built to preserve a family cook's words and the visible moment a beginner should look for. The current M0 deliverable prepares and checks human annotations for the first consented cooking recording. The live AWS feasibility run is pending. See [progress](docs/PROGRESS.md) for the evidence behind that status.

## Reproduce the offline checks

Install uv and FFmpeg (including ffprobe), then run from this repository:

```sh
uv sync --locked --python 3.12
uv run --locked python -m unittest discover -s tests -v
```

The tests use a temporary synthetic black video with silent audio and static SDK service definitions. They need no AWS account. The lockfile pins the Python packages. The hosted CI workflow runs these same tests on pushes and pull requests.

## Label a development recording

After consent, place the event-recorded source in the ignored `private/` directory. Make the directory locally if needed. Begin with an unedited copy so the reviewer and the pipeline will use the same playback clock.

```sh
uv run --locked python -m evaluation.annotations prepare private/dev.mp4 private/dev.labels.json
```

This creates a blank JSON sheet with the file's SHA-256 digest and playback duration. Generate a local review page from that sheet:

```sh
uv run --locked python -m evaluation.annotations edit private/dev.mp4 private/dev.labels.json
```

Open the printed file URL in a browser. Play or seek the source, mark the start and end, and add the cook's exact words or a visible action. Link related observations and record a pre-action cue window when visible. Download the edited JSON and keep it in the private folder. The page is a snapshot, so reopen the **downloaded JSON** with the edit command to resume. Each generated HTML file also contains private labels and belongs beside the recording. To validate your work, pass the downloaded JSON path to the check command below.

| Field | What the human reviewer records |
| --- | --- |
| `speech` | One object per relevant utterance with a unique `id`, the original words in `description`, and `interval` containing `start_ms` and `end_ms`. Include sensory cues. |
| `actions` | One object per visible occurrence with its own `id`, literal `description` and `interval`. Add a `cue_window` with the same bounds format only when the relevant state is visible in the same shot before onset. Optionally record an original `quantity_phrase` attributable to this action. |
| `links` | Pairs of `speech_id` and `action_id` for observed associations. Keep repeated additions distinct. More than one utterance can point to an occurrence. Leave unmatched observations in their respective lists. |
| `limitations` | Short notes on occlusion, edits, inaudible words and genuine uncertainty. |

```sh
uv run --locked python -m evaluation.annotations check private/dev.mp4 private/dev.labels.json
```

The check validates file identity, timing bounds, cue ordering and links. The reviewer determines whether a cue or link is actually correct. Keep private media, transcripts, labels and raw outputs under `private/`. Record publication permission separately before releasing a sample.

## Project references

The [master plan](docs/MASTER_PLAN.md) and the early entries in the [decision record](docs/DECISIONS.md) are pre-event planning materials. Implementation began on 17 December 2026 after the opening. Codex assisted with the M0 environment, annotation helper, checks and documentation.

## Compare the baseline and the no-agent pipeline

The [evaluation guide](evaluation/README.md) covers frozen input preparation, capture of both arms, offline scoring, human review and pooling across recordings. The test suite exercises both paths with synthetic fixtures.

## Contributing

Use the [contribution guide](agents/contribution.md) and the workstream assigned in GitHub Issues.
