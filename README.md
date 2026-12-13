# ctxpack

Zero-dependency Python CLI and library to bundle any repository into clean, token-budgeted, secret-redacted context for LLMs and AI coding agents.

## Features

- **`.gitignore` Aware**: Automatically skips `.git`, `node_modules`, `.venv`, binary files, and `.gitignore` entries.
- **Secret Redaction**: Redacts common API keys (`sk-...`, `ghp_...`, `AKIA...`) before pasting code into prompts.
- **Token Budget Control**: Cap output with `--max-tokens` so prompts never overflow context limits.
- **Markdown or XML**: Export clean fenced Markdown or `<file path="...">` XML tags.

## Installation

```bash
pip install ctxpack
```

## Quick Start

```bash
# Pack current repository as Markdown
ctxpack . -o context.md

# Pack only Python files as XML under a 12,000-token budget
ctxpack . --include "*.py" --format xml --max-tokens 12000
```

## License

MIT — see [LICENSE](LICENSE).
