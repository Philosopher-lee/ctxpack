"""ctxpack: Pack repositories into token-budgeted, secret-redacted LLM context."""

from .packer import PackResult, pack_directory, redact_secrets

__version__ = "0.1.0"

__all__ = [
    "PackResult",
    "__version__",
    "pack_directory",
    "redact_secrets",
]
