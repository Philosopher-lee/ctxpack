# ctxpack

Zero-dependency Python CLI and library to bundle any repository into clean, token-budgeted, secret-redacted context for LLMs and AI coding agents.

Requires Python 3.10 or newer (tested on 3.10–3.13 in CI).

## Features

- **`.gitignore` Aware**: Automatically skips `.git`, `node_modules`, `.venv`, binary files, and `.gitignore` entries (including directory rules such as `secret/` and negation rules such as `!important.log`).
- **Secret Redaction**: Redacts common API keys (`sk-...`, `ghp_...`, `AKIA...`) and generic assignments such as `PASSWORD=...`, `API_KEY=...`, `SECRET=...`, and `TOKEN=...` before pasting code into prompts. `.env*` files are excluded by default (template files such as `.env.example` are kept, with their values still redacted).
- **Token Budget Control**: Cap output with `--max-tokens`; the header counts against the budget, so the estimated output size stays within it.
- **Markdown or XML**: Export clean fenced Markdown or `<file path="...">` XML tags.

## Installation

This project is not published on PyPI yet, and the `ctxpack` package currently on PyPI is an unrelated project by a different author — installing the bare name from PyPI would get you someone else's tool. Install from GitHub instead:

```bash
pip install git+https://github.com/Philosopher-lee/ctxpack.git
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
