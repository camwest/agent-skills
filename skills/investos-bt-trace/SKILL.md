---
name: investos-bt-trace
description: Inspect Braintrust traces for the Tilt/InvestOS `InvestOS Runtime` project using the `bt` CLI. Use when the user pastes a Braintrust URL, asks why an InvestOS Braintrust eval or runtime trace failed, asks to walk through an InvestOS Braintrust trace, or needs to understand Braintrust span/log shape before deciding what deeper runtime, Supabase, or repo investigation is needed.
---

# InvestOS Braintrust Trace

Use this skill to get reliable access to Braintrust trace data and understand
the shape of an `InvestOS Runtime` trace. Do not turn this into a fixed
diagnosis template; answer the user's current question from the trace evidence.

## Setup Check

Before relying on Braintrust data, verify the local `bt` CLI is available and
authenticated:

```bash
command -v bt
bt status
bt projects list --json | jq 'if type=="array" then [.[] | select(.name=="InvestOS Runtime") | {id,name}] else . end'
```

If `bt` is missing or unauthenticated, tell the user to install/authenticate it
before continuing. For new developer setup, the expected project is:

```text
Project: InvestOS Runtime
Project ID: <braintrust-project-id>
```

## Open a Trace

Braintrust URLs for this project commonly contain:

- `r`: root trace/span id
- `s`: selected span id
- project path like `InvestOS%20Runtime`

Prefer passing the project explicitly instead of relying on URL parsing, because
encoded project names can fail in some `bt view --url` paths.

```bash
ROOT_TRACE_ID="..."
bt view trace \
  --project "InvestOS Runtime" \
  --trace-id "$ROOT_TRACE_ID" \
  --json \
  --non-interactive \
  --limit 200
```

When the URL includes a selected span id, find the matching row in the trace
JSON. Braintrust distinguishes the row `id` from the span's `span_id`; `bt view
span --id` expects the row id.

```bash
SELECTED_SPAN_ID="..."
bt view trace --project "InvestOS Runtime" --trace-id "$ROOT_TRACE_ID" --json --non-interactive --limit 200 |
  jq --arg s "$SELECTED_SPAN_ID" '.items[] | select(.span_id == $s) | {id, span_id, root_span_id, input, output, error, metrics, metadata, scores}'
```

Fetch the full selected row only if the trace preview is insufficient:

```bash
ROW_ID="..."
bt view span --project "InvestOS Runtime" --id "$ROW_ID" --json --non-interactive
```

## Understand the Shape

Inspect enough structure to answer the user's question, then stop. Useful fields
usually include:

- `id`: Braintrust row id, used by `bt view span --id`
- `span_id` and `root_span_id`: trace tree identifiers from URLs and span parents
- `span_parents`: parent chain for ordering/nesting
- `input`, `output`, `error`: payload evidence
- `metadata`, `metrics`, `scores`: eval/runtime context, timing, cost, scoring
- `created`: event ordering

Use `jq` to inspect the available fields and preview payloads before pulling
large span bodies:

```bash
bt view trace --project "InvestOS Runtime" --trace-id "$ROOT_TRACE_ID" --json --non-interactive --limit 20 |
  jq '{count:(.items|length), keys:(.items[0]|keys), previews:[.items[] | {id, span_id, root_span_id, created, input:(.input|tostring|.[0:160]), output:(.output|tostring|.[0:160]), error:(.error|tostring|.[0:160])}]}'
```

## Compose With Other Skills

Keep this skill distinct from internal Tilt trace inspection:

- Use `trace-viewer` for Tilt admin traces in Supabase, especially
  `/admin/traces/<conversationId>`, `index_messages`, and system prompt records.
- Use `investos-runtime-test-loop` when Braintrust evidence points to a runtime
  behavior that needs local DB evidence, a repro run, or a code patch.
  A generic chat probe is sufficient when the question is runtime
  interpretation, tool choice, command contract, or final UI payload; embed the
  relevant room/thread packet and inspect persisted tool/UI evidence. Use the
  room submit path only when the suspected bug depends on submit transport,
  room routing, message anchoring, or submit-specific state.
- Use the generic `braintrust` skill, if available, for broader Braintrust CLI,
  SQL, project, prompt, or docs workflows outside this InvestOS trace shape.

Do not add or maintain wrapper scripts for Braintrust trace reads. Use `bt`
directly so the workflow stays close to the supported CLI surface.
