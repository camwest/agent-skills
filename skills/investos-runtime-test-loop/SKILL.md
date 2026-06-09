---
name: investos-runtime-test-loop
description: Investigate and fix InvestOS/Tilt MCP run or session behavior with evidence-first local repro loops and multi-case probe matrices. Use when the user reports odd agent output, UI rendering order, workflow progress, guidance-plugin behavior, persistent skill behavior, system prompt issues, CLI/tool-contract problems, or runtime session bugs and expects Codex to inspect traces or local DB evidence, form a hypothesis, patch the right layer, then validate with original, adjacent-positive, and counterexample/degraded local runs instead of one-shot prompt edits.
---

# InvestOS Runtime Test Loop

Use this skill to debug dynamic InvestOS agent behavior without guessing from a
screenshot alone. The job is to connect evidence, hypothesis, patch, and a fresh
run matrix.

## Required Reference Pass

Before answering, patching, or proposing a repro plan, inspect this skill's
supporting files and any task-specific references they imply. Do not rely on
`SKILL.md` alone.

Minimum pass:

1. List the files under `skills/investos-runtime-test-loop/`.
2. Read `references/runtime-loop-contract.md`; follow its definition of done.
3. Read `references/prompt-patch-validation.md` before changing prompts, skills,
   guidance plugins, or tool contracts.
4. Read `scripts/run_investos_probe_matrix.py` before validating a patch.
5. Read `scripts/run_investos_chat_probe.py` before using or recommending the
   probe loop; verify whether it actually covers the surface being discussed.
6. Read `agents/openai.yaml` if invoking, editing, or reasoning about the
   packaged skill/agent interface.
7. Report which references were read and whether the existing helper covers the
   requested repro. If it does not, say so before proposing evidence.

For room/thread runtime bugs, the generic chat probe can be sufficient when the
behavior under test is the runtime's interpretation, tool use, or UI payload
rather than the room submit transport itself. Embed a realistic room/thread
context packet in the probe prompt, seed any required local room/profile rows,
and verify the persisted `agent_trace_assistant_<run_id>` tool transcript plus
`ui_append` evidence. Use the room submit path or an existing room run only when
the bug depends on room routing, message anchoring, or submit-specific state.

## Loop Contract

Do not stop at a prompt-only patch or a single local probe unless the user
explicitly limits scope or nearby cases are not runnable. A passing loop needs a
compact evidence ledger: original evidence, owning layer, patched boundary,
matrix cases, run ids, pass/fail/warn results, and residual risk.

Use expected patterns as invariant checks, not golden transcripts. Prefer
`must_contain`, `must_not_contain`, `tool_must_not_contain`, `required_events`,
`forbidden_warnings`, and `max_counts` over exact final-answer matching.

## Loop

1. Establish the exact evidence source.
   - Prefer local Postgres run/session data, `agent_run_events`, `ui_append`, trace
     URLs, CLI output, screenshots, and the actual chat/run URL.
   - If the user gives a localhost URL, verify the serving process cwd with
     `lsof` before trusting it.
   - If port `3000` is already used by another worktree, start this worktree on
     another port. Do not kill another process.
2. Reconstruct what the agent actually saw.
   - Query the run, session, conversation state, context refs, warnings, tool
     calls, and final `ui_append` events.
   - For command-choice or orchestration bugs, inspect the persisted assistant
     tool parts in `index_messages` for `agent_trace_assistant_<run_id>`;
     `agent_run_events` may summarize the run while `index_messages` preserves
     the actual command/input and output needed to verify ordering, polling,
     flags, and batching.
   - Treat warnings such as `no_installed_workflow_catalog` as first-class
     evidence; a bad run may be a setup/auth/profile issue rather than a bad
     prompt.
3. Classify the intervention layer before editing.
   - Guidance plugin skill: product workflow judgment, setup gates, ordering
     principles, CTA ownership.
   - Persistent/shared skill: reusable rendering or runtime behavior across
     plugins.
   - System/runtime prompt: global agent contract or orchestration behavior.
   - Catalog/schema/UI host: affordance missing, invalid prop shape, rendering
     invariant.
   - CLI/tool contract: command help, flags, examples, or output makes the
     wrong behavior easy.
   - Runtime/session/store: auth, profile install, context refs, event
     persistence, cancellation, or trace wiring.
4. Patch the smallest layer that explains the evidence.
   - Prefer principles over over-specified one-off orders.
   - Avoid deterministic host shortcuts unless the invariant belongs in code.
   - Preserve the model's degrees of freedom where the choice should be
     contextual.
   - For prompt/tool-contract work, separate product intent, operation
     selection, primitive boundaries, and transport shape. A good prompt can
     name stable primitives without pasting a full trace-specific recipe.
   - Before accepting the patch, run the overfit check below.
5. Run a fresh local reproduction.
   - Use a dev server from the worktree under test, not whichever server is on
     `localhost:3000`.
   - Recreate required local state deliberately: profile row, guidance profile
     installation, brokerage/portfolio reset, or starter context refs.
   - Drive the API directly when UI inspection is unnecessary.
   - Prefer `run_investos_probe_matrix.py` for post-patch validation. It checks
     that the localhost server cwd is under the current checkout by default;
     treat a cwd mismatch as invalid evidence, not as a warning to narrate
     around. Include the original failing case, an adjacent positive, and an
     adjacent counterexample or degraded-data case. If only one case is run,
     explain why.
   - For room/thread runtime behavior that does not depend on submit transport,
     run multiple `run_investos_chat_probe.py` variants with embedded room
     packets: the original failing scenario, an adjacent positive that should
     take the same path, and a nearby counterexample or degraded-data case.
6. Inspect the new evidence and decide.
   - Passing means the emitted run/session evidence now matches the product
     behavior, not just that tests passed.
   - For prompt or guidance behavior, pass only when the persisted tool
     transcript shows the intended command choice, sequencing, batching,
     polling, flags, and output handling. A successful final UI is not enough
     when the bug was how the agent used tools.
   - If the run is invalid because setup was wrong, fix setup and rerun before
     judging the patch.
   - If the model still makes a plausible but wrong choice, refine the
     principle at the layer that caused that choice.
   - For latency or token work, compare the persisted trace metrics across
     variants: duration, total tokens, turns, tool count, help/example calls,
     broad discovery calls, and command errors. Extra helper or error turns can
     re-feed a large runtime context and dominate token usage even when the
     final answer succeeds.

## Empirical Prompt Optimization

Use this when the issue is extra tool work, slow runs, or high input tokens.

1. Define a compact scorecard before editing.
   - Include run id, prompt variant, duration, total tokens, output tokens,
     turn count, bash/read counts, and bad-pattern counts.
   - Bad patterns should match the bug: root or group help, `--example`, broad
     research/discovery, generated catalog reads, Link reads, command errors,
     retries, duplicate polling, or unnecessary raw queries.
2. Change one behavioral boundary at a time.
   - If a model calls broad help, the missing invariant is usually operation
     selection.
   - If it guesses unsupported flags, the missing invariant is usually the
     primitive boundary.
   - If it sends valid fields through the wrong interface, the missing
     invariant is usually the transport contract.
3. Do not optimize by adding opaque labels.
   - Avoid phrases like "editor equivalent" unless the model has been taught
     exactly what that means in the same prompt. Opaque shorthand wastes input
     tokens and can create false confidence.
4. Prefer generalizable specificity.
   - Good: "`tilt create` only bootstraps the draft target; `universe evaluate`
     owns filter, score, and top-N as one JSON input."
   - Bad: "For AI top 20, run exactly these two commands."
   - The first names a reusable primitive boundary and transport shape; the
     second is a trace-specific recipe.
5. Rerun before judging.
   - A successful final UI is not enough. Inspect persisted tool parts to prove
     the model avoided the unwanted path.
   - If one patch removes a broad-discovery call but introduces a schema probe
     or command error, keep iterating from that evidence instead of declaring
     the prompt fixed.

## Overfit Check

Do this before and after patching prompt, skill, or routing behavior.

1. Name the invariant in product terms.
   - Good: "advisor commands are org/client/account scoped; personal FIRE
     portfolio requests should use personal portfolio surfaces first."
   - Bad: "when the user says no trade rule for VTI, do not call advisor."
2. Identify the owning layer.
   - If the rule is about which product surface may be used, prefer system or
     runtime prompt.
   - If the rule is about a workflow's judgment, prefer that guidance plugin
     skill.
   - If the rule is about confusing CLI affordances, improve the CLI help or
     command contract.
3. Look for trace-specific anchors.
   - Treat hard-coded tickers, org/client/account ids, conversation ids, exact
     user phrasing, or a single command name as overfit warning signs unless
     they represent the real invariant.
   - A command name can be safe when it is the stable product primitive. Pair it
     with the reason and boundary it owns, not with a one-off full invocation.
4. Check nearby cases.
   - Original failing case: the trace or prompt that reproduced the bug.
   - Adjacent positive: a semantically similar request that should take the
     same path.
   - Adjacent counterexample: a request that should still take a different
     valid path, such as an explicit advisor/client/org request.
   - For token optimization, compare nearby cases numerically. The best prompt
     is the one that preserves the intended path with fewer turns and fewer
     bad-pattern tool calls, not the one that merely "sounds" less overfit.
5. Preserve useful model freedom.
   - The patch should narrow unsafe surface choice, ordering, mutation, or
     rendering behavior without scripting every step of a valid workflow.
   - Preserve naming, phrasing, and harmless presentation freedom. Constrain
     product surface choice, command family, state ownership, transport shape,
     and validation requirements.
6. Report residual risk.
   - If only the original case was retested, say that. If adjacent cases were
     reasoned about but not run, say that too.
   - Distinguish "not run" from "failed" and "not applicable." A counterexample
     can be reasoned about when running it would mutate state or spend too much,
     but say that explicitly.

## Prompting Principle

When changing prompts or skills, prefer explaining the reason behind the desired
behavior rather than adding only narrow command examples. This tends to
generalize better across nearby situations. See Anthropic's "Teaching Claude
why": https://www.anthropic.com/research/teaching-claude-why

## Local Commands

Use repo instructions first. In `frontend`, local Postgres is:

```bash
postgresql://postgres:postgres@127.0.0.1:54322/postgres
```

Extract persisted assistant tool parts for a run:

```bash
RUN_ID=...
psql postgresql://postgres:postgres@127.0.0.1:54322/postgres -X -A -t -c \
  "select content from index_messages where id = 'agent_trace_assistant_${RUN_ID}';" |
  jq -r '.parts[] | select(.type|startswith("tool-")) | [.type, (.input.command // .input.cmd // .input.path // ""), ((.output // "") | tostring | gsub("\n"; "\\n") | .[0:300])] | @tsv'
```

Compare trace metrics for a small run set:

```bash
RUNS="'<run_id_1>','<run_id_2>'"
psql postgresql://postgres:postgres@127.0.0.1:54322/postgres -X -A -F $'\t' -P pager=off -c \
"select r.id,
        round(extract(epoch from (r.finished_at-r.started_at))::numeric,1) as duration_s,
        (m.content->'metadata'->'result'->'data'->>'totalTokens')::int as total_tokens,
        (m.content->'metadata'->'result'->'data'->>'outputTokens')::int as output_tokens,
        (m.content->'metadata'->'result'->'data'->>'numTurns')::int as num_turns
 from agent_runs r
 join index_messages m on m.id='agent_trace_assistant_'||r.id::text
 where r.id::text in (${RUNS})
 order by r.started_at;"
```

Count common bad-pattern tool calls:

```bash
for r in <run_id_1> <run_id_2>; do
  psql postgresql://postgres:postgres@127.0.0.1:54322/postgres -X -A -t -P pager=off -c \
    "select content from index_messages where id='agent_trace_assistant_${r}'" |
  jq -r --arg r "$r" '
    [.parts[] | select((.type // "") | startswith("tool-"))] as $tools |
    [$r,
     ($tools | length),
     ($tools | map(select(.type == "tool-bash")) | length),
     ($tools | map(select(.type == "tool-read")) | length),
     ($tools | map(select((.input.command // "") | test("(^| )investos --help|investos [a-z-]+ --help|--help"))) | length),
     ($tools | map(select((.input.command // "") | test("--example"))) | length),
     ($tools | map(select((.input.command // "") | test("investos themes|research"))) | length),
     ($tools | map(select((.output // "") | tostring | test("Request failed|Invalid request|Error:"))) | length)]
    | @tsv'
done
```

Start a dev server from the active worktree on an unused port:

```bash
PORT=3011 yarn dev
```

Verify which worktree serves a port:

```bash
lsof -nP -iTCP:3011 -sTCP:LISTEN
PID=$(lsof -nP -iTCP:3011 -sTCP:LISTEN -t | head -n1)
ps -p "$PID" -o pid,ppid,command
lsof -a -p "$PID" -d cwd -Fn
```

Seed local prerequisites only when evidence shows they are missing. For
example, a bearer-token user may need a `user_profiles` row and an enabled FIRE
guidance installation before a workflow ref can resolve.

## Helper Scripts

Prefer the matrix helper after patching. It runs cases through
`run_investos_chat_probe.py`, extracts fresh run ids, queries local Postgres, and
scores invariant-shaped expectations:

```bash
python3 skills/investos-runtime-test-loop/scripts/run_investos_probe_matrix.py \
  --case-file /tmp/investos-runtime-cases.json \
  --port 3011
```

Use `--dry-run` to check commands without calling the local runtime. Warnings
exit nonzero by default; use `--allow-warnings` only during exploration. Use
`--allow-failures` only when collecting baseline failures before a patch.
Run the matrix helper from the worktree under test. Use `--server-cwd-prefix`
when the expected checkout root differs from `$PWD`; use
`--skip-server-cwd-check` only when intentionally validating another checkout.

Use `scripts/run_investos_chat_probe.py` from a `frontend` worktree to run
the HTTP chat loop and print the run id plus any `ui_append` events:

```bash
python3 skills/investos-runtime-test-loop/scripts/run_investos_chat_probe.py \
  --port 3011 \
  --prompt "Help me set up my first portfolio." \
  --fire-first-portfolio-setup \
  --include-intro-ref
```

For room-packet probes where the runtime is expected to pass
`--source-run-id "$INVESTOS_RUNTIME_RUN_ID"` with a thread id, first seed the
room, thread, and source message rows. Then pass the seeded ids so the helper
links the live chat run into `index_thread_tilt_runs` while the stream is still
running:

```bash
python3 skills/investos-runtime-test-loop/scripts/run_investos_chat_probe.py \
  --port 3011 \
  --prompt "$(cat /tmp/room-packet-prompt.txt)" \
  --link-thread-id <thread-id> \
  --link-source-message-id <source-message-id>
```

The single-probe script intentionally does not patch code. Use it for
exploration or for one case inside a larger matrix; it is not sufficient
post-patch validation for prompt/runtime behavior by itself.

## Braintrust Eval Loop

Use the code-defined FIRE onboarding eval when you want a repeatable multi-turn
runtime trace plus Braintrust scoring, not just a one-off probe:

```bash
yarn investos:eval:fire-onboarding:seed
INVESTOS_EVAL_TARGET_URL=http://localhost:3011 \
  yarn investos:eval:fire-onboarding
```

The eval fetches scenarios from the Braintrust dataset, drives the local
`/api/investos/chat` runtime, reads local Postgres evidence, and scores the
session from the resulting trace. It is local-only by design for the first
slice because it depends on local DB evidence. The eval config loads `.env.local`
before falling back to the shell environment.

## Reporting

Report:

- the evidence source and whether the tested server belonged to the active
  worktree,
- the hypothesis and layer patched,
- the matrix cases, expected invariant checks, pass/fail/warn result, and run id
  for each case,
- the overfit analysis: invariant, owning layer, trace-specific anchors avoided,
  adjacent cases tested or not tested, and residual risk,
- the empirical scorecard when optimizing tokens or latency: old/new run ids,
  duration, token count, turn count, tool count, and bad-pattern calls,
- the fresh run id and emitted UI/component order or relevant trace finding,
- validation commands run,
- any local state changes made for the repro.
