# Changelog

## Unreleased

### Fixed

- Task keyword tokenizer stripped accented characters into fragments (e.g. "programação" split into "programa"/"o" at the cedilla), so Portuguese task titles could never match unaccented file/symbol names. Keywords are now accent-folded before matching.
- Added Portuguese stopwords (articles, prepositions, pronouns, and boilerplate PBI-opener meta-verbs like "ajustar"/"corrigir"/"resolver") so they no longer dilute relevance scoring the way English stopwords already prevented for English task titles. CRUD verbs ("criar", "atualizar", "alterar", "editar", "adicionar", "cadastrar") are deliberately excluded — in PT-BR business systems they're routinely the literal screen/service name ("Criar Lote", "AtualizarStatusLoteService"), so stopwording them can drop a task's only real keyword.
- `lce task` ranked candidates by `(-score, path)`. `score` is clamped to 0.99, so any file matching 3+ keyword signals saturates it — routine once a task mentions more than a couple of words — and every file at the ceiling then tied on the *alphabetical* tiebreaker, unrelated to relevance. A file that matched two keywords could lose its primary slot to five files that each matched only one, just because their folder name sorted earlier. The tiebreak now also considers `actionable_score` (uncapped) and `strong_match_count`, both already computed per candidate but previously unused for ranking.

### Changed

- `lce task`, `lce prompt`, and the compact-context output now explicitly instruct the coding agent to treat primary/secondary files as the scope of the task and to state — rather than silently search around — when that scope is insufficient.

## 1.3.0

### Added

- Code Intelligence Map with `lce map`
- `code-map.md`, `overview.md`, and `code-intelligence.json` artifacts
- Symbol index with file and line locations
- Internal import graph and hub file detection
- Entry point detection for Python and JavaScript/TypeScript
- Smarter important-file selection in `agent-context.md`

## 1.2.0

### Added

- Spec Engine foundation with `lce spec`
- Structured specification output
- Spec-aware local LLM prompt
- Acceptance criteria and validation checklist generation
