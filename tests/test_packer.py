from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ctxpack.cli import main
from ctxpack.packer import pack_directory, redact_secrets


class TestCtxPack(unittest.TestCase):
    def test_packs_and_redacts_secrets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".gitignore").write_text("ignored.txt\n", encoding="utf-8")
            (root / "ignored.txt").write_text("should not appear", encoding="utf-8")
            (root / "app.py").write_text(
                'API_KEY = "sk-proj-1234567890abcdef1234567890abcdef"\nprint("hi")\n',
                encoding="utf-8",
            )

            res = pack_directory(root, fmt="markdown")
            self.assertIn("app.py", res.included_files)
            self.assertNotIn("ignored.txt", res.included_files)
            self.assertEqual(res.redactions, 1)
            self.assertIn("[REDACTED]", res.content)
            self.assertNotIn("should not appear", res.content)

    def test_xml_format_and_token_budget(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.py").write_text("x = 1\n", encoding="utf-8")
            (root / "b.py").write_text("y = 2\n" * 200, encoding="utf-8")

            res = pack_directory(root, fmt="xml", max_tokens=50)
            self.assertIn("a.py", res.included_files)
            self.assertIn("b.py", res.skipped_files)
            self.assertIn('<file path="a.py">', res.content)

    def test_gitignore_directory_rules(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".gitignore").write_text(
                "secret/\ndocs/generated/\n**/cache/\n", encoding="utf-8"
            )
            (root / "cache").mkdir()
            (root / "cache" / "g.py").write_text("hidden = 4\n", encoding="utf-8")
            (root / "secret").mkdir()
            (root / "secret" / "b.py").write_text("hidden = 1\n", encoding="utf-8")
            (root / "nested" / "secret").mkdir(parents=True)
            (root / "nested" / "secret" / "c.py").write_text(
                "hidden = 2\n", encoding="utf-8"
            )
            (root / "docs" / "generated").mkdir(parents=True)
            (root / "docs" / "generated" / "d.py").write_text(
                "hidden = 3\n", encoding="utf-8"
            )
            (root / "other" / "generated").mkdir(parents=True)
            (root / "other" / "generated" / "e.py").write_text(
                "kept = 1\n", encoding="utf-8"
            )
            (root / "secret2").mkdir()
            (root / "secret2" / "f.py").write_text("kept = 2\n", encoding="utf-8")
            (root / "keep.py").write_text("kept = 3\n", encoding="utf-8")

            res = pack_directory(root)
            self.assertNotIn("secret/b.py", res.included_files)
            self.assertNotIn("nested/secret/c.py", res.included_files)
            self.assertNotIn("docs/generated/d.py", res.included_files)
            self.assertNotIn("cache/g.py", res.included_files)
            # Anchored pattern must not match at other depths, and a
            # similarly named directory is not the ignored one.
            self.assertIn("other/generated/e.py", res.included_files)
            self.assertIn("secret2/f.py", res.included_files)
            self.assertIn("keep.py", res.included_files)
            self.assertNotIn("hidden", res.content)

    def test_gitignore_negation_rules(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".gitignore").write_text(
                "*.log\n!important.log\ndocs/*\n!docs/keep.md\n"
                "later.txt\n!later.txt\nlater.txt\n",
                encoding="utf-8",
            )
            for name in ("debug.log", "important.log", "later.txt", "keep.py"):
                (root / name).write_text("x = 1\n", encoding="utf-8")
            (root / "docs").mkdir()
            (root / "docs" / "drop.md").write_text("drop\n", encoding="utf-8")
            (root / "docs" / "keep.md").write_text("keep\n", encoding="utf-8")

            res = pack_directory(root)
            self.assertNotIn("debug.log", res.included_files)
            self.assertIn("important.log", res.included_files)
            self.assertNotIn("docs/drop.md", res.included_files)
            self.assertIn("docs/keep.md", res.included_files)
            # The last matching pattern decides, so a later plain
            # pattern re-excludes a previously negated file.
            self.assertNotIn("later.txt", res.included_files)
            self.assertIn("keep.py", res.included_files)

    def test_env_files_excluded_by_default(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".env").write_text("PASSWORD=real-password-value\n", encoding="utf-8")
            (root / ".env.local").write_text("TOKEN=real-token-value\n", encoding="utf-8")
            (root / ".env.example").write_text(
                "PASSWORD=placeholder-password\n", encoding="utf-8"
            )
            (root / "app.py").write_text("print('hi')\n", encoding="utf-8")

            res = pack_directory(root)
            self.assertNotIn(".env", res.included_files)
            self.assertNotIn(".env.local", res.included_files)
            self.assertNotIn("real-password-value", res.content)
            self.assertNotIn("real-token-value", res.content)
            # Templates are kept, but their values are still redacted.
            self.assertIn(".env.example", res.included_files)
            self.assertNotIn("placeholder-password", res.content)

    def test_generic_secret_assignments_redacted(self) -> None:
        text = (
            "PASSWORD=hunter2-value\n"
            'DB_PASSWORD = "quoted-password-value"\n'
            "export AUTH_TOKEN='quoted-token-value'\n"
            "api_key: yaml-key-value\n"
            '{"client_secret": "json-secret-value"}\n'
            "token_count = 42\n"
            "MAX_TOKENS=12000\n"
            "def f(token: str) -> None: ...\n"
        )
        out, count = redact_secrets(text)
        for leaked in (
            "hunter2-value",
            "quoted-password-value",
            "quoted-token-value",
            "yaml-key-value",
            "json-secret-value",
        ):
            self.assertNotIn(leaked, out)
        self.assertEqual(count, 5)
        # Non-secret lookalikes stay untouched.
        self.assertIn("token_count = 42", out)
        self.assertIn("MAX_TOKENS=12000", out)
        self.assertIn("token: str", out)

    def test_max_tokens_includes_header(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("a.py", "b.py", "c.py"):
                (root / name).write_text("x = 1\n" * 20, encoding="utf-8")

            for fmt in ("markdown", "xml"):
                unlimited = pack_directory(root, fmt=fmt)
                for budget in (0, 1, 5, 20, unlimited.estimated_tokens - 1):
                    res = pack_directory(root, fmt=fmt, max_tokens=budget)
                    self.assertLessEqual(res.estimated_tokens, budget)
                    self.assertEqual(res.estimated_tokens, len(res.content) // 4)
                # A budget below the header size yields empty output
                # rather than an over-budget header.
                tiny = pack_directory(root, fmt=fmt, max_tokens=1)
                self.assertEqual(tiny.content, "")
                self.assertEqual(tiny.included_files, [])

    def test_cli_writes_output_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "hello.py").write_text("print(1)\n", encoding="utf-8")
            out_file = root / "bundle.md"
            code = main([str(root), "-o", str(out_file)])
            self.assertEqual(code, 0)
            self.assertTrue(out_file.is_file())


if __name__ == "__main__":
    unittest.main()
