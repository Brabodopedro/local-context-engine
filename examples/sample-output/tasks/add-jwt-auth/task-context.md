# Task Context

## Goal

add JWT auth

## Detected Intents

- auth

## Context Budget

- Primary file limit: 5
- Secondary file limit: 8
- Context file limit: 10
- This context pack intentionally limits primary files to 5 to reduce context usage for AI coding agents.

## Primary Files To Inspect First

- `app/auth.py` (source, 0.82): Matched task keywords 'auth, jwt'. Task intent includes auth. Located in source directory 'app/'.

## Secondary Files

- `tests/test_auth.py` (test, 0.44): Matched task keywords 'auth'. Task intent includes auth. Role test; inspect after primary files.

## Context Files

- None

## Files To Avoid Unless Explicitly Needed

- `app/migrations/001_add_auth_table.py` (migration, 0.00): Migration penalized because task has no database intent.

## Suggested Implementation Approach

1. Read `.ai-context/agent-context.md`.
2. Inspect primary files first.
3. Inspect secondary files only if needed.
4. Keep the first implementation pass focused on primary files.
5. Avoid migrations unless the task requires schema changes.
6. Avoid Dockerfile unless the task requires dependency or container changes.
7. Make the smallest change that satisfies the task.
8. Follow existing test conventions before creating new helpers.
9. Add or update unit tests for changed logic.
10. Add or update feature/integration tests for the requirement flow.
11. Ensure every requested acceptance criterion has automated coverage.
12. Run the relevant test suite and report results.
13. Write the requirements traceability markdown for the delivered requirements.

## Required Tests

- Follow the project's existing test conventions (fixtures, factories, helpers, naming).
- Add or update unit tests for changed units, functions, and services.
- Add or update feature/integration tests that exercise the requirement end-to-end.
- Map automated tests to acceptance criteria so every requested requirement is covered.
- Run the relevant test suite and report results before considering the task done.

## Requirements Traceability

- Detail every functional and non-functional requirement before implementing it.
- Create `docs/requirements-traceability/add-jwt-auth-requirements.md` once the task is done.
- Map each requirement to the file paths and line ranges where it was completed.
- Map each test scenario to the unit and feature/integration tests that cover it.
- List any deferred requirement explicitly instead of omitting it.

## Validation Checklist

- [ ] Identify the project's standard test patterns (fixtures, factories, helpers, naming).
- [ ] Add or update unit tests covering the changed logic.
- [ ] Add or update feature/integration tests covering the requested requirement flow.
- [ ] Confirm every acceptance criterion / requested requirement has automated test coverage.
- [ ] Run the relevant test suite and ensure it passes.
- [ ] Write the requirements traceability markdown (requirement -> file + lines).
- [ ] Run the project formatter or linter if available.
- [ ] Verify the changed workflow manually when practical.
- [ ] Confirm unrelated files were not modified.
- [ ] Update documentation if public behavior changed.
