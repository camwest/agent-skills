---
name: graphite-pr-babysit
description: Submit a frontend worktree branch through Graphite, repair merged-parent stack issues, then babysit Codex review and CI to a clean state. Use when the user says "create pr", "pr-babysit", "submit this", or asks to stay on the review loop.
argument-hint: "[branch-or-pr]"
disable-model-invocation: true
user-invocable: false
allowed-tools:
  - Read
  - Grep
  - Bash
---

# Graphite PR Babysit

## When to use

Use this when:
1. The repo is using Graphite and the user wants submission plus babysitting, not just a local diff.
2. A worktree branch already exists and needs `gt track`, `gt submit`, or `gt modify`.
3. CI or Codex review needs to be watched and resolved after submission.

Do not use this when:
1. The user explicitly wants a raw `git push` without PR flow.
2. The branch is unrelated to Graphite or the repo uses a different review workflow.

## Inputs / context to gather

1. Confirm current branch with `git rev-parse --abbrev-ref HEAD`.
2. Check whether the branch already has commits on top of `origin/main` with `git log origin/main..HEAD --oneline`.
3. If a PR already exists, capture the PR number and current head SHA.
4. Fetch fresh trunk state with `git fetch origin main`.

## Procedure

1. Verify branch state.
   - If `HEAD` is detached, attach once with `git switch -c <branch>` and then treat it like a normal worktree branch.
   - If `git log origin/main..HEAD --oneline` is empty, this is a worktree branch with no commits yet; use `git commit -m ...` after staging, then `gt track --parent main`.
   - If commits already exist, use `gt modify` for subsequent staged changes instead of `git commit`.

2. Submit the branch.
   - Worktree branch, first commit: `git add ...` -> `git commit -m "..."` -> `gt track --parent main`.
   - Existing committed branch: `git add ...` -> `gt modify`.
   - Submit with `gt submit`.
   - If Graphite complains trunk is out of sync but `origin/main` is already an ancestor of `HEAD`, rerun with `gt submit --ignore-out-of-sync-trunk`.

3. Repair merged-parent stack drift if needed.
   - If `gt submit` says the parent PR is merged/closed, rebase the branch onto current trunk:
     - `git rebase --onto origin/main <old-parent-branch> <current-branch>`
     - `gt track --parent main`
     - `gt submit --ignore-out-of-sync-trunk --publish --no-edit --no-ai --no-stack`
   - Do not use `gt create` here; it creates a new child branch and leaves the worktree branch empty.

4. Patch PR metadata if Graphite leaves the description/body unusable.
   - Read the diff with `gh pr diff <number>`.
   - Update the PR body through REST, not `gh pr edit --body`:
     - `gh api repos/{owner}/{repo}/pulls/{number} -X PATCH -f body="$(cat /tmp/pr-body.md)"`

5. Babysit review and checks.
   - Find the authoritative Codex review run by head SHA:
     - `gh run list -R <owner>/<repo> -w '[Repo] Codex Review' --commit <head-sha>`
   - Watch it with `gh run watch <run-id>`.
   - Inspect the full matrix with `gh pr checks <number> -R <owner>/<repo> --watch=false`.
   - If CI fails, fix the exact failing job, stage changes, `gt modify`, then resubmit.

6. Close review feedback.
   - If review feedback conflicts with the user’s explicit scope, reply and resolve it instead of silently broadening the change.
   - After pushing fixes for review comments, reply inline to each addressed review comment via:
     - `gh api repos/{owner}/{repo}/pulls/{number}/comments`
     - `gh api repos/{owner}/{repo}/pulls/{number}/comments/{comment_id}/replies -f body="..."`

## Efficiency plan

1. Check branch/commit state before running Graphite commands; it avoids the common `gt create`/worktree mistake.
2. Use the PR head SHA to find the exact Codex review run; do not watch stale runs.
3. Use `gh pr checks` first to find the one failing job before re-running broad local verification.
4. If the failing job is isolated, run only the matching local checks plus any repo-wide rule gates that touch the changed files.

## Pitfalls and fixes

- Symptom: `gt submit` fails because the parent PR is merged or closed.
  - Likely cause: the branch is still stacked on an obsolete parent.
  - Fix: `git rebase --onto origin/main <old-parent> <current-branch>` -> `gt track --parent main` -> resubmit.

- Symptom: Graphite warns trunk is stale even though the worktree branch is already based on fresh `origin/main`.
  - Likely cause: local trunk metadata is out of sync somewhere else.
  - Fix: confirm `git merge-base --is-ancestor origin/main HEAD`, then use `gt submit --ignore-out-of-sync-trunk`.

- Symptom: PR body edit via `gh pr edit --body` fails.
  - Likely cause: GitHub Projects Classic GraphQL deprecation.
  - Fix: patch the PR body with `gh api repos/.../pulls/... -X PATCH`.

- Symptom: local lint is green but CI still fails.
  - Likely cause: a separate remote job like Knip or file rules caught something local checks did not cover.
  - Fix: inspect the exact failing job and fix that specific regression before resubmitting.

## Verification checklist

1. Branch is attached, committed correctly, and tracked on `main` if needed.
2. PR exists and points at the intended trunk/stack parent.
3. Codex review for the current head SHA is clean or explicitly addressed.
4. Required CI checks are green on the final head SHA.
5. Any addressed inline review comments have replies.
