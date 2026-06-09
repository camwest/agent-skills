# Runtime Loop Contract

Read this before editing runtime prompts, skills, tool contracts, guidance
plugins, or UI/session behavior. The goal is a repeatable evidence loop, not a
plausible one-shot fix.

## Definition of Done

A runtime behavior fix is not done until the agent can point to comparable
post-patch evidence:

1. Name the original evidence source: run id, trace, screenshot, local DB rows,
   CLI output, or exact prompt.
2. Reconstruct what the runtime saw before editing when that evidence exists.
3. Classify the owning layer before patching.
4. Patch one behavioral boundary at a time.
5. Run a fresh local matrix, not just one happy-path prompt:
   - original failing case,
   - adjacent positive that should take the same path,
   - adjacent counterexample or degraded-data case that should preserve a
     different valid path or fail cleanly.
   - The matrix helper rejects a localhost listener whose cwd is outside the
     current checkout by default. A wrong-checkout server invalidates the run.
6. Inspect persisted evidence for each case:
   - `agent_runs.status`,
   - `agent_run_events` counts and warnings,
   - `ui_append` payloads,
   - `index_messages` row `agent_trace_assistant_<run_id>` for actual tool
     commands, inputs, outputs, sequencing, and errors.
7. Report run ids, pass/fail/warn by case, validation commands, and residual
   risk.

If a matrix case is not runnable because it would mutate live state, spend
external resources, or depends on missing local setup, say that explicitly and
replace it with the closest local non-mutating evidence.

## Anti-Patterns

- Reading `SKILL.md` plus listing helper files is not compliance.
- A prompt or skill edit plus one local probe is not the loop.
- Unit tests do not replace runtime evidence for model behavior.
- A successful final answer or visible UI string does not prove the agent used
  the right tool path.
- Do not accept a setup-broken run as evidence for or against the patch. Fix the
  setup, then rerun.
- Do not broaden the prompt with trace-specific recipes unless the command or
  surface is the stable product primitive.

## Matrix Case Shape

Use `scripts/run_investos_probe_matrix.py` with a JSON file. Keep expectations
invariant-shaped:

```json
{
  "port": 3011,
  "defaults": {
    "timeout_s": 180,
    "flags": {
      "ensure_fire_install": true
    }
  },
  "cases": [
    {
      "id": "original",
      "notes": "The original failing user goal.",
      "prompt": "Help me set up my first portfolio.",
      "flags": {
        "fire_first_portfolio_setup": true,
        "include_intro_ref": true
      },
      "expect": {
        "status": "succeeded",
        "required_events": ["ui_append"],
        "must_contain": ["portfolio"],
        "must_not_contain": ["advisor client"],
        "tool_must_not_contain": ["--help"],
        "max_counts": {
          "help_calls": 0,
          "command_errors": 0
        }
      }
    }
  ]
}
```

Expected patterns are optional for exploration and strongly preferred for
regressions. They should check product invariants, bad tool families, warning
absence, and count thresholds. Avoid exact transcript matching unless the bug is
an exact emitted string. Warning-only matrices exit nonzero by default because
unknown expectation keys, malformed expectation fields, and empty expectations
are not proof. Cases default to requiring `agent_runs.status = succeeded`; set
`expect.status` explicitly for negative cases that should fail or cancel.
`must_contain` and regex checks include the probe output, all `agent_run_events`,
`ui_append` rows, warnings, assistant text, and tool evidence so product
invariants can be asserted mechanically.
The helper waits briefly for `agent_trace_assistant_<run_id>` after terminal
status because runtime finalization can persist the assistant trace just after
`agent_runs.status` becomes terminal.
