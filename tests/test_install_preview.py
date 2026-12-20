"""Exercise the installer against real skills in disposable projects."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
INSTALL = ROOT / "scripts" / "install.sh"


@unittest.skipIf(os.name == "nt", "requires Bash and POSIX symlinks")
class InstallPreviewTests(unittest.TestCase):
    def run_install(self, cwd, *args, env=None):
        return subprocess.run(
            ["bash", str(INSTALL), *args],
            cwd=cwd, env=env, text=True, capture_output=True, timeout=10,
        )

    @staticmethod
    def snapshot(project):
        return {
            p.relative_to(project).as_posix(): (None if p.is_dir() else p.read_bytes())
            for p in project.rglob("*")
        }

    def test_cursor_preview_distinguishes_three_states_without_writes(self):
        with tempfile.TemporaryDirectory(prefix="project with spaces ") as temp:
            project = Path(temp)
            first = self.run_install(project, "cursor", "code-review", "write-tests")
            self.assertEqual(first.returncode, 0, first.stderr)
            rules = project / ".cursor" / "rules"
            (rules / "code-review.mdc").write_text("local-only note\n")
            (rules / "personal.mdc").write_text("neighbor\n")
            before = self.snapshot(project)

            result = self.run_install(
                project, "cursor", "code-review", "write-tests", "--dry-run", "commit-message"
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.splitlines(), [
                "REPLACE   ./.cursor/rules/code-review.mdc",
                "UNCHANGED ./.cursor/rules/write-tests.mdc",
                "CREATE    ./.cursor/rules/commit-message.mdc",
            ])
            self.assertNotIn("local-only note", result.stdout)
            self.assertEqual(self.snapshot(project), before)

            applied = self.run_install(
                project, "cursor", "code-review", "write-tests", "commit-message"
            )
            self.assertEqual(applied.returncode, 0, applied.stderr)
            self.assertEqual(
                (rules / "code-review.mdc").read_bytes(),
                (ROOT / "skills" / "code-review" / "rule.mdc").read_bytes(),
            )
            self.assertTrue((rules / "commit-message.mdc").is_file())
            self.assertEqual((rules / "personal.mdc").read_text(), "neighbor\n")

    def test_local_skill_preview_does_not_require_home_or_create_directories(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp)
            env = os.environ.copy()
            env.pop("HOME", None)
            result = self.run_install(
                project, "claude", "--project", "--dry-run", "code-review", env=env
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, "CREATE    ./.claude/skills/code-review/SKILL.md\n")
            self.assertEqual(list(project.iterdir()), [])

            blocked = self.run_install(project, "claude", "--dry-run", "code-review", env=env)
            self.assertEqual(blocked.returncode, 1)
            self.assertIn("HOME", blocked.stderr)

    def test_global_preview_is_read_only(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp) / "home with spaces"
            home.mkdir()
            env = dict(os.environ, HOME=str(home))
            result = self.run_install(
                temp, "claude", "code-review", "--dry-run", env=env
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, f"CREATE    {home}/.claude/skills/code-review/SKILL.md\n")
            self.assertEqual(list(home.iterdir()), [])

    def test_blocked_later_destination_prevents_any_apply(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp)
            rules = project / ".cursor" / "rules"
            rules.mkdir(parents=True)
            elsewhere = project / "outside.mdc"
            elsewhere.write_text("keep me\n")
            (rules / "commit-message.mdc").symlink_to(elsewhere)

            args = ("cursor", "code-review", "commit-message")
            preview = self.run_install(project, *args, "--dry-run")
            self.assertEqual(preview.returncode, 1)
            self.assertIn("CREATE    ./.cursor/rules/code-review.mdc", preview.stdout)
            self.assertIn("BLOCKED   ./.cursor/rules/commit-message.mdc", preview.stdout)
            applied = self.run_install(project, *args)
            self.assertEqual(applied.returncode, 1)
            self.assertFalse((rules / "code-review.mdc").exists())
            self.assertTrue((rules / "commit-message.mdc").is_symlink())
            self.assertEqual(elsewhere.read_text(), "keep me\n")

    def test_preview_rejects_a_fifo_without_reading_it(self):
        with tempfile.TemporaryDirectory() as temp:
            rules = Path(temp) / ".cursor" / "rules"
            rules.mkdir(parents=True)
            fifo = rules / "code-review.mdc"
            os.mkfifo(fifo)
            result = self.run_install(temp, "cursor", "code-review", "--dry-run")
            self.assertEqual(result.returncode, 1)
            self.assertIn("BLOCKED", result.stdout)
            self.assertTrue(fifo.is_fifo())

    def test_preview_all_rules_has_no_side_effects(self):
        with tempfile.TemporaryDirectory() as temp:
            result = self.run_install(temp, "cursor", "--dry-run")
            self.assertEqual(result.returncode, 0, result.stderr)
            planned = {line.split()[-1] for line in result.stdout.splitlines()}
            expected = {f"./.cursor/rules/{p.parent.name}.mdc" for p in ROOT.glob("skills/*/rule.mdc")}
            self.assertEqual(planned, expected)
            self.assertFalse((Path(temp) / ".cursor").exists())
