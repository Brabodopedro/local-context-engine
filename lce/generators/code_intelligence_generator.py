from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path

from lce.intelligence.entry_points import detect_entry_points
from lce.intelligence.import_resolver import (
    build_path_lookup,
    extract_internal_imports,
    resolve_import,
)
from lce.models.context_models import (
    CodeIntelligence,
    DomainGroup,
    EntryPoint,
    FileIndex,
    FileInfo,
    HubFile,
    ImportEdge,
    RepoMap,
    SymbolLocation,
)

SOURCE_ROOTS = ("src", "app", "apps", "lib", "lce", "backend", "frontend", "server", "api", "pkg")
DOMAIN_LABELS = {
    "tests": "Test suite",
    "test": "Test suite",
    "__tests__": "Test suite",
    "docs": "Documentation",
    "documentation": "Documentation",
    "cli": "Command-line interface",
    "commands": "Command-line interface",
    "models": "Data models",
    "schemas": "Data schemas",
    "config": "Configuration",
    "settings": "Configuration",
    "generators": "Context generators",
    "analyzers": "Code analyzers",
    "scanner": "Repository scanner",
    "store": "Context storage",
    "intelligence": "Code intelligence",
}


def generate_code_intelligence(
    file_index: FileIndex,
    repo_map: RepoMap,
    root: Path,
) -> CodeIntelligence:
    indexed_paths = {file.path.replace("\\", "/") for file in file_index.files}
    lookup = build_path_lookup(file_index)
    import_graph = _build_import_graph(file_index, lookup, indexed_paths)
    hub_files = _build_hub_files(import_graph, file_index)
    symbol_index = _build_symbol_index(file_index)
    domains = _build_domains(file_index)
    entry_points = detect_entry_points(root, indexed_paths)

    return CodeIntelligence(
        entry_points=entry_points,
        symbol_index=symbol_index,
        import_graph=import_graph,
        hub_files=hub_files,
        domains=domains,
    )


def render_code_map(
    intelligence: CodeIntelligence,
    file_index: FileIndex,
    repo_map: RepoMap,
) -> str:
    files_by_path = {file.path: file for file in file_index.files}
    lines = [
        "# Code Map",
        "",
        "Navigation map for AI agents and local LLMs. Use this before opening source files.",
        "",
        "## Quick Start",
        "",
        "1. Read `.ai-context/overview.md` for a one-screen summary.",
        "2. Search this file or `.ai-context/code-intelligence.json` for symbols and paths.",
        "3. Open only the single most relevant file from Primary Targets or Entry Points.",
        "",
        "## Project",
        "",
        f"- Name: {repo_map.project.name}",
        f"- Root: {repo_map.project.root}",
        f"- Stack: {', '.join(repo_map.project.detected_stack) or 'Unknown'}",
        f"- Indexed files: {repo_map.summary.indexed_files}",
        "",
        "## Entry Points",
        "",
    ]
    lines.extend(_render_entry_points(intelligence.entry_points))
    lines.extend(
        [
            "",
            "## Hub Files",
            "",
            "Most connected files in the internal import graph (good starting points).",
            "",
        ]
    )
    lines.extend(_render_hub_files(intelligence.hub_files, files_by_path))
    lines.extend(["", "## Domains", ""])
    lines.extend(_render_domains(intelligence.domains, files_by_path))
    lines.extend(["", "## Import Graph (top edges)", ""])
    lines.extend(_render_import_graph(intelligence.import_graph[:40]))
    lines.extend(["", "## Symbol Index (sample)", ""])
    lines.extend(_render_symbol_index(intelligence.symbol_index, limit=60))
    lines.extend(["", "## File Summaries", ""])
    lines.extend(_render_file_summaries(file_index, intelligence, limit=40))
    return "\n".join(lines) + "\n"


def render_overview(
    intelligence: CodeIntelligence,
    file_index: FileIndex,
    repo_map: RepoMap,
) -> str:
    stack = ", ".join(repo_map.project.detected_stack) or "Unknown"
    entry_summary = _summarize_entry_points(intelligence.entry_points)
    domain_summary = ", ".join(domain.name for domain in intelligence.domains[:8]) or "n/a"
    hub_summary = ", ".join(f"`{hub.path}`" for hub in intelligence.hub_files[:5]) or "n/a"
    symbol_count = sum(len(locations) for locations in intelligence.symbol_index.values())

    lines = [
        "# Project Overview",
        "",
        f"**{repo_map.project.name}** — {stack}",
        "",
        (
            f"{repo_map.summary.indexed_files} indexed files, "
            f"{len(intelligence.entry_points)} entry points, "
            f"{symbol_count} symbols, "
            f"{len(intelligence.import_graph)} internal import edges."
        ),
        "",
        "## Start Here",
        "",
        f"- Entry points: {entry_summary}",
        f"- Hub files: {hub_summary}",
        f"- Domains: {domain_summary}",
        "",
        "## Context Files",
        "",
        "- `overview.md` — this file (L0, ~200 tokens)",
        "- `code-map.md` — navigable architecture map (L1)",
        "- `code-intelligence.json` — symbol index, import graph, entry points (machine-readable)",
        "- `file-index.json` — per-file metadata (L2)",
        "- `agent-context.md` — agent rules and workflow",
        "",
        "## Agent Workflow",
        "",
        "1. Read this overview first.",
        "2. Consult `code-map.md` or search `code-intelligence.json` for symbols.",
        "3. For a specific task, read `tasks/<slug>/compact-context.md`.",
        "4. Open one primary file at a time; expand only when needed.",
        "",
    ]
    return "\n".join(lines)


def select_important_files(
    file_index: FileIndex,
    intelligence: CodeIntelligence,
    limit: int = 12,
) -> list[FileInfo]:
    if not file_index.files:
        return []

    scores: dict[str, float] = defaultdict(float)
    files_by_path = {file.path: file for file in file_index.files}

    for hub in intelligence.hub_files:
        scores[hub.path] += hub.inbound_imports * 2 + hub.outbound_imports

    for entry in intelligence.entry_points:
        scores[entry.file] += 5

    for file in file_index.files:
        scores[file.path] += len(file.symbols) * 0.2
        if any(part in SOURCE_ROOTS for part in file.path.split("/")):
            scores[file.path] += 1

    ranked_paths = sorted(scores, key=lambda path: (-scores[path], path))
    if not ranked_paths:
        return file_index.files[:limit]

    selected = [files_by_path[path] for path in ranked_paths[:limit] if path in files_by_path]
    if len(selected) < limit:
        for file in file_index.files:
            if file not in selected:
                selected.append(file)
            if len(selected) >= limit:
                break
    return selected


def _build_import_graph(
    file_index: FileIndex,
    lookup: dict[str, str],
    indexed_paths: set[str],
) -> list[ImportEdge]:
    edges: list[ImportEdge] = []
    seen: set[tuple[str, str]] = set()

    for file in file_index.files:
        source = file.path.replace("\\", "/")
        internal_imports = extract_internal_imports(file)
        for import_name in internal_imports:
            target = resolve_import(source, import_name, file_index, lookup)
            if target is None or target not in indexed_paths:
                continue
            key = (source, target)
            if key in seen:
                continue
            seen.add(key)
            edges.append(
                ImportEdge(
                    source=source,
                    target=target,
                    import_names=[import_name],
                )
            )
    return sorted(edges, key=lambda edge: (edge.source, edge.target))


def _build_hub_files(import_graph: list[ImportEdge], file_index: FileIndex) -> list[HubFile]:
    inbound: Counter[str] = Counter()
    outbound: Counter[str] = Counter()
    for edge in import_graph:
        outbound[edge.source] += 1
        inbound[edge.target] += 1

    indexed_paths = {file.path for file in file_index.files}
    hub_scores: dict[str, tuple[int, int]] = {}
    for path in indexed_paths:
        hub_scores[path] = (inbound[path], outbound[path])

    ranked = sorted(
        hub_scores.items(),
        key=lambda item: (-(item[1][0] * 2 + item[1][1]), item[0]),
    )
    return [
        HubFile(path=path, inbound_imports=inbound_count, outbound_imports=outbound_count)
        for path, (inbound_count, outbound_count) in ranked[:20]
        if inbound_count > 0 or outbound_count > 0
    ]


def _build_symbol_index(file_index: FileIndex) -> dict[str, list[SymbolLocation]]:
    index: dict[str, list[SymbolLocation]] = defaultdict(list)

    for file in file_index.files:
        for symbol in file.symbols:
            index[symbol.name].append(
                SymbolLocation(
                    name=symbol.name,
                    kind=symbol.kind,
                    file=file.path,
                    line=symbol.line,
                    signature=symbol.signature,
                )
            )
        for name in file.functions:
            if name not in index:
                index[name].append(
                    SymbolLocation(
                        name=name,
                        kind="function",
                        file=file.path,
                        line=0,
                        signature=name,
                    )
                )
        for name in file.classes:
            if not any(location.file == file.path for location in index.get(name, [])):
                index[name].append(
                    SymbolLocation(
                        name=name,
                        kind="class",
                        file=file.path,
                        line=0,
                        signature=name,
                    )
                )

    sorted_index = sorted(index.items())
    return {
        name: sorted(locations, key=lambda loc: (loc.file, loc.line))
        for name, locations in sorted_index
    }


def _build_domains(file_index: FileIndex) -> list[DomainGroup]:
    grouped: dict[str, list[str]] = defaultdict(list)

    for file in file_index.files:
        parts = file.path.replace("\\", "/").split("/")
        if len(parts) == 1:
            domain = "root"
        elif parts[0] in SOURCE_ROOTS and len(parts) > 1:
            domain = f"{parts[0]}/{parts[1]}"
        else:
            domain = parts[0]
        grouped[domain].append(file.path)

    domains = [
        DomainGroup(
            name=name,
            files=sorted(paths),
            description=_domain_description(name),
        )
        for name, paths in sorted(grouped.items(), key=lambda item: (-len(item[1]), item[0]))
    ]
    return domains


def _domain_description(name: str) -> str:
    leaf = name.split("/")[-1].lower()
    if name in DOMAIN_LABELS:
        return DOMAIN_LABELS[name]
    if leaf in DOMAIN_LABELS:
        return DOMAIN_LABELS[leaf]
    if name.startswith("lce/"):
        return "Local Context Engine module"
    return "Project module group"


def _render_entry_points(entry_points: list[EntryPoint]) -> list[str]:
    if not entry_points:
        return ["- None detected"]
    return [
        f"- `{entry.file}:{entry.line}` — **{entry.kind}** `{entry.name}`: {entry.description}"
        for entry in entry_points[:25]
    ]


def _render_hub_files(hub_files: list[HubFile], files_by_path: dict[str, FileInfo]) -> list[str]:
    if not hub_files:
        return ["- None detected (no internal import edges)"]
    lines = []
    for hub in hub_files[:15]:
        file_info = files_by_path.get(hub.path)
        summary = file_info.summary if file_info else "Indexed file"
        lines.append(
            f"- `{hub.path}` — in:{hub.inbound_imports} out:{hub.outbound_imports} — {summary}"
        )
    return lines


def _render_domains(domains: list[DomainGroup], files_by_path: dict[str, FileInfo]) -> list[str]:
    if not domains:
        return ["- None"]
    lines = []
    for domain in domains[:20]:
        sample_files = domain.files[:6]
        file_bits = []
        for path in sample_files:
            file_info = files_by_path.get(path)
            if file_info and file_info.symbols:
                symbols = ", ".join(symbol.name for symbol in file_info.symbols[:4])
                file_bits.append(f"`{path}` [{symbols}]")
            else:
                file_bits.append(f"`{path}`")
        has_more = len(domain.files) > len(sample_files)
        extra = f" (+{len(domain.files) - len(sample_files)} more)" if has_more else ""
        lines.append(
            f"- **{domain.name}** ({domain.description}, {len(domain.files)} files){extra}"
        )
        lines.extend(f"  - {bit}" for bit in file_bits)
    return lines


def _render_import_graph(edges: list[ImportEdge]) -> list[str]:
    if not edges:
        return ["- No internal import edges detected"]
    return [
        f"- `{edge.source}` → `{edge.target}` ({', '.join(edge.import_names)})"
        for edge in edges
    ]


def _render_symbol_index(
    symbol_index: dict[str, list[SymbolLocation]],
    limit: int = 60,
) -> list[str]:
    if not symbol_index:
        return ["- None"]
    lines = []
    for name in sorted(symbol_index)[:limit]:
        locations = symbol_index[name]
        location_text = ", ".join(
            f"`{loc.file}:{loc.line}`" if loc.line else f"`{loc.file}`"
            for loc in locations[:3]
        )
        extra = f" (+{len(locations) - 3} more)" if len(locations) > 3 else ""
        lines.append(f"- `{name}` ({locations[0].kind}) → {location_text}{extra}")
    if len(symbol_index) > limit:
        remaining = len(symbol_index) - limit
        lines.append(f"- ... and {remaining} more symbols in code-intelligence.json")
    return lines


def _render_file_summaries(
    file_index: FileIndex,
    intelligence: CodeIntelligence,
    limit: int = 40,
) -> list[str]:
    important_paths = {hub.path for hub in intelligence.hub_files[:10]}
    important_paths.update(entry.file for entry in intelligence.entry_points[:10])

    selected: list[FileInfo] = []
    seen: set[str] = set()
    for file in file_index.files:
        if file.path in important_paths and file.path not in seen:
            selected.append(file)
            seen.add(file.path)
    for file in file_index.files:
        if file.path not in seen:
            selected.append(file)
            seen.add(file.path)
        if len(selected) >= limit:
            break

    lines = []
    for file in selected:
        symbols = ", ".join(symbol.name for symbol in file.symbols[:8]) or "none"
        lines.append(f"- `{file.path}` ({file.language}, {file.size_lines} lines): {symbols}")
    return lines


def _summarize_entry_points(entry_points: list[EntryPoint]) -> str:
    if not entry_points:
        return "none detected"
    bits = [
        f"`{entry.file}` ({entry.kind}:{entry.name})"
        for entry in entry_points[:4]
    ]
    if len(entry_points) > 4:
        bits.append(f"+{len(entry_points) - 4} more")
    return ", ".join(bits)
