from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ctxpack.cli import main
from ctxpack.packer import pack_directory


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
