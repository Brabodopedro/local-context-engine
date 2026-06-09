from __future__ import annotations

import re
from pathlib import Path

from lce.analyzers.generic_analyzer import analyze_generic
from lce.models.context_models import FileInfo, SymbolInfo
from lce.utils.file_utils import read_text

IMPORT_RE = re.compile(r"^\s*import\s+(?:.+?\s+from\s+)?[\"']([^\"']+)[\"']", re.MULTILINE)
REQUIRE_RE = re.compile(r"require\([\"']([^\"']+)[\"']\)")
FUNCTION_RE = re.compile(
    r"(?:function\s+([A-Za-z_$][\w$]*)|const\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?\(|"
    r"export\s+function\s+([A-Za-z_$][\w$]*))"
)
CLASS_RE = re.compile(r"(?:export\s+)?class\s+([A-Za-z_$][\w$]*)")
EXPORT_RE = re.compile(
    r"export\s+(?:default\s+)?(?:class|function|const|let|var)\s+([A-Za-z_$][\w$]*)|"
    r"export\s*\{([^}]+)\}"
)


def _line_number(content: str, index: int) -> int:
    return content.count("\n", 0, index) + 1


def symbols_from_javascript(content: str) -> list[SymbolInfo]:
    symbols: list[SymbolInfo] = []

    for match in CLASS_RE.finditer(content):
        symbols.append(
            SymbolInfo(
                name=match.group(1),
                kind="class",
                line=_line_number(content, match.start()),
                signature=match.group(1),
            )
        )

    for match in FUNCTION_RE.finditer(content):
        name = next(name for name in match.groups() if name)
        symbols.append(
            SymbolInfo(
                name=name,
                kind="function",
                line=_line_number(content, match.start()),
                signature=f"{name}()",
            )
        )

    for direct, grouped in EXPORT_RE.findall(content):
        if direct:
            symbols.append(
                SymbolInfo(
                    name=direct,
                    kind="export",
                    line=0,
                    signature=direct,
                )
            )
        if grouped:
            for item in grouped.split(","):
                export_name = item.strip().split(" as ")[0].strip()
                if export_name:
                    symbols.append(
                        SymbolInfo(
                            name=export_name,
                            kind="export",
                            line=0,
                            signature=export_name,
                        )
                    )

    deduped: dict[tuple[str, int, str], SymbolInfo] = {}
    for symbol in symbols:
        key = (symbol.name, symbol.line, symbol.kind)
        deduped[key] = symbol
    return sorted(deduped.values(), key=lambda item: (item.line or 9999, item.name))


def analyze_javascript(path: Path, relative_path: Path, language: str) -> FileInfo:
    info = analyze_generic(path, relative_path, language)
    content = read_text(path)

    imports = set(IMPORT_RE.findall(content))
    imports.update(REQUIRE_RE.findall(content))

    functions: list[str] = []
    for match in FUNCTION_RE.findall(content):
        functions.extend(name for name in match if name)

    classes = CLASS_RE.findall(content)
    exports: list[str] = []
    for direct, grouped in EXPORT_RE.findall(content):
        if direct:
            exports.append(direct)
        if grouped:
            exports.extend(item.strip().split(" as ")[0].strip() for item in grouped.split(","))

    info.imports = sorted(imports)
    info.functions = sorted(set(functions))
    info.classes = sorted(set(classes))
    info.exports = sorted(export for export in set(exports) if export)
    info.symbols = symbols_from_javascript(content)
    info.summary = f"{language} file at {relative_path}"
    return info
