from __future__ import annotations

from pathlib import Path

from lce.models.context_models import FileIndex, FileInfo

SOURCE_EXTENSIONS = {".py", ".js", ".jsx", ".ts", ".tsx"}
INDEX_FILENAMES = ("index.py", "index.js", "index.ts", "index.tsx", "__init__.py")


def build_path_lookup(file_index: FileIndex) -> dict[str, str]:
    lookup: dict[str, str] = {}
    for file in file_index.files:
        path = file.path.replace("\\", "/")
        lookup[path] = path
        lookup[Path(path).stem] = path
        lookup[Path(path).name] = path
        if path.endswith("__init__.py"):
            package = str(Path(path).parent).replace("\\", "/")
            if package != ".":
                lookup[package.replace("/", ".")] = path
    return lookup


def resolve_import(
    source_path: str,
    import_name: str,
    file_index: FileIndex,
    lookup: dict[str, str] | None = None,
) -> str | None:
    normalized_source = source_path.replace("\\", "/")
    lookup = lookup or build_path_lookup(file_index)
    indexed_paths = {file.path.replace("\\", "/") for file in file_index.files}

    candidates = _candidate_paths(normalized_source, import_name)
    for candidate in candidates:
        if candidate in indexed_paths:
            return candidate
        if candidate in lookup:
            resolved = lookup[candidate]
            if resolved in indexed_paths:
                return resolved

    module_tail = import_name.split(".")[-1]
    stem_matches = [
        file.path
        for file in file_index.files
        if Path(file.path).stem == module_tail and file.path.endswith(tuple(SOURCE_EXTENSIONS))
    ]
    if len(stem_matches) == 1:
        return stem_matches[0]
    return None


def _candidate_paths(source_path: str, import_name: str) -> list[str]:
    source = Path(source_path)
    import_name = import_name.strip().strip("\"'")
    if not import_name:
        return []

    if import_name.startswith("."):
        return _resolve_relative_import(source, import_name)

    normalized = import_name.replace("\\", "/")
    if normalized.startswith("./") or normalized.startswith("../"):
        base = (source.parent / normalized).resolve()
        return _path_variants(base, source.parent)

    module_path = Path(*import_name.split("."))
    variants = _path_variants(module_path, Path("."))
    if source.parent != Path("."):
        variants.extend(_path_variants(source.parent / module_path, source.parent))
    return variants


def _resolve_relative_import(source_path: Path, import_name: str) -> list[str]:
    level = len(import_name) - len(import_name.lstrip("."))
    remainder = import_name[level:].replace(".", "/")
    base = source_path.parent
    for _ in range(level - 1):
        base = base.parent
    if remainder:
        target = base / remainder
    else:
        target = base
    return _path_variants(target, base)


def _path_variants(path: Path, _base: Path) -> list[str]:
    normalized = path.as_posix()
    candidates = [normalized]

    for extension in SOURCE_EXTENSIONS:
        candidates.append(f"{normalized}{extension}")

    for index_name in INDEX_FILENAMES:
        candidates.append(str(Path(normalized) / index_name))

    if normalized.endswith("/__init__"):
        candidates.append(f"{normalized}.py")

    deduped: list[str] = []
    seen: set[str] = set()
    for candidate in candidates:
        cleaned = candidate.removeprefix("./")
        if cleaned not in seen:
            seen.add(cleaned)
            deduped.append(cleaned)
    return deduped


def extract_internal_imports(file_info: FileInfo) -> list[str]:
    return [
        import_name
        for import_name in file_info.imports
        if import_name and _looks_internal(import_name)
    ]


def _looks_internal(import_name: str) -> bool:
    if import_name.startswith("."):
        return True
    if import_name.startswith(("./", "../")):
        return True
    external_prefixes = (
        "os",
        "sys",
        "json",
        "re",
        "pathlib",
        "typing",
        "datetime",
        "collections",
        "functools",
        "itertools",
        "subprocess",
        "logging",
        "asyncio",
        "uuid",
        "hashlib",
        "base64",
        "urllib",
        "http",
        "email",
        "importlib",
        "dataclasses",
        "enum",
        "abc",
        "contextlib",
        "pytest",
        "unittest",
        "pydantic",
        "typer",
        "rich",
        "fastapi",
        "django",
        "flask",
        "sqlalchemy",
        "numpy",
        "pandas",
        "requests",
        "httpx",
        "jwt",
        "react",
        "vue",
        "express",
        "node:",
    )
    root = import_name.split(".")[0].split("/")[0]
    return root not in external_prefixes and not root.startswith("@")
