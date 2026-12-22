import importlib.util
import os
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from skilllib import render_cursor_rule, split_frontmatter
from validate_skills import main, validate


class ValidatorTests(unittest.TestCase):
    def test_duplicate_frontmatter_keys(self):
        fields = "name: demo\ndescription: A fixture for validator tests\n"
        for key in ("name", "description"):
            with self.subTest(key=key):
                text = f"---\n{fields}{key} : replacement\n---\n# Demo\n"
                with self.assertRaisesRegex(ValueError, f"duplicate.*{key}"):
                    split_frontmatter(text)

    def test_unique_frontmatter_keys(self):
        text = "---\nname: demo\ndescription: Check this: a demo skill\n---\n\n# Demo\n"
        meta, body = split_frontmatter(text)
        self.assertEqual(meta, {"name": "demo", "description": "Check this: a demo skill"})
        self.assertEqual(body, "# Demo\n")

    def test_render_cursor_rule_escapes_literal_backslashes(self):
        rule = render_cursor_rule({"description": r"Check C:\tools\bin"}, "# Demo\n")
        self.assertEqual(rule.splitlines()[1], r'description: "Check C:\\tools\\bin"')

    def test_render_cursor_rule_preserves_double_quotes_next_to_backslashes(self):
        desc = r'Check "C:\tools\" before continuing.'
        rule = render_cursor_rule({"description": desc}, "# Demo\n")
        self.assertEqual(
            rule.splitlines()[1], r'description: "Check \"C:\\tools\\\" before continuing."'
        )

    def test_description_length_boundaries(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "demo"
            folder.mkdir()
            body = "# Demo\n"
            for length in (19, 20, 1024, 1025):
                with self.subTest(length=length):
                    description = "x" * length
                    (folder / "SKILL.md").write_text(
                        f"---\nname: demo\ndescription: {description}\n---\n\n{body}",
                        encoding="utf-8",
                    )
                    (folder / "rule.mdc").write_text(
                        render_cursor_rule({"description": description}, body), encoding="utf-8"
                    )
                    expected = [] if length in (20, 1024) else [
                        f"skills/demo: description must be 20-1024 chars (got {length})"
                    ]
                    self.assertEqual(validate([folder]), expected)

    def test_valid_skill_and_stale_generated_rule(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "demo"
            folder.mkdir()
            description = "A fixture for validator tests"
            body = "# Demo\n"
            (folder / "SKILL.md").write_text(
                f"---\nname: demo\ndescription: {description}\n---\n\n{body}",
                encoding="utf-8",
            )
            rule = folder / "rule.mdc"
            rule.write_text(render_cursor_rule({"description": description}, body), encoding="utf-8")
            self.assertEqual(validate([folder]), [])
            rule.write_text("stale\n", encoding="utf-8")
            self.assertIn("rule.mdc is out of date", validate([folder])[0])
            self.assertEqual(validate([folder], check_rules=False), [])

    def test_rule_errors_point_at_refresh_command(self):
        refresh = "python3 scripts/validate_skills.py --refresh"
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "demo"
            folder.mkdir()
            skill = folder / "SKILL.md"
            rule = folder / "rule.mdc"
            skill.write_text(
                "---\nname: demo\ndescription: A fixture for validator tests\n---\n\n# Demo\n",
                encoding="utf-8",
            )

            missing = validate([folder])
            self.assertEqual(len(missing), 1)
            self.assertIn("missing rule.mdc", missing[0])
            self.assertIn(refresh, missing[0])
            self.assertNotIn("build_cursor_rules.py", missing[0])

            rule.write_text("stale\n", encoding="utf-8")
            stale = validate([folder])
            self.assertEqual(len(stale), 1)
            self.assertIn("rule.mdc is out of date", stale[0])
            self.assertIn(refresh, stale[0])
            self.assertNotIn("build_cursor_rules.py", stale[0])
            self.assertNotEqual(missing[0], stale[0])

            before = {path: path.read_bytes() for path in (skill, rule)}
            stderr = StringIO()
            with patch("validate_skills.skill_dirs", return_value=[folder]), redirect_stderr(stderr):
                self.assertEqual(main([]), 1)
            self.assertIn("rule.mdc is out of date", stderr.getvalue())
            self.assertEqual({path: path.read_bytes() for path in (skill, rule)}, before)

    def test_unreadable_rule_does_not_hide_later_errors(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "demo"
            folder.mkdir()
            (folder / "SKILL.md").write_text(
                "---\nname: demo\ndescription: A fixture for validator tests\n---\n\n# Demo\n",
                encoding="utf-8",
            )
            rule = folder / "rule.mdc"
            rule.touch()
            other = Path(temp) / "other"
            other.mkdir()
            read_text = Path.read_text

            def read(path, *args, **kwargs):
                if path == rule:
                    raise PermissionError("access denied")
                return read_text(path, *args, **kwargs)

            with patch.object(Path, "read_text", read):
                self.assertEqual(validate([folder, other]), [
                    "skills/demo: rule.mdc: access denied",
                    "skills/other: missing SKILL.md",
                ])

    def test_validation_reports_stale_rule_without_rewriting_it(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "demo"
            folder.mkdir()
            (folder / "SKILL.md").write_text(
                "---\nname: demo\ndescription: A fixture for validator tests\n---\n\n# Demo\n",
                encoding="utf-8",
            )
            rule = folder / "rule.mdc"
            stale = b"stale rule\r\n"
            rule.write_bytes(stale)

            stderr = StringIO()
            with patch("validate_skills.skill_dirs", return_value=[folder]), redirect_stderr(stderr):
                self.assertEqual(main([]), 1)

            self.assertIn("skills/demo: rule.mdc is out of date", stderr.getvalue())
            self.assertIn("python3 scripts/validate_skills.py --refresh", stderr.getvalue())
            self.assertEqual(rule.read_bytes(), stale)

    def test_invalid_skill_source_prevents_rule_refresh(self):
        with tempfile.TemporaryDirectory() as temp:
            valid = Path(temp) / "demo"
            invalid = Path(temp) / "other"
            valid.mkdir()
            invalid.mkdir()
            (valid / "SKILL.md").write_text(
                "---\nname: demo\ndescription: A fixture for validator tests\n---\n\n# Demo\n",
                encoding="utf-8",
            )
            (invalid / "SKILL.md").write_text(
                "---\nname: other\ndescription: Too short\n---\n\n# Other\n",
                encoding="utf-8",
            )
            rule = valid / "rule.mdc"
            stale = b"stale rule\r\n"
            rule.write_bytes(stale)

            stderr = StringIO()
            with patch("validate_skills.skill_dirs", return_value=[valid, invalid]), redirect_stderr(stderr):
                self.assertEqual(main(["--refresh"]), 1)
            self.assertIn("skills/other: description must be 20-1024 chars", stderr.getvalue())
            self.assertEqual(rule.read_bytes(), stale)
            self.assertFalse((invalid / "rule.mdc").exists())

    def test_refresh_rejects_whitespace_only_skill_body(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "demo"
            folder.mkdir()
            skill = folder / "SKILL.md"
            rule = folder / "rule.mdc"
            header = "---\nname: demo\ndescription: A fixture for validator tests\n---\n"
            skill.write_text(header + "\n \t\n", encoding="utf-8")

            with patch("validate_skills.skill_dirs", return_value=[folder]):
                stderr = StringIO()
                with redirect_stderr(stderr):
                    self.assertEqual(main(["--refresh"]), 1)
                self.assertIn("skills/demo: SKILL.md body is empty", stderr.getvalue())
                self.assertFalse(rule.exists())

                body = "# Demo\n"
                skill.write_text(header + "\n" + body, encoding="utf-8")
                self.assertEqual(main(["--refresh"]), 0)
                self.assertIn(body.strip(), rule.read_text(encoding="utf-8"))

    def test_refresh_from_crlf_skill_file(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "demo"
            folder.mkdir()
            description = "A fixture for validator tests"
            body = "# Demo\n"
            (folder / "SKILL.md").write_bytes(
                f"---\r\nname: demo\r\ndescription: {description}\r\n---\r\n\r\n{body}".encode("utf-8")
            )
            rule = folder / "rule.mdc"

            with patch("validate_skills.skill_dirs", return_value=[folder]):
                self.assertEqual(main(["--refresh"]), 0)
                content = rule.read_text(encoding="utf-8")
                self.assertEqual(content, render_cursor_rule({"description": description}, body))
                self.assertIn(description, content)
                self.assertIn(body.strip(), content)
                self.assertEqual(main([]), 0)

    def test_refresh_preserves_colon_and_unicode_in_description(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "skills" / "demo"
            folder.mkdir(parents=True)
            description = "Review CLI output: keep café labels readable"
            (folder / "SKILL.md").write_text(
                f"---\nname: demo\ndescription: {description}\n---\n\n# Demo\n",
                encoding="utf-8",
            )
            with patch("validate_skills.skill_dirs", return_value=[folder]):
                self.assertEqual(main(["--refresh"]), 0)
                self.assertIn(description, (folder / "rule.mdc").read_text(encoding="utf-8"))
                self.assertEqual(main([]), 0)

    def test_refresh_preserves_matching_rule_and_repairs_changed_rules(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "demo"
            folder.mkdir()
            description = "A fixture for validator tests"
            body = "# Demo\n"
            (folder / "SKILL.md").write_text(
                f"---\nname: demo\ndescription: {description}\n---\n\n{body}",
                encoding="utf-8",
            )
            rule = folder / "rule.mdc"
            expected = render_cursor_rule({"description": description}, body)
            with patch("validate_skills.skill_dirs", return_value=[folder]):
                for initial in (None, b"old rule", "café".encode("latin-1")):
                    with self.subTest(initial=initial):
                        if initial is not None:
                            rule.write_bytes(initial)
                        self.assertEqual(main(["--refresh"]), 0)
                        self.assertEqual(rule.read_text(encoding="utf-8"), expected)

                os.utime(rule, (1_000_000_000, 1_000_000_000))
                before = rule.stat().st_mtime_ns
                self.assertEqual(main(["--refresh"]), 0)
                self.assertEqual(rule.stat().st_mtime_ns, before)

    def test_refresh_rejects_name_mismatch_with_folder(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "demo"
            folder.mkdir()
            skill = folder / "SKILL.md"
            rule = folder / "rule.mdc"
            description = "A fixture for validator tests"
            body = "# Demo\n"
            skill.write_text(
                f"---\nname: another-skill\ndescription: {description}\n---\n\n{body}",
                encoding="utf-8",
            )

            stderr = StringIO()
            with patch("validate_skills.skill_dirs", return_value=[folder]):
                with redirect_stderr(stderr):
                    self.assertEqual(main(["--refresh"]), 1)
                self.assertIn("skills/demo: name 'another-skill' must match the folder name 'demo'", stderr.getvalue())
                self.assertFalse(rule.exists())

                skill.write_text(
                    f"---\nname: demo\ndescription: {description}\n---\n\n{body}",
                    encoding="utf-8",
                )
                self.assertEqual(main(["--refresh"]), 0)
                self.assertEqual(rule.read_text(encoding="utf-8"), render_cursor_rule({"description": description}, body))

    def test_invalid_utf8_rule_does_not_stop_validation(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "demo"
            folder.mkdir()
            (folder / "SKILL.md").write_text(
                "---\nname: demo\ndescription: A fixture for validator tests\n---\n\n# Demo\n",
                encoding="utf-8",
            )
            (folder / "rule.mdc").write_bytes(b"\xff")
            other = Path(temp) / "other"
            other.mkdir()

            stderr = StringIO()
            with patch("validate_skills.skill_dirs", return_value=[folder, other]):
                with redirect_stderr(stderr):
                    self.assertEqual(main([]), 1)
            message = stderr.getvalue()
            self.assertIn("skills/demo: rule.mdc", message)
            self.assertIn("UTF-8", message)
            self.assertIn("skills/other: missing SKILL.md", message)
            self.assertNotIn("Traceback", message)

    def test_unreadable_skill_does_not_stop_validation(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "demo"
            folder.mkdir()
            source = folder / "SKILL.md"
            source.touch()
            other = Path(temp) / "other"
            other.mkdir()

            with patch.object(Path, "read_text", side_effect=OSError("read failed")):
                errors = validate([folder, other])
            self.assertIn("skills/demo: SKILL.md: read failed", errors)
            self.assertIn("skills/other: missing SKILL.md", errors)

    def test_invalid_utf8_skill_reports_both_source_errors_without_traceback(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "demo"
            folder.mkdir()
            (folder / "SKILL.md").write_bytes(b"\xff")
            other = Path(temp) / "other"
            other.mkdir()

            stderr = StringIO()
            with patch("validate_skills.skill_dirs", return_value=[folder, other]), redirect_stderr(stderr):
                self.assertEqual(main([]), 1)
            errors = stderr.getvalue()
            self.assertIn("skills/demo: SKILL.md:", errors)
            self.assertIn("utf-8", errors.lower())
            self.assertIn("skills/other: missing SKILL.md", errors)
            self.assertNotIn("Traceback", errors)

    def test_skill_becomes_unreadable_during_refresh(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "demo"
            folder.mkdir()
            source = folder / "SKILL.md"
            source.write_text(
                "---\nname: demo\ndescription: A fixture for validator tests\n---\n\n# Demo\n",
                encoding="utf-8",
            )
            stderr = StringIO()
            reads = [source.read_text(encoding="utf-8"), OSError("read failed")]
            with patch("validate_skills.skill_dirs", return_value=[folder]), redirect_stderr(stderr):
                with patch.object(Path, "read_text", side_effect=reads):
                    self.assertEqual(main(["--refresh"]), 1)
            self.assertIn("skills/demo: SKILL.md: read failed", stderr.getvalue())
            self.assertFalse((folder / "rule.mdc").exists())

    def test_refresh_skips_unreadable_rule_and_updates_next_skill(self):
        with tempfile.TemporaryDirectory() as temp:
            folders = [Path(temp) / name for name in ("first", "second")]
            description = "A fixture for validator tests"
            for folder in folders:
                folder.mkdir()
                (folder / "SKILL.md").write_text(
                    f"---\nname: {folder.name}\ndescription: {description}\n---\n\n# Demo\n",
                    encoding="utf-8",
                )
            blocked = folders[0] / "rule.mdc"
            blocked.write_bytes(b"keep this rule")
            real_read = Path.read_text

            def read(path, *args, **kwargs):
                if path == blocked:
                    raise PermissionError("access denied")
                return real_read(path, *args, **kwargs)

            stderr = StringIO()
            with patch("validate_skills.skill_dirs", return_value=folders), redirect_stderr(stderr):
                with patch.object(Path, "read_text", read):
                    self.assertEqual(main(["--refresh"]), 1)
            self.assertIn("skills/first: rule.mdc: access denied", stderr.getvalue())
            self.assertNotIn("Traceback", stderr.getvalue())
            self.assertEqual(blocked.read_bytes(), b"keep this rule")
            self.assertEqual(
                (folders[1] / "rule.mdc").read_text(encoding="utf-8"),
                render_cursor_rule({"description": description}, "# Demo\n"),
            )

    def test_unwritable_rule_does_not_stop_refresh_of_later_skills(self):
        with tempfile.TemporaryDirectory() as temp:
            first = Path(temp) / "demo"
            second = Path(temp) / "other"
            first.mkdir()
            second.mkdir()
            (first / "SKILL.md").write_text(
                "---\nname: demo\ndescription: A fixture for validator tests\n---\n\n# Demo\n",
                encoding="utf-8",
            )
            (second / "SKILL.md").write_text(
                "---\nname: other\ndescription: Another fixture for validator tests\n---\n\n# Other\n",
                encoding="utf-8",
            )
            blocked = first / "rule.mdc"
            real_write_text = Path.write_text

            def write_text(path, *args, **kwargs):
                if path == blocked:
                    raise PermissionError("access denied")
                return real_write_text(path, *args, **kwargs)

            stderr = StringIO()
            with patch("validate_skills.skill_dirs", return_value=[first, second]), redirect_stderr(stderr):
                with patch.object(Path, "write_text", write_text):
                    self.assertEqual(main(["--refresh"]), 1)
            message = stderr.getvalue()
            self.assertIn("skills/demo: rule.mdc: access denied", message)
            self.assertNotIn("Traceback", message)
            self.assertFalse(blocked.exists())
            self.assertEqual(
                (second / "rule.mdc").read_text(encoding="utf-8"),
                render_cursor_rule(
                    {"description": "Another fixture for validator tests"}, "# Other\n"
                ),
            )

    def test_missing_skill_and_empty_repository(self):
        with tempfile.TemporaryDirectory() as temp:
            self.assertIn("missing SKILL.md", validate([Path(temp)])[0])
        self.assertEqual(validate([]), ["no skills found in skills/"])

    def test_validation_works_outside_checkout_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            result = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "validate_skills.py")],
                cwd=temp, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("skills validated", result.stdout)
            self.assertEqual(list(Path(temp).iterdir()), [])


class BuildCursorRulesTests(unittest.TestCase):
    def test_main_builds_only_the_discovered_skill(self):
        import build_cursor_rules

        def rule_times():
            return {p: p.stat().st_mtime_ns for p in (ROOT / "skills").glob("*/rule.mdc")}

        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "demo"
            folder.mkdir()
            meta = {"name": "demo", "description": "Build a temporary Cursor rule"}
            body = "# Demo\n"
            (folder / "SKILL.md").write_text(
                f"---\nname: demo\ndescription: {meta['description']}\n---\n\n{body}",
                encoding="utf-8",
            )
            before = rule_times()
            stdout = StringIO()
            with patch("build_cursor_rules.skill_dirs", return_value=[folder]), redirect_stdout(stdout):
                build_cursor_rules.main()

            self.assertEqual((folder / "rule.mdc").read_text(encoding="utf-8"), render_cursor_rule(meta, body))
            self.assertEqual(stdout.getvalue(), "wrote demo/rule.mdc\n")
            self.assertEqual(rule_times(), before)


class BuildCursorRulesImportTests(unittest.TestCase):
    def test_import_and_reload_do_not_build_or_touch_generated_rules(self):
        generated = sorted((ROOT / "skills").glob("*/rule.mdc"))
        self.assertTrue(generated, "expected committed rule.mdc fixtures")
        before = {path: path.stat().st_mtime_ns for path in generated}

        name = "build_cursor_rules_import_probe"
        self.addCleanup(sys.modules.pop, name, None)
        self.addCleanup(sys.modules.pop, "build_cursor_rules", None)

        spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / "build_cursor_rules.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module

        with patch("skilllib.skill_dirs", return_value=[]) as skill_dirs_mock:
            spec.loader.exec_module(module)
            skill_dirs_mock.assert_not_called()
            self.assertTrue(callable(module.main))

            # Re-execute the module source as a reload (importlib.reload would
            # re-resolve the probe name through sys.path and fail to find it).
            reloaded = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(reloaded)
            skill_dirs_mock.assert_not_called()

        self.assertEqual({path: path.stat().st_mtime_ns for path in generated}, before)
        self.assertEqual(module.__name__, name)
        self.assertEqual(reloaded.__name__, name)


@unittest.skipUnless(os.name == "posix", "installer requires Bash")
class InstallerTests(unittest.TestCase):
    def test_help_prints_usage_without_writing_files(self):
        with tempfile.TemporaryDirectory() as temp:
            result = subprocess.run(
                ["bash", str(ROOT / "scripts" / "install.sh"), "--help"],
                cwd=temp, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("usage:", result.stdout)
            self.assertIn("all skills", result.stdout)
            self.assertIn("--project", result.stdout)
            self.assertEqual(result.stderr, "")
            self.assertEqual(list(Path(temp).iterdir()), [])

    def test_usage_errors_exit_without_writing_files(self):
        with tempfile.TemporaryDirectory() as temp:
            for label, args in (
                ("no arguments", []),
                ("unknown target", ["unknown"]),
            ):
                with self.subTest(case=label):
                    result = subprocess.run(
                        ["bash", str(ROOT / "scripts" / "install.sh"), *args],
                        cwd=temp, capture_output=True, text=True,
                    )
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertIn("usage:", result.stderr)
                    self.assertEqual(result.stdout, "")
                    self.assertEqual(list(Path(temp).iterdir()), [])

    def test_reinstall_preserves_existing_files(self):
        with tempfile.TemporaryDirectory() as temp:
            skill = Path(temp) / ".claude" / "skills" / "code-review"
            skill.mkdir(parents=True)
            note = skill / "note.txt"
            note.write_text("keep me\n")
            subprocess.run(
                ["bash", str(ROOT / "scripts" / "install.sh"), "claude", "--project", "code-review"],
                cwd=temp, check=True, capture_output=True,
            )
            self.assertEqual(note.read_text(), "keep me\n")
            self.assertEqual((skill / "SKILL.md").read_bytes(),
                             (ROOT / "skills" / "code-review" / "SKILL.md").read_bytes())

    def test_project_install_does_not_require_home(self):
        with tempfile.TemporaryDirectory() as temp:
            env = os.environ.copy()
            env.pop("HOME", None)
            result = subprocess.run(
                ["bash", str(ROOT / "scripts" / "install.sh"), "claude", "--project", "code-review"],
                cwd=temp, env=env, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            installed = Path(temp) / ".claude" / "skills" / "code-review" / "SKILL.md"
            self.assertEqual(installed.read_bytes(),
                             (ROOT / "skills" / "code-review" / "SKILL.md").read_bytes())

    def test_global_install_still_uses_home(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / "project"
            project.mkdir()
            home = Path(temp) / "home"
            home.mkdir()
            env = dict(os.environ, HOME=str(home))
            result = subprocess.run(
                ["bash", str(ROOT / "scripts" / "install.sh"), "claude", "code-review"],
                cwd=project, env=env, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            installed = home / ".claude" / "skills" / "code-review" / "SKILL.md"
            self.assertEqual(installed.read_bytes(),
                             (ROOT / "skills" / "code-review" / "SKILL.md").read_bytes())
            self.assertFalse((project / ".claude").exists())

    def test_global_install_without_home_explains_the_problem(self):
        with tempfile.TemporaryDirectory() as temp:
            for label, home in (("unset", None), ("empty", "")):
                with self.subTest(home=label):
                    env = os.environ.copy()
                    if home is None:
                        env.pop("HOME", None)
                    else:
                        env["HOME"] = home
                    result = subprocess.run(
                        ["bash", str(ROOT / "scripts" / "install.sh"), "claude", "code-review"],
                        cwd=temp, env=env, capture_output=True, text=True,
                    )
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("HOME", result.stderr)
                    self.assertIn("--project", result.stderr)
                    self.assertEqual(list(Path(temp).iterdir()), [])

    def test_missing_source_file_prevents_any_install(self):
        with tempfile.TemporaryDirectory() as temp:
            checkout = Path(temp) / "checkout"
            (checkout / "scripts").mkdir(parents=True)
            (checkout / "scripts" / "install.sh").write_bytes(
                (ROOT / "scripts" / "install.sh").read_bytes()
            )
            complete = checkout / "skills" / "demo"
            complete.mkdir(parents=True)
            (complete / "SKILL.md").write_text("# Demo\n", encoding="utf-8")
            (complete / "rule.mdc").write_text("demo rule\n", encoding="utf-8")
            broken = checkout / "skills" / "broken"
            broken.mkdir(parents=True)

            result = subprocess.run(
                ["bash", str(checkout / "scripts" / "install.sh"),
                 "claude", "--project", "demo", "broken"],
                cwd=temp, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn("broken", result.stderr)
            self.assertIn("SKILL.md", result.stderr)
            self.assertFalse((Path(temp) / ".claude").exists())

            # The cursor target needs rule.mdc instead: a skill with SKILL.md
            # but no rule.mdc must also stop the whole install.
            (broken / "SKILL.md").write_text("# Broken\n", encoding="utf-8")
            result = subprocess.run(
                ["bash", str(checkout / "scripts" / "install.sh"), "cursor", "demo", "broken"],
                cwd=temp, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn("broken", result.stderr)
            self.assertIn("rule.mdc", result.stderr)
            self.assertFalse((Path(temp) / ".cursor").exists())

    def test_invalid_skill_leaves_project_unmodified(self):
        with tempfile.TemporaryDirectory() as temp:
            result = subprocess.run(
                ["bash", str(ROOT / "scripts" / "install.sh"), "cursor", "code-review", "Unknown"],
                cwd=temp, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("unknown skill", result.stderr)
            self.assertFalse((Path(temp) / ".cursor").exists())

    def test_project_install_does_not_follow_destination_symlink(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / "project"
            project.mkdir()
            elsewhere = Path(temp) / "elsewhere"
            elsewhere.mkdir()
            (project / ".cursor").symlink_to(elsewhere, target_is_directory=True)
            result = subprocess.run(
                ["bash", str(ROOT / "scripts" / "install.sh"), "cursor", "code-review"],
                cwd=project, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 1)
            self.assertEqual(list(elsewhere.iterdir()), [])

    def test_cursor_installs_only_selected_rules(self):
        with tempfile.TemporaryDirectory() as temp:
            names = ("code-review", "commit-message")
            result = subprocess.run(
                ["bash", str(ROOT / "scripts" / "install.sh"), "cursor", *names],
                cwd=temp, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            rules = Path(temp) / ".cursor" / "rules"
            self.assertEqual({path.name for path in rules.iterdir()},
                             {f"{name}.mdc" for name in names})
            for name in names:
                self.assertEqual((rules / f"{name}.mdc").read_bytes(),
                                 (ROOT / "skills" / name / "rule.mdc").read_bytes(), name)

    def test_cursor_installs_all_skills_by_default(self):
        with tempfile.TemporaryDirectory() as temp:
            checkout = Path(temp) / "checkout"
            installer = checkout / "scripts" / "install.sh"
            installer.parent.mkdir(parents=True)
            installer.write_bytes(
                (ROOT / "scripts" / "install.sh").read_bytes()
            )

            names = ("demo", "other")
            for name in names:
                skill = checkout / "skills" / name
                skill.mkdir(parents=True)
                (skill / "rule.mdc").write_bytes(
                    f"{name} rule\n".encode("utf-8")
                )

            project = Path(temp) / "project"
            project.mkdir()
            result = subprocess.run(
                ["bash", str(installer), "cursor"],
                cwd=project, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)

            rules = project / ".cursor" / "rules"
            self.assertEqual(
                {path.name for path in rules.iterdir()},
                {f"{name}.mdc" for name in names},
            )
            for name in names:
                self.assertEqual(
                    (rules / f"{name}.mdc").read_bytes(),
                    (checkout / "skills" / name / "rule.mdc").read_bytes(),
                )

    def test_cursor_install_from_checkout_path_with_spaces(self):
        with tempfile.TemporaryDirectory() as temp:
            checkout = Path(temp) / "toolbelt checkout"
            installer = checkout / "scripts" / "install.sh"
            installer.parent.mkdir(parents=True)
            installer.write_bytes((ROOT / "scripts" / "install.sh").read_bytes())
            for name in ("selected", "other"):
                skill = checkout / "skills" / name
                skill.mkdir(parents=True)
                (skill / "rule.mdc").write_bytes(f"{name} rule\n".encode())

            project = Path(temp) / "project"
            project.mkdir()
            result = subprocess.run(
                ["bash", str(installer), "cursor", "selected"],
                cwd=project, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            rules = project / ".cursor" / "rules"
            self.assertEqual(list(rules.iterdir()), [rules / "selected.mdc"])
            self.assertEqual((rules / "selected.mdc").read_bytes(), b"selected rule\n")

    def test_cursor_install_from_project_path_with_spaces(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / "my project"
            project.mkdir()
            result = subprocess.run(
                ["bash", str(ROOT / "scripts" / "install.sh"), "cursor", "code-review"],
                cwd=project, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            installed = project / ".cursor" / "rules" / "code-review.mdc"
            self.assertEqual(installed.read_bytes(),
                             (ROOT / "skills" / "code-review" / "rule.mdc").read_bytes())
            self.assertEqual([path.name for path in (project / ".cursor" / "rules").iterdir()],
                             ["code-review.mdc"])

    def test_explicit_rule_list_installs_only_selected_rules(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / "project"
            project.mkdir()
            result = subprocess.run(
                ["bash", str(ROOT / "scripts" / "install.sh"), "cursor", "code-review", "commit-message"],
                cwd=project, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            rules_dir = project / ".cursor" / "rules"
            self.assertEqual(
                sorted(path.name for path in rules_dir.iterdir()),
                ["code-review.mdc", "commit-message.mdc"],
            )
            for name in ("code-review", "commit-message"):
                self.assertEqual(
                    (rules_dir / f"{name}.mdc").read_bytes(),
                    (ROOT / "skills" / name / "rule.mdc").read_bytes(),
                )

    def test_install_respects_umask_and_preserves_existing_mode(self):
        with tempfile.TemporaryDirectory() as temp:
            rules = Path(temp) / ".cursor" / "rules"
            rules.mkdir(parents=True)
            existing = rules / "code-review.mdc"
            existing.write_text("old rule\n")
            existing.chmod(0o640)

            result = subprocess.run(
                ["bash", str(ROOT / "scripts" / "install.sh"),
                 "cursor", "code-review", "commit-message"],
                cwd=temp, capture_output=True, text=True, umask=0o022,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(existing.stat().st_mode & 0o777, 0o640)
            created = rules / "commit-message.mdc"
            self.assertEqual(created.stat().st_mode & 0o777, 0o644)
