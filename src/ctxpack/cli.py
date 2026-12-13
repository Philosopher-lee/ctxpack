from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .packer import pack_directory


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ctxpack",
        description="Bundle a repository into token-budgeted, secret-redacted LLM context.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("path", nargs="?", default=".", help="Directory to pack (default: .)")
    parser.add_argument("--format", choices=["markdown", "xml"], default="markdown", help="Output format.")
    parser.add_argument("--max-tokens", type=int, default=None, help="Maximum estimated token budget.")
    parser.add_argument("--include", action="append", default=None, help="Glob pattern(s) to include.")
    parser.add_argument("--no-redact", action="store_true", help="Disable automatic secret redaction.")
    parser.add_argument("-o", "--output", help="Write output to file instead of stdout.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    result = pack_directory(
        root=args.path,
        fmt=args.format,
        max_tokens=args.max_tokens,
        include_globs=args.include,
        redact=not args.no_redact,
    )

    if args.output:
        Path(args.output).write_text(result.content, encoding="utf-8")
        print(
            f"Wrote {len(result.included_files)} file(s) (~{result.estimated_tokens} tokens, "
            f"{result.redactions} redaction(s)) to {args.output}",
            file=sys.stderr,
        )
    else:
        print(result.content)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
