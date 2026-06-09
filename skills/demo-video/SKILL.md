---
name: demo-video
description: Record, inspect, and iterate on authenticated Tilt or InvestOS demo videos. Use when the user asks for a video, recorded demo, browser proof, "show me in action", or video check of Tilt UI/runtime behavior, especially flows that need local dev server auth, bearer tokens from ~/.config/investos/auth.json, Playwright automation, loading/jank/layout-shift analysis, or post-recording issue triage.
---

# Tilt Demo Video

Use this skill to produce or analyze demo videos against the real authenticated
product flow. The job is not done when recording succeeds. The job is done when
the recording has been inspected and the final answer matches the user's ask:
successful proof when they asked for proof, or evidence-backed findings when
they asked for analysis.

## Dependency Check

1. Check whether the Playwright skill is installed before planning a recording:

```bash
CODEX_HOME="${CODEX_HOME:-$HOME/.codex}"
test -f "$CODEX_HOME/skills/playwright/SKILL.md" &&
  test -x "$CODEX_HOME/skills/playwright/scripts/playwright_cli.sh"
```

2. If it is installed, use the `playwright` skill and its wrapper script for
   browser automation and artifacts.
3. If it is missing, tell the user the Playwright skill is required for this
   workflow and guide them to install it with `$skill-installer`, then restart
   Codex so the skill is discovered. Do not improvise a weaker video workflow
   unless the user explicitly accepts that tradeoff.

Do not vendor or duplicate the Playwright skill in this repo. Keep this skill
focused on Tilt-specific auth, demo discipline, and review expectations.

## Scenario Contract

Before starting the browser, write a compact checklist:

- page or route under test,
- user action to record,
- expected visible result,
- auth surface used,
- evidence to collect: video, screenshot, console, layout shifts when relevant,
  and run/session evidence when the flow starts a Tilt runtime run.

If the user asks for loading, streaming, runtime behavior, UI ordering, or
"jank", define a small scorecard before recording. Include the route, viewport,
video duration, console errors, page errors, final URL, and any layout-shift
metric or runtime run id that will decide the result. Do not turn one demo
phrase such as "hello world" into a product invariant.

## Auth Gate

Run this gate before the user walks away for any authenticated Tilt or InvestOS
demo.

1. Check the file auth token:

```bash
AUTH_FILE="${INVESTOS_AUTH_FILE:-$HOME/.config/investos/auth.json}"
node -e '
const fs = require("fs");
const file = process.argv[1];
const raw = fs.readFileSync(file, "utf8");
const auth = JSON.parse(raw);
if (!auth.accessToken) throw new Error("missing accessToken");
const parts = auth.accessToken.split(".");
if (parts.length >= 2) {
  const payload = JSON.parse(Buffer.from(parts[1], "base64url").toString());
  const minValidMs = Date.now() + 5 * 60 * 1000;
  if (payload.exp && payload.exp * 1000 <= minValidMs) {
    throw new Error("accessToken expired or expires within 5 minutes");
  }
}
console.log("auth file ok");
' "$AUTH_FILE"
```

2. If the check fails, run the repo script from the monorepo root:

```bash
yarn tilt:auth:file
```

3. Tell the user to complete the browser auth flow now. Wait for the script to
   finish, then rerun the auth check.
4. Treat every bearer token from the auth file as secret, regardless of local,
   staging, or production target. Do not paste tokens into the final report or
   intentionally preserve them in transcripts, traces, or artifacts. Redact
   JWT-like strings before any artifact is shared or retained beyond the local
   task need.
5. Use the token only at point of need, such as direct HTTP probes or browser
   session setup. Temporary helpers belong under `tmp/` and must not be
   committed.
6. Clean temporary auth artifacts created for the demo, but do not delete
   `~/.config/investos/auth.json`.

## Dev Server

Default to the repo's root dev script. In this monorepo, `yarn dev` is the
entrypoint that prepares the web app and related watchers. Do not bypass it with
`next dev` unless you have a specific reason and have checked the required env
loading.

Start from the active worktree root on an unused port:

```bash
PORT=3011 yarn dev
```

If the requested/default port is already used, choose another port. Do not kill
another worktree's server. Verify the serving process before trusting the page:

```bash
lsof -nP -iTCP:3011 -sTCP:LISTEN
PID=$(lsof -nP -iTCP:3011 -sTCP:LISTEN -t | head -n1)
ps -p "$PID" -o pid,ppid,command
lsof -a -p "$PID" -d cwd -Fn
```

The cwd must be the active worktree or a child process launched from it. If it
is not, change ports or restart from the correct worktree.

## Demo Loop

1. Define the scenario and visible pass criteria in one compact checklist.
   Include the exact page, user action, expected visible result, and any state
   that must be seeded.
2. Start the dev server with the root `yarn dev` command above. Verify the
   serving process cwd before trusting the page.
3. Drive the flow with Playwright. Store screenshots, videos, reports, and
   optional review artifacts under `output/playwright/`.
4. Record the smallest video that proves the relevant behavior. Prefer a real
   user flow over synthetic component-only proof unless the user requested a
   component demo.
5. Inspect the captured video before delivery.
   - For short videos, watch the whole clip.
   - For animation, scrolling, streaming, loading, or timing-sensitive demos,
     inspect the critical moments closely and use frame extraction or repeated
     playback only when the demo scope needs it.
   - For simple state demos, a full visual pass plus spot checks is enough.
6. If the user asked for a successful demo/proof and the video reveals a real
   bug that blocks that proof, fix it before presenting the final demo. Add or
   update regression coverage when the bug is code-level and testable. Then
   rerun validation and record again.
7. If the user asked for analysis, a video check, jank/layout-shift review, or
   diagnosis, report the issue with evidence and do not patch unless the user
   asks for the fix.
8. If the video reveals a known limitation that should not be fixed in the
   current task, label it clearly and ask whether to fix or ship the failing
   repro. Do not present it as a successful demo.

## Recording Guidance

Use the Playwright skill's workflow and wrapper for navigation, screenshots,
video capture, traces, snapshots, and browser inspection. Choose selectors and
interactions from the actual scenario under test. Do not assume the demo is
prompt-based, chat-based, or tied to a specific route unless the user asks for
that.

For authenticated captures, load `~/.config/investos/auth.json` only at point of
need, set browser auth state as needed for the target surface, and avoid writing
tokens into repo files. Keep raw Playwright traces off by default for
authenticated demos; enable a trace only when it is necessary for diagnosis and
label it as local auth-bearing evidence.

If the flow submits a prompt and starts an InvestOS/Tilt runtime run, inspect
run/session evidence in addition to the video. Use local Postgres or
`skills/investos-runtime-test-loop/scripts/run_investos_chat_probe.py` when the
UI is not the evidence source. Passing means the emitted run/session evidence
matches the product behavior, not just that the final screen looked right.

## Overfit Check

Before patching a prompt, skill, runtime contract, or UI because of a recorded
demo, name the product invariant and owning layer:

- product invariant: what should generally be true for users,
- owning layer: skill/prompt, runtime/session store, CLI/tool contract, catalog
  schema, or UI host,
- trace-specific anchors avoided: exact prompt text, ids, tickers, timestamps,
  or one-off local state,
- adjacent cases not tested and residual risk.

This keeps demo-driven fixes from becoming trace-specific recipes.

## Validation

Run validation that matches the changes made during the demo loop:

- UI-only or seed-only demo: verify the browser flow and any seed/reset script.
- Code changes: run focused tests, file rules, and the repo's requested pre-PR
  command when feasible.
- Runtime behavior: inspect the relevant run/session evidence in addition to
  the browser video.

If a validation command fails, show the error before attempting fixes.

## Final Report

Include:

- the video artifact path,
- the scenario proven by the video,
- auth/dev-server evidence without secrets,
- issues found while watching the video, and whether they were fixed or only
  reported based on the user's ask,
- validation commands run,
- remaining gaps or checks not run.

Do not leave needed dev-server sessions running after the task is complete.
Do not leave temporary helper files, stale browser sessions, or accidental
failed-recording artifacts behind unless they are explicitly part of the final
evidence package.
