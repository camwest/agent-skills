# Prompt Patch Validation

Use this when the likely fix is a prompt, skill, guidance plugin, or CLI/tool
contract change.

## Practical Gradient Descent

Each iteration should produce a small comparable loss signal:

1. Pick the product invariant the model must learn.
2. Encode that invariant as matrix expectations: `must_contain`,
   `must_not_contain`, `tool_must_not_contain`, required events, and max counts.
3. Run the matrix before patching when the bug is locally reproducible.
4. Patch one boundary: operation selection, primitive boundary, transport
   contract, state ownership, or rendering invariant.
5. Run the same matrix after patching.
6. If a case fails, inspect the persisted tool transcript and warnings before
   changing the prompt again.
7. If the matrix reports a localhost server cwd mismatch, discard the run and
   rerun from the checkout under test.

Do not optimize for a single final sentence. Optimize for the path: setup,
selected product surface, command family, payload shape, tool sequence,
warnings, UI events, and final output.

## Teach Why, Then Measure

Prefer explaining the product reason behind a rule over adding only narrow
examples. A good patch names the stable primitive and why it owns the work.

Good:

- "Personal FIRE portfolio requests should use personal portfolio surfaces
  before advisor/client/org surfaces because the latter require institutional
  account context."
- "`universe evaluate` owns filters, scoring, and top-N selection as one JSON
  input; broad research commands are for discovery, not deterministic basket
  construction."

Risky:

- "When the user says this exact sentence, run this exact command."
- "Never call advisor for VTI."
- "Use the editor equivalent."

## Expectation Rules

- Use `must_contain` for stable visible or persisted evidence.
- Use `must_not_contain` for known bad behavior.
- Use `tool_must_contain` and `tool_must_not_contain` for command families and
  payload boundaries.
- Use `max_counts` for broad help, command errors, duplicate polling, and noisy
  discovery.
- Use `required_events` for host/runtime invariants such as `ui_append`.
- Use `forbidden_warnings` for setup/catalog/auth warnings that invalidate a
  run.

If an expectation fails because the expectation was too narrow, update the
expectation and explain why. If it fails because the model chose a plausible but
wrong path, update the prompt or tool contract at the owning layer and rerun.
Unknown expectation keys fail the case; a typo is not validation.

## Stop Conditions

Stop only when one is true:

- The original and nearby cases pass with fresh run ids.
- The remaining failure is outside the patched layer and has a named owner.
- The matrix cannot run locally; report why and use the closest available
  evidence.

Mention residual risk when only the original case was run or when adjacent cases
were reasoned about instead of executed.
