---
name: three-pass-bug-refactor
description: Perform a deep repository audit with three sequential bug-hunt and refactor loops. Use when Codex needs to inspect an unfamiliar codebase, read project documentation, run the repo's quality gates, inspect warnings, search for logic bugs, validation gaps, syntax or runtime issues, and apply conservative cleanups followed by re-testing. Best for repo-wide stabilization passes, pre-release audits, "find bugs everywhere" requests, or broad quality reviews across mixed-language codebases.
---

# Three Pass Bug Refactor

## Overview

Run a repo-wide stabilization workflow that treats bug finding, warning review, and refactoring as separate but connected activities.

Adapt to the repository instead of assuming a stack. Discover the project's own test, build, lint, typecheck, and integration commands first, then reuse those commands consistently across three passes.

## Ground Rules

- Read the root docs, `docs/`, contribution notes, architecture notes, and any test or runbook material before making claims about behavior.
- Treat warnings as first-class signals. Inspect compiler, linter, type checker, test runner, runtime, container, migration, and dependency warnings instead of ignoring them as noise.
- Prefer repo-native quality gates over invented ones. Reuse commands from manifests, CI, Makefiles, task runners, and package scripts.
- Split the repo into logic parts such as backend, frontend, workers, shared libraries, infrastructure, and scripts. Run three full loops for each part that matters.
- Refactor only after understanding current behavior and after running the best available verification for the affected area.
- Do not claim exhaustive coverage when infrastructure, credentials, external services, or broken local setup prevent it. Report the gap precisely.
- Avoid broad stylistic churn. Prefer fixes that reduce risk, remove contradictions, tighten validation, or improve testability.

## Pass 0: Bootstrap the Audit

1. Inventory the repo.
   - List top-level apps, packages, services, libraries, infra folders, docs folders, CI config, and tool manifests.
   - Identify languages and frameworks from files such as `package.json`, `pyproject.toml`, `Cargo.toml`, `go.mod`, `pom.xml`, `build.gradle`, `Makefile`, `docker-compose.yml`, and CI workflows.
2. Read the repo guidance.
   - Read `README*`, `docs/*`, and any folder-local readmes or runbooks that define behavior, constraints, or expected workflows.
3. Build a verification matrix.
   - For each logic part, note the available commands for tests, lint, type checks, builds, smoke runs, and integration checks.
   - If the stack is unfamiliar or mixed, read `references/verification-matrix.md`.
4. Identify high-risk surfaces.
   - Look for auth, validation, parsing, persistence, state transitions, concurrency, caching, migrations, schema boundaries, external API edges, feature flags, and serialization code.
5. Establish blockers early.
   - Confirm whether local services, databases, containers, credentials, fixtures, browsers, or seeds are required.
   - If something prevents full verification, record it before starting the loops.

## Three-Pass Loop

Run all three passes for each logic part. Use the earlier passes to surface broad issues and the later passes to tighten edges and consistency.

### Pass 1: Breadth

- Run the cheapest broad signals first: unit tests, smoke tests, builds, lint, type checks, and targeted app startup checks.
- Scan for obvious contradictions between code, docs, constants, UI labels, schemas, and tests.
- Review warnings emitted by any of the above commands and classify them as likely defect, likely debt, or expected noise.
- Inspect a representative slice of critical code paths to find logic bugs not covered by automation.
- Fix the highest-confidence defects and the most misleading inconsistencies.
- Re-run the narrowest affected checks, then the original failing or warning-producing command.

### Pass 2: Depth

- Focus on edge cases and unhappy paths.
- Inspect validation layers, error handling, boundary parsing, null or empty handling, retries, defaults, access checks, cache invalidation, and multi-step workflows.
- Expand test coverage where a fix would otherwise rely on guesswork.
- Chase warnings that survived pass 1, especially deprecations, strict-mode notices, flaky test warnings, and partial build warnings.
- Apply conservative refactors that remove duplication, centralize invariants, clarify conditions, or tighten contracts.
- Re-run targeted checks plus the broader suite for the affected logic part.

### Pass 3: Polish and Regression Control

- Look for leftover inconsistencies, stale feature naming, dead branches, weak assertions, missing guardrails, and warning debt that still obscures real failures.
- Re-read recently touched code with fresh eyes and verify the refactor did not silently change behavior.
- Run the best available broad verification for the entire repo or for every changed app.
- Tighten tests, docs, or comments where they prevent future regressions.
- Separate genuine blockers from completed work and make the final residual risks explicit.

## What to Inspect Inside Each Pass

- Code paths that mutate or persist state
- Schema definitions and validation adapters
- Deserialization, parsing, coercion, and defaulting
- Authorization and feature-flag branches
- Time, locale, and timezone handling
- Background jobs, queues, retries, and idempotency
- UI state transitions, loading branches, and error rendering
- API contracts, request or response models, and compatibility shims
- Test quality, especially brittle fixtures and missing negative-path coverage
- Generated warnings, skipped tests, xfails, deprecations, and "best effort" fallbacks

## Warning Review Rules

- Inspect warnings from build, lint, typecheck, tests, runtime logs, `docker compose`, migrations, package managers, and framework startup.
- Do not suppress a warning unless the root cause is understood and the suppression is justified in code or config.
- When a warning is not fixed now, say whether it is:
  - blocking a clean verification signal,
  - a likely near-term breakage risk,
  - a known external-tool issue, or
  - low-priority noise with a clear reason.
- Prefer turning noisy warnings into actionable backlog items rather than silently ignoring them.

## Refactor Rules

- Refactor after a concrete observation: bug, warning, duplication, contradiction, weak invariant, or confusing control flow.
- Prefer small structural cleanups that improve correctness and maintainability without changing public behavior.
- Update tests and docs whenever the refactor changes expectations, names, or operator-facing output.
- Stop and ask when a proposed refactor would change architecture, public contracts, deployment behavior, or data shape beyond the current mandate.

## Reporting Rules

- Report findings first when the user asked for review.
- Order findings by severity and include precise file references.
- Distinguish between:
  - confirmed bugs,
  - warnings that indicate risk,
  - blocked verification caused by environment or missing services,
  - refactors applied for safety or consistency.
- Name the commands you ran and the important result of each.
- Do not say "everything passed" if some logic parts were only inspected manually or if infra-dependent checks could not run.

## When to Read Extra Reference

- Read `references/verification-matrix.md` when the repo uses an unfamiliar stack, multiple languages, or non-obvious tooling.
- Use it to select likely test, lint, typecheck, build, and warning-producing commands before falling back to ad hoc guesses.

## Example Triggers

- "Audit this repository thoroughly, find bugs, then refactor what should be cleaned up."
- "Do a multi-pass stabilization pass across this codebase and inspect warnings too."
- "Test every major area, search for logic bugs and validation gaps, and clean up the obvious debt."
- "Give me a pre-release repo health pass with fixes, targeted refactors, and a clear report of blockers."
