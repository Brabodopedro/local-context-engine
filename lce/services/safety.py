from __future__ import annotations

from pathlib import Path

DEFAULT_IGNORE_PATTERNS = [
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "*.p12",
    "*.sqlite",
    "*.db",
    "node_modules/",
    "vendor/",
    "venv/",
    ".venv/",
    "__pycache__/",
    "dist/",
    "build/",
    ".next/",
    ".cache/",
    ".git/",
    ".DS_Store",
    "*.mp4",
    "*.mov",
    "*.mkv",
    "*.avi",
    "*.zip",
    "*.tar",
    "*.gz",
]


class SafetyScanner:
    def __init__(self, root: Path) -> None:
        self.root = root

    def env_summary(self) -> dict[str, object]:
        env_files: list[str] = []
        variables: set[str] = set()
        for path in sorted(self.root.glob(".env*")):
            if not path.is_file():
                continue
            env_files.append(path.name)
            for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
                stripped = line.strip()
                if not stripped or stripped.startswith("#") or "=" not in stripped:
                    continue
                key = stripped.split("=", 1)[0].strip()
                if key:
                    variables.add(key)
        return {
            "env_files_detected": env_files,
            "variables": sorted(variables),
            "values_indexed": False,
        }

