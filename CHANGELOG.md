# Changelog

## [0.1.0] - 2026-12-14

### Added
- `.gitignore`-aware repository bundling into Markdown or XML (`<file path="...">`) context.
- Automatic secret redaction (`sk-...`, `ghp_...`, `AKIA...`, `xoxb-...`) with redaction counts.
- Token budget capping via `--max-tokens` and glob filtering via `--include`.
