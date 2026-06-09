# agent-skills

A frozen snapshot of the Codex skills, automations, and CI workflow behind my blog post on coding in loops.

**This repo is archived and unmaintained by design.** These are reference artifacts, not a library: paths, product names, and IDs have been sanitized (`your-org`, `<linear-project-id>`, etc.), and the code is specific to my repos and infrastructure. Read them for the patterns, not to run them as-is.

Snapshot date: June 2026.

## What's here

### `skills/`

Codex skills (each a `SKILL.md`, some with scripts and references):

- **`graphite-pr-babysit/`** — submit a worktree branch through Graphite, then babysit Codex review and CI to a clean state. The "watch an external system, wake on state change, triage" loop.
- **`investos-runtime-test-loop/`** — evidence-first debugging loop for agent runtime behavior: trace → hypothesis → patch the smallest owning layer → validate with a probe matrix (original failing case + adjacent positive + counterexample) → metrics scorecard. Inspired by [karpathy/autoresearch](https://github.com/karpathy/autoresearch) and [pi-autoresearch](https://github.com/davebcn87/pi-autoresearch).
- **`investos-bt-trace/`** — companion skill: pull Braintrust trace evidence via the `bt` CLI.
- **`demo-video/`** — record an authenticated product flow with Playwright, then make the agent watch its own video (frame extraction, jank analysis) before declaring the feature done.

### `automations/`

Codex app automation configs (`automation.toml` — the prompt is the interesting part):

- **`fire-chief-of-staff-daily-check-in/`** — hourly heartbeat thread that owns a Linear project: priority cut, blockers, opportunities to start new work.
- **`daily-fire-checks/`** — daily read-only compliance/eval monitor: checks scheduled GitHub Actions runs, root-causes anything notable, proposes follow-up sessions.
- **`daily-bug-scan/`** — daily advisory bug scan over the last 24h of commits, using [clawpatch](https://github.com/openclaw/clawpatch) to rank which features to review. `memory.md` shows the persistent memory the automation maintains between runs.

### `github-actions/`

- **`repo--codex-review.yml`** — the PR code-review workflow that `graphite-pr-babysit` watches.

## License

MIT. Do whatever you want with the patterns.
