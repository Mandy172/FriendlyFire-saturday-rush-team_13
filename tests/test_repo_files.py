"""Repository hygiene: no committed symlinks, and static/ (served by Streamlit) holds only real files.

A stray link static/static -> <absolute local path> once crashed the Streamlit Cloud start-up.
"""
import shutil
import subprocess
import unittest
from pathlib import Path

import ui

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"


class RepoFilesTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("git") and (ROOT / ".git").exists(), "needs git and a checkout")
    def test_no_committed_symlinks(self):
        out = subprocess.run(["git", "ls-files", "-s"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
        links = [line.split("\t", 1)[1] for line in out.splitlines() if line.startswith("120000")]
        self.assertEqual(links, [], f"committed symlinks: {links}")

    def test_static_has_no_links(self):
        links = [str(p.relative_to(ROOT)) for p in STATIC.rglob("*") if p.is_symlink()]
        broken = [p for p in links if not (ROOT / p).exists()]
        self.assertEqual(broken, [], f"broken links in static/: {broken}")
        self.assertEqual(links, [], f"links in static/ (use real files): {links}")

    def test_fonts_are_real_files_at_the_css_url(self):
        self.assertEqual(ui.FONT_URL, "/app/static/fonts")
        for name in ("Poppins-Bold.ttf", "Poppins-Medium.ttf"):
            path = STATIC / "fonts" / name
            self.assertTrue(path.is_file() and not path.is_symlink(), name)
            self.assertGreater(path.stat().st_size, 10_000, name)
            self.assertIn(f"{ui.FONT_URL}/{name}", ui.CSS)


if __name__ == "__main__":
    unittest.main()
