"""Unit tests for skill_sync.py: spec validation and mirror synchronization on a throwaway repo."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import skill_sync as ss  # noqa: E402

VALID_FRONTMATTER = """---
name: pico-sdk
description: "The one skill to test them all. Use for any test task."
license: CC-BY-4.0
metadata:
  author: tester
  version: "1.0"
---
# Body

See `references/guide.md` and run `scripts/tool.py`.
"""


def make_repo(tmp: str) -> Path:
    root = Path(tmp)
    (root / "marketplace.json").write_text("{}")
    (root / "pico-sdk" / ".zcode-plugin").mkdir(parents=True)
    (root / "pico-sdk" / ".zcode-plugin" / "plugin.json").write_text("{}")
    skill = root / "pico-sdk" / "skills" / "pico-sdk"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(VALID_FRONTMATTER)
    (skill / "references").mkdir()
    (skill / "references" / "guide.md").write_text("guide\n")
    (skill / "scripts").mkdir()
    (skill / "scripts" / "tool.py").write_text("print('ok')\n")
    return root


class ValidationTests(unittest.TestCase):
    def test_valid_skill_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill = make_repo(tmp) / "pico-sdk" / "skills" / "pico-sdk"
            self.assertEqual(ss.validate_skill(skill), [])

    def test_missing_frontmatter(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill = make_repo(tmp) / "pico-sdk" / "skills" / "pico-sdk"
            (skill / "SKILL.md").write_text("no frontmatter\n")
            problems = ss.validate_skill(skill)
            self.assertTrue(any(p["severity"] == "error" for p in problems))

    def test_name_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill = make_repo(tmp) / "pico-sdk" / "skills" / "pico-sdk"
            for bad, why in [("Pico-SDK", "uppercase"), ("-pico-sdk", "leading hyphen"), ("pico--sdk", "double hyphen")]:
                with self.subTest(why):
                    text = VALID_FRONTMATTER.replace("name: pico-sdk", f"name: {bad}")
                    (skill / "SKILL.md").write_text(text)
                    problems = ss.validate_skill(skill)
                    self.assertTrue(any("name" in p["message"] for p in problems if p["severity"] == "error"), bad)

    def test_name_must_match_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill = make_repo(tmp) / "pico-sdk" / "skills" / "pico-sdk"
            (skill / "SKILL.md").write_text(VALID_FRONTMATTER.replace("name: pico-sdk", "name: other-skill"))
            problems = ss.validate_skill(skill)
            self.assertTrue(any("directory name" in p["message"] for p in problems))

    def test_description_length_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill = make_repo(tmp) / "pico-sdk" / "skills" / "pico-sdk"
            long = "x" * (ss.SKILL_DESCRIPTION_MAX + 1)
            (skill / "SKILL.md").write_text(VALID_FRONTMATTER.replace(
                "The one skill to test them all. Use for any test task.", long))
            problems = ss.validate_skill(skill)
            self.assertTrue(any("description is" in p["message"] for p in problems))

    def test_referenced_paths_must_exist(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill = make_repo(tmp) / "pico-sdk" / "skills" / "pico-sdk"
            (skill / "SKILL.md").write_text(VALID_FRONTMATTER + "\nSee `references/missing.md`.\n")
            problems = ss.validate_skill(skill)
            self.assertTrue(any("references/missing.md" in p["message"] for p in problems))

    def test_broken_script_fails_compile(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill = make_repo(tmp) / "pico-sdk" / "skills" / "pico-sdk"
            (skill / "scripts" / "tool.py").write_text("def broken(:\n")
            problems = ss.validate_skill(skill)
            self.assertTrue(any("does not compile" in p["message"] for p in problems))

    def test_parse_frontmatter_quotes_and_metadata(self):
        fm = ss.parse_frontmatter(VALID_FRONTMATTER)
        self.assertEqual(fm["name"], "pico-sdk")
        self.assertEqual(fm["license"], "CC-BY-4.0")
        self.assertEqual(fm["metadata"], {"author": "tester", "version": "1.0"})


class SyncTests(unittest.TestCase):
    def test_sync_creates_exact_mirrors_and_detects_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_repo(tmp)
            source = root / "pico-sdk" / "skills" / "pico-sdk"
            targets = {".agents": root / ".agents" / "skills" / "pico-sdk", ".claude": root / ".claude" / "skills" / "pico-sdk"}
            entries = ss.sync_all(source, targets, check_only=False)
            self.assertTrue(all(e["ok"] for e in entries))
            entries = ss.sync_all(source, targets, check_only=True)
            self.assertTrue(all(e["ok"] for e in entries))
            # drift: edit a mirror, then the check must catch it
            (targets[".agents"] / "SKILL.md").write_text("tampered")
            entries = ss.sync_all(source, targets, check_only=True)
            agents = [e for e in entries if e["label"] == ".agents"][0]
            self.assertFalse(agents["ok"])
            self.assertTrue(any("differs" in p for p in agents["problems"]))
            # a stray extra file in the mirror is also drift
            (targets[".claude"] / "extra.md").write_text("x")
            entries = ss.sync_all(source, targets, check_only=True)
            claude = [e for e in entries if e["label"] == ".claude"][0]
            self.assertTrue(any("extra in mirror" in p for p in claude["problems"]))

    def test_sync_ignores_pycache(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_repo(tmp)
            source = root / "pico-sdk" / "skills" / "pico-sdk"
            (source / "scripts" / "__pycache__").mkdir()
            (source / "scripts" / "__pycache__" / "tool.cpython-39.pyc").write_bytes(b"\x00")
            snap = ss.snapshot(source)
            self.assertNotIn("scripts/__pycache__/tool.cpython-39.pyc", snap)

    def test_mirrors_never_contain_pycache(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_repo(tmp)
            source = root / "pico-sdk" / "skills" / "pico-sdk"
            (source / "scripts" / "__pycache__").mkdir()
            (source / "scripts" / "__pycache__" / "x.cpython-39.pyc").write_bytes(b"\x00")
            targets = {".agents": root / ".agents" / "skills" / "pico-sdk"}
            entries = ss.sync_all(source, targets, check_only=False)
            self.assertTrue(entries[0]["ok"])
            mirror = targets[".agents"]
            self.assertFalse((mirror / "scripts" / "__pycache__").exists())
            self.assertTrue(ss.sync_all(source, targets, check_only=True)[0]["ok"])

    def test_repo_root_discovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_repo(tmp)
            deep = root / "pico-sdk" / "skills" / "pico-sdk" / "scripts"
            self.assertEqual(ss.repo_root(deep), root)


if __name__ == "__main__":
    unittest.main(verbosity=2)
