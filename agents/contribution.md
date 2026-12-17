# Contributing to Andaaz Se

Each contributor owns one workstream and works from its GitHub issue. The issue records the files, interfaces, dependencies and acceptance checks. Use separate branches and pull requests. Keep `main` runnable and integrate the smallest working slices first.

| Workstream | Owner | Primary area |
| --- | --- | --- |
| AWS and pipeline integration | Dewolf1 | `backend/`, service configuration and job execution |
| Recipe experience | Teammate 1 | `frontend/`, responsive upload, status, player and recipe |
| Evaluation and release verification | Teammate 2 | `evaluation/`, `tests/test_comparison.py`, release evidence and demo drafts |

The AWS owner owns the shared job and recipe interfaces. Changes that affect other workstreams go in a short issue or pull request comment before dependent work changes. The evaluator and UI can develop against clearly identified synthetic data while the AWS owner verifies the live path. Pipeline tests belong with the pipeline, UI tests belong with the UI, and cross-system checks belong with evaluation. Coordinate edits to shared files such as the lockfile and progress log.

## Start every Codex session from current main

Clone once, then open the repository root in Codex. Tell Codex the issue number and ask it to read `AGENTS.md` and this guide.

```sh
git clone https://github.com/Dewolf1/andaaz-se.git
cd andaaz-se
git status --short --branch
git fetch --prune origin
git switch main
git pull --ff-only origin main
git switch -c issue/2-recipe-experience
```

Use your issue number and branch name. To resume an existing branch, check for uncommitted work first and preserve it. Then update your branch:

```sh
git status --short --branch
git switch issue/2-recipe-experience
git fetch --prune origin
git rebase origin/main
```

If rebase reports conflicts, resolve them, stage the affected files, and use `git rebase --continue`. Use `git rebase --abort` to return to the starting state if resolution needs coordination. On a shared branch, coordinate history changes with everyone using it. If `main` has diverged, inspect the local commits before changing it.

## Test, push and open a pull request

```sh
uv sync --locked --python 3.12
uv run --locked python -m unittest discover -s tests -v
git diff --check
git status --short
```

Run relevant frontend or live checks when available and authorized. Stage specific files and commit. Fetch and rebase again before publishing. On the first push, use `git push -u origin HEAD`. On later pushes, use `git push`. If rebasing your own published issue branch rewrote its commits, check the remote changes and use `git push --force-with-lease` only on that branch. If the lease fails, inspect the remote commits before retrying.

Open a pull request targeting `main` and include `Closes #<issue>`, exact verification commands, and any remaining limitations. Ask a teammate to review before merging. After merge, return to `main` and pull with `--ff-only`.

## Keep evidence and history usable

Use AWS profiles and local configuration. Keep credentials, footage, consent records, raw model responses and private labels inside ignored storage or outside the repo. Permission for processing and permission for public examples are recorded separately. Label results as synthetic, fixture-tested, or live using observed evidence. Update `docs/PROGRESS.md` with the revision, test outcomes and remaining blockers when the workstream reaches an integration gate. Record consequential design choices in `docs/DECISIONS.md`.
