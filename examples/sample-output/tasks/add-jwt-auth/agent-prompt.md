You are working on this task: add JWT auth

Before changing code:
1. Read `.ai-context/agent-context.md`.
2. Read `.ai-context/tasks/add-jwt-auth/task-context.md`.
3. Primary files are intentionally limited to reduce context.
4. Inspect primary files first and do not open all secondary/context files upfront:
- `app/auth.py` (source)
5. Inspect secondary files only if needed, when primary files are insufficient:
- `tests/test_auth.py` (test)

Implementation rules:
- For local LLMs, keep the first implementation pass focused on primary_files.
- Do not modify avoid files unless explicitly required:
- `app/migrations/001_add_auth_table.py` (migration)
- Do not modify migrations unless the task requires schema changes.
- Do not modify Dockerfile unless the task requires dependency/container changes.
- Explain before editing files outside primary_files.
- Avoid unrelated changes and broad refactors.
- Provide validation steps and any commands run.

Required tests (mandatory for delivery):
- Follow the project's existing test conventions (fixtures, factories, helpers, naming).
- Add or update unit tests for changed units, functions, and services.
- Add or update feature/integration tests that exercise the requirement end-to-end.
- Map automated tests to acceptance criteria so every requested requirement is covered.
- Run the relevant test suite and report results before considering the task done.

Requirements traceability (mandatory for delivery):
- Detail every functional and non-functional requirement before implementing it.
- Create `docs/requirements-traceability/add-jwt-auth-requirements.md` once the task is done.
- Map each requirement to the file paths and line ranges where it was completed.
- Map each test scenario to the unit and feature/integration tests that cover it.
- List any deferred requirement explicitly instead of omitting it.

Definition of done:
- Code change is implemented.
- Unit tests and feature/integration tests exist or were updated.
- Automated tests cover the requested requirements/acceptance criteria.
- Relevant test suite was executed successfully.
- `docs/requirements-traceability/add-jwt-auth-requirements.md` is written and complete.

Target guidance: Use your coding-agent tools with a narrow initial context.
