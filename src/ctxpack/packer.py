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

# Generic ``KEY=value`` / ``KEY: value`` assignments whose key ends in a
# secret-ish word (PASSWORD, API_KEY, SECRET, TOKEN, ...). The keyword must
# be the last component of the key so that e.g. ``token_count`` and
# ``MAX_TOKENS`` are left alone.
_GENERIC_SECRET_RE = re.compile(
    r"""
    (?P<prefix>
        (?<![A-Za-z0-9_-])
        ["']?
        [A-Za-z0-9_-]*?
        (?:PASSWORD|PASSWD|API[_-]?KEY|SECRET(?:[_-]?KEY)?|PRIVATE[_-]?KEY|ACCESS[_-]?KEY|TOKEN)
        ["']?
        \s*[:=]\s*
    )
    (?:
        (?P<quote>["'])(?P<quoted>[^"'\n]*)(?P=quote)
        |
        (?P<bare>[^\s,;}\]\)]+)
    )
    """,
    re.IGNORECASE | re.VERBOSE,
)

# Values that are obviously not literal secrets: env-var references,
# angle-bracket placeholders, an earlier redaction, and type names that
# show up in annotations such as ``token: str``.
_NON_SECRET_VALUES = {
    "",
    "[redacted]",
    "none",
    "true",
    "false",
    "str",
    "int",
    "float",
    "bool",
    "bytes",
    "optional",
}

# ``.env`` files hold real credentials and are excluded by default.
# Template variants conventionally contain only placeholders, so they are
# kept (their values still go through generic redaction above).
_ENV_TEMPLATE_NAMES = {".env.example", ".env.sample", ".env.template"}


@dataclass
class PackResult:
    """Result of packing a directory into an LLM context string."""

    content: str
    included_files: list[str] = field(default_factory=list)
    skipped_files: list[str] = field(default_factory=list)
    estimated_tokens: int = 0
    redactions: int = 0


def redact_secrets(text: str) -> tuple[str, int]:
    """Replace common API key patterns and generic secret assignments."""
    count = 0
    out = text
    for pattern in SECRET_REGEXES:
        out, n = pattern.subn("[REDACTED]", out)
        count += n

    def _redact_assignment(match: re.Match[str]) -> str:
        nonlocal count
        quote = match.group("quote") or ""
        value = match.group("quoted") if quote else match.group("bare")
        if (
            value.lower() in _NON_SECRET_VALUES
            or value.startswith("${")
            or (value.startswith("<") and value.endswith(">"))
        ):
            return match.group(0)
        count += 1
        return f"{match.group('prefix')}{quote}[REDACTED]{quote}"

    out = _GENERIC_SECRET_RE.sub(_redact_assignment, out)
    return out, count


def _load_gitignore_patterns(root: Path) -> list[str]:
    gitignore = root / ".gitignore"
    if not gitignore.is_file():
        return []
    patterns: list[str] = []
    for raw in gitignore.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        # ``\!`` and ``\#`` escape a literal leading character.
        if line.startswith(("\\!", "\\#")):
            line = line[1:]
        patterns.append(line)
    return patterns


def _matches_gitignore(rel_path: Path, pattern: str) -> bool:
    """Match one .gitignore pattern against a relative path.

    Follows the usual git rules that matter here: a trailing ``/`` means
    "directory only" (``secret/`` excludes ``secret/b.py`` at any depth),
    a pattern with no slash (other than a trailing one) matches at any
    depth, and a pattern containing a slash is anchored to the root.
    Matching a directory excludes everything under it.
    """
    dir_only = pattern.endswith("/")
    core = pattern.rstrip("/")
    if not core:
        return False
    anchored = core.startswith("/") or "/" in core
    core = core.lstrip("/")
    if not core:
        return False

    variants = [(core, anchored)]
    if core.startswith("**/"):
        # "**/secret" also matches "secret" at the root.
        variants.append((core[3:], False))

    parts = rel_path.parts
    ancestors = ["/".join(parts[:i]) for i in range(1, len(parts))]
    candidates = ancestors if dir_only else ancestors + [rel_path.as_posix()]
    for candidate in candidates:
        for variant, variant_anchored in variants:
            if fnmatch.fnmatch(candidate, variant):
                return True
            if not variant_anchored and fnmatch.fnmatch(
                candidate.rsplit("/", 1)[-1], variant
            ):
                return True
    return False


def _is_ignored(rel_path: Path, patterns: list[str]) -> bool:
    if any(part in DEFAULT_IGNORED_DIRS for part in rel_path.parts):
        return True
    if rel_path.suffix.lower() in BINARY_EXTENSIONS:
        return True
    name = rel_path.name.lower()
    if name.startswith(".env") and name not in _ENV_TEMPLATE_NAMES:
        return True
    # Negation (``!pattern``) re-includes a path an earlier pattern
    # excluded; as in git, the last matching pattern decides. The
    # built-in exclusions above (default dirs, binaries, ``.env``)
    # are safety defaults and cannot be negated back in.
    ignored = False
    for pat in patterns:
        negated = pat.startswith("!")
        core = pat[1:] if negated else pat
        if core and _matches_gitignore(rel_path, core):
            ignored = not negated
    return ignored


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

    def render(included_files: list[str], blocks: list[str]) -> str:
        if fmt == "xml":
            return "<context>\n" + "\n".join(blocks) + "\n</context>"
        tree_header = "Included files:\n" + "\n".join(f"- {f}" for f in included_files)
        return f"# Context Bundle: {root_path.name}\n\n{tree_header}\n\n" + "\n\n".join(blocks)

    def body_length(included_files: list[str], blocks: list[str]) -> int:
        """Length of render(...) without building the string.

        The header (title, included-file list, XML wrapper) is part of
        the output, so it must count against the token budget too.
        """
        if fmt == "xml":
            separator = 1  # "\n" between blocks
            fixed = len("<context>\n") + len("\n</context>")
            listed = 0
        else:
            separator = 2  # "\n\n" between blocks
            fixed = (
                len(f"# Context Bundle: {root_path.name}\n\n")
                + len("Included files:\n")
                + len("\n\n")
            )
            listed = sum(len(f"- {f}") for f in included_files) + max(
                0, len(included_files) - 1
            )
        return (
            fixed
            + listed
            + sum(len(block) for block in blocks)
            + separator * max(0, len(blocks) - 1)
        )

    included: list[str] = []
    sections: list[str] = []

    for rel_str, text in candidates:
        if fmt == "xml":
            block = f'<file path="{escape(rel_str)}">\n{escape(text)}\n</file>'
        else:
            ext = Path(rel_str).suffix.lstrip(".")
            block = f"## `{rel_str}`\n\n```{ext}\n{text}\n```"

        if max_tokens is not None:
            tentative_tokens = body_length(included + [rel_str], sections + [block]) // 4
            if tentative_tokens > max_tokens:
                skipped.append(rel_str)
                continue

        included.append(rel_str)
        sections.append(block)

    if max_tokens is not None and body_length(included, sections) // 4 > max_tokens:
        # Even the bare header exceeds the budget; emit nothing rather
        # than overflow it.
        skipped.extend(included)
        included, sections = [], []
        body = ""
    else:
        body = render(included, sections)

    return PackResult(
        content=body,
        included_files=included,
        skipped_files=skipped,
        estimated_tokens=len(body) // 4,
        redactions=total_redactions,
    )
