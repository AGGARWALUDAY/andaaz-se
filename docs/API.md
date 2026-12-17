# Local API contract

Run from the repository root with FFmpeg installed:

```sh
uv run --locked python -m backend.local_api
```

The service listens on `127.0.0.1:8765`. Run one process per data directory. The worker persists job state in SQLite and resumes interrupted jobs on restart. Files default to the ignored `private/local-api/` directory. Use this service on your own machine. For a Vite UI on loopback, proxy `/api` to `http://127.0.0.1:8765` and use relative URLs for requests and video.

| Method and path | Request and response |
| --- | --- |
| `POST /api/fixtures` | Empty body. Returns 202 with `id` and `status_url`. Queues the existing synthetic alignment run. |
| `POST /api/jobs` | Raw MP4 body with `Content-Type: video/mp4`. Returns the same 202 shape. Input limit is 150 MiB and five minutes. This branch checks media locally. A valid upload ends with `aws_processing_unavailable` while the live AWS adapter is pending. |
| `GET /api/jobs/{id}` | Returns `id`, `mode` (`fixture` or `upload`), `status` (`queued`, `processing`, `ready`, `failed`) and nullable `error`. Poll until terminal. |
| `GET /api/jobs/{id}/recipe` | A ready job returns `mode`, `media_url`, `recipe` and `alignment`. Recipe follows `evaluation.protocol.Prediction`. A non-ready job returns 409. |
| `GET /api/jobs/{id}/media` | Ready fixture MP4 with support for a single forward byte range. |

Each POST queues a new job. Avoid automatic POST retries at this stage. Unknown job IDs return 404. Error responses use `{"error":"code"}`.

Render the `fixture` mode as synthetic. Its blank MP4 carries the playback clock for authored timestamps. Recipe steps expose independently nullable `speech_ms`, `action_ms`, `cue_ms` and `cue_description`. Convert milliseconds to seconds when setting the player's `currentTime`. Match decisions are in `alignment`, including `uncertain_match`. The fixture worker writes the evaluator's `events.json`, `upstream.json`, `no-agent.json` and `report.json` into `private/local-api/{id}/fixture/`.
