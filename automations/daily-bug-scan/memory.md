2026-06-09 clawpatch feature-list implementation
Result: implemented on ~/src/clawpatch branch feat/feature-list from latest origin/main
What changed: added review-only --feature-list flag, CLI conflict validation, explicit ordered feature-id selection with first-occurrence dedupe, stale/unknown/empty list errors, and explicit-list review of non-pending features
Docs/tests: updated docs/code-review.md and docs/spec.md; added workflow coverage for parse/validation, missing file, dry-run order, unknown ids, and skipped-feature explicit review
Verification: local ./node_modules/.bin/vitest run src/workflow.test.ts -t 'feature-list|prompt-file' passed; local ./node_modules/.bin/tsc -p tsconfig.json --noEmit passed; oxfmt check passed; autoreview clean on branch vs origin/main
Environment note: pnpm/corepack was broken in this shell with ERR_VM_DYNAMIC_IMPORT_CALLBACK_MISSING, so local repo binaries were used for tests/typecheck instead
Run time: about 18 minutes
