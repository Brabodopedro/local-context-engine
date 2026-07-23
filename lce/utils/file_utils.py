from __future__ import annotations

import json
import re
from hashlib import sha256
from pathlib import Path
from typing import Any


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def write_text(path: Path, content: str) -> None:
    ensure_dir(path.parent)
    path.write_text(content, encoding="utf-8")


def write_json(path: Path, data: Any) -> None:
    ensure_dir(path.parent)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


DEFAULT_SLUG_MAX_LENGTH = 80


def slugify(value: str, max_length: int = DEFAULT_SLUG_MAX_LENGTH) -> str:
    """Build a filesystem-safe slug, truncated to avoid OS path limits."""
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    if not slug:
        slug = "task"
    if max_length <= 0 or len(slug) <= max_length:
        return slug
    digest = sha256(slug.encode("utf-8")).hexdigest()[:8]
    # Keep readable prefix and a stable short hash suffix.
    keep = max(max_length - 9, 8)
    prefix = slug[:keep].rstrip("-")
    return f"{prefix}-{digest}"


def content_hash(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
