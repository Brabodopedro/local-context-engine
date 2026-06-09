from __future__ import annotations

from pathlib import Path

from lce.generators.code_intelligence_generator import (
    generate_code_intelligence,
    render_code_map,
    render_overview,
)
from lce.models.context_models import CodeIntelligence, FileIndex, RepoMap
from lce.store.context_store import ContextStore


def write_code_intelligence_artifacts(
    store: ContextStore,
    file_index: FileIndex,
    repo_map: RepoMap,
    root: Path,
) -> CodeIntelligence:
    intelligence = generate_code_intelligence(file_index, repo_map, root)
    store.write_json("code-intelligence.json", intelligence)
    store.write_text("code-map.md", render_code_map(intelligence, file_index, repo_map))
    store.write_text("overview.md", render_overview(intelligence, file_index, repo_map))
    return intelligence
