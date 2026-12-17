# Andaaz Se recipe player

Run `uv run --locked python -m backend.local_api` from the repository root. In this directory with Node 22.19 or compatible, run `npm ci` then `npm run dev`. Open http://127.0.0.1:5173. Both development and preview proxy /api to the loopback worker on port 8765.

The initial synthetic job uses a silent five-second MP4. The kitchen illustration is decorative. The player seeks the worker's timestamps even when the illustration stays still. Uploads use the original video and available cue images. With AWS off, valid uploads end in a processing-unavailable message. See [the API contract](../docs/API.md) before enabling live processing. Leaving the screen stops polling but does not cancel a queued job.

Speech excerpts come from linked ingredient phrases and speech-only instructions. The API omits the full transcript and step-level candidate IDs, so uncertain matches are flagged across the recipe. Missing speech or action times disable the corresponding button.

## Browser checks

Use a local worker with AWS disabled. This check creates synthetic jobs and uploads a generated silent clip. It simulates a successful upload with intercepted responses after exercising the real worker failure path. Screenshots go under output/playwright.

```sh
npm run typecheck
npm run build
mkdir -p output/playwright
ffmpeg -loglevel error -f lavfi -i color=size=320x180:duration=1 -f lavfi -i anullsrc -shortest output/playwright/sample.mp4
npx --yes --package @playwright/cli playwright-cli open about:blank --browser chrome
npx --yes --package @playwright/cli playwright-cli run-code --filename browser-check.js
```
