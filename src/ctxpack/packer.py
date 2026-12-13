from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass, field
from pathlib import Path
from xml.sax.saxutils import escape

DEFAULT_IGNORED_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    "dist",
    "build",
    ".next",
    "target",
}

BINARY_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".ico",
    ".pdf",
    ".zip",
    ".tar",
    ".gz",
    ".pyc",
    ".so",
    ".dylib",
    ".dll",
    ".exe",
    ".woff",
    ".woff2",
}

SECRET_REGEXES: list[re.Pattern[str]] = [
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
]


@dataclass
class PackResult:
    """Result of packing a directory into an LLM context string."""

    content: str
    included_files: list[str] = field(default_factory=list)
    skipped_files: list[str] = field(default_factory=list)
    estimated_tokens: int = 0
    redactions: int = 0


def redact_secrets(text: str) -> tuple[str, int]:
    """Replace common API key patterns with [REDACTED]."""
    count = 0
    out = text
    for pattern in SECRET_REGEXES:
        out, n = pattern.subn("[REDACTED]", out)
        count += n
    return out, count


def _load_gitignore_patterns(root: Path) -> list[str]:
    gitignore = root / ".gitignore"
    if not gitignore.is_file():
        return []
    patterns: list[str] = []
    for raw in gitignore.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("!"):
            continue
        patterns.append(line.rstrip("/"))
    return patterns


def _is_ignored(rel_path: Path, patterns: list[str]) -> bool:
    if any(part in DEFAULT_IGNORED_DIRS for part in rel_path.parts):
        return True
    if rel_path.suffix.lower() in BINARY_EXTENSIONS:
        return True
    posix = rel_path.as_posix()
    for pat in patterns:
        if fnmatch.fnmatch(posix, pat) or fnmatch.fnmatch(rel_path.name, pat):
            return True
    return False


def pack_directory(
    root: str | Path,
    fmt: str = "markdown",
    max_tokens: int | None = None,
    include_globs: list[str] | None = None,
    redact: bool = True,
) -> PackResult:
    """Pack text files from a directory into Markdown or XML for LLM prompts."""
    root_path = Path(root).expanduser().resolve()
    if not root_path.is_dir():
        raise FileNotFoundError(f"Directory '{root_path}' does not exist.")

    patterns = _load_gitignore_patterns(root_path)
    candidates: list[tuple[str, str]] = []
    skipped: list[str] = []
    total_redactions = 0

    for file_path in sorted(root_path.rglob("*")):
        if not file_path.is_file():
            continue
        rel = file_path.relative_to(root_path)
        if _is_ignored(rel, patterns):
            continue
        rel_str = rel.as_posix()
        if include_globs and not any(fnmatch.fnmatch(rel_str, g) for g in include_globs):
            continue

        try:
            text = file_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            skipped.append(rel_str)
            continue

        if redact:
            text, n_redacted = redact_secrets(text)
            total_redactions += n_redacted

        candidates.append((rel_str, text))

    included: list[str] = []
    sections: list[str] = []
    used_tokens = 0

    for rel_str, text in candidates:
        if fmt == "xml":
            block = f'<file path="{escape(rel_str)}">\n{escape(text)}\n</file>'
        else:
            ext = Path(rel_str).suffix.lstrip(".")
            block = f"## `{rel_str}`\n\n```{ext}\n{text}\n```"

        block_tokens = max(1, len(block) // 4)
        if max_tokens is not None and used_tokens + block_tokens > max_tokens:
            skipped.append(rel_str)
            continue

        included.append(rel_str)
        sections.append(block)
        used_tokens += block_tokens

    tree_header = "Included files:\n" + "\n".join(f"- {f}" for f in included)
    if fmt == "xml":
        body = "<context>\n" + "\n".join(sections) + "\n</context>"
    else:
        body = f"# Context Bundle: {root_path.name}\n\n{tree_header}\n\n" + "\n\n".join(sections)

    return PackResult(
        content=body,
        included_files=included,
        skipped_files=skipped,
        estimated_tokens=max(1, len(body) // 4) if body else 0,
        redactions=total_redactions,
    )
