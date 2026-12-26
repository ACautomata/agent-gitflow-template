"""Template-only files are removed in repositories created from this template."""

from __future__ import annotations

import importlib.util
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import ExitStack, redirect_stdout
from pathlib import Path
from subprocess import run
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
BOOTSTRAP_PATH = ROOT / ".github" / "bootstrap_repo.py"
MAKEFILE_PATH = ROOT / "Makefile"
TEMPLATE_ONLY = ("tests", ".env.example")
KEPT_FILES = ("README.md", "REVIEW.md")


class ModuleLoader:
    def load(self, name: str, path: Path) -> object:
        spec = importlib.util.spec_from_file_location(name, path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        return module


bootstrap_repo = ModuleLoader().load("bootstrap_repo_template_cleanup", BOOTSTRAP_PATH)


class TemplateCleanupEnvironment:
    """Throwaway repository root containing template-only paths and unrelated files."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def populate(self) -> None:
        (self.root / "tests").mkdir(parents=True)
        (self.root / "tests" / "test_sample.py").write_text("", encoding="utf-8")
        (self.root / ".env.example").write_text("KEY=\n", encoding="utf-8")
        (self.root / ".gitignore").write_text("__pycache__/\n*.py[codz]\n", encoding="utf-8")
        for name in KEPT_FILES:
            (self.root / name).write_text("# Project\n", encoding="utf-8")
        self.git("init", "--quiet")
        self.git("add", "--all")
        self.git("commit", "--quiet", "-m", "initial template commit")

    def git(self, *args: str) -> subprocess.CompletedProcess[str]:
        completed = run(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", *args],
            cwd=self.root,
            text=True,
            capture_output=True,
            env={**os.environ, "GIT_CONFIG_NOSYSTEM": "1"},
        )
        assert completed.returncode == 0, completed.stderr
        return completed

    def remaining(self) -> list[str]:
        return [relative for relative in TEMPLATE_ONLY if (self.root / relative).exists()]


class TemplateCleanupTest(unittest.TestCase):
    def setUp(self) -> None:
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.environment = TemplateCleanupEnvironment(root)
        self.environment.populate()
        self.enterContext(mock.patch.object(bootstrap_repo, "ROOT", root))
        self.enterContext(mock.patch.object(bootstrap_repo.Bootstrapper, "load_state", return_value={}))

    def run_cleanup(
        self,
        *,
        is_template: str = "false",
        dry_run: bool = False,
        state: dict | None = None,
    ) -> tuple[object, mock.MagicMock]:
        if is_template == "error":
            completed = subprocess.CompletedProcess(["gh"], 1, "", "gh: unavailable")
        else:
            completed = subprocess.CompletedProcess(["gh"], 0, f"{is_template}\n", "")
        with mock.patch.object(bootstrap_repo.Bootstrapper, "gh", return_value=completed) as gh:
            bootstrapper = bootstrap_repo.Bootstrapper(auto=True, dry_run=dry_run)
            if state is not None:
                bootstrapper.done.update(state)
            bootstrapper.step_template_cleanup()
        return bootstrapper, gh

    def assert_kept_files(self) -> None:
        for name in KEPT_FILES:
            self.assertTrue((self.environment.root / name).is_file(), name)

    def test_template_repository_keeps_template_only_files(self) -> None:
        bootstrapper, gh = self.run_cleanup(is_template="true")
        self.assertEqual(list(TEMPLATE_ONLY), self.environment.remaining())
        self.assert_kept_files()
        self.assertEqual([], bootstrapper.actions)
        self.assertEqual([], bootstrapper.warnings)
        self.assertTrue(bootstrapper.done.get("template"))
        self.assertEqual(1, gh.call_count)

    def test_template_repository_skips_gh_once_confirmed(self) -> None:
        bootstrapper, gh = self.run_cleanup(is_template="true")
        with mock.patch.object(bootstrap_repo.Bootstrapper, "gh") as next_gh:
            next_bootstrapper = bootstrap_repo.Bootstrapper(auto=True)
            next_bootstrapper.done.update(bootstrapper.done)
            next_bootstrapper.step_template_cleanup()
        self.assertEqual(0, next_gh.call_count)
        self.assertEqual([], next_bootstrapper.actions)
        self.assertEqual(list(TEMPLATE_ONLY), self.environment.remaining())
        self.assertEqual(1, gh.call_count)

    def test_derived_repository_removes_template_only_files(self) -> None:
        bootstrapper, _ = self.run_cleanup(is_template="false")
        self.assertEqual([], self.environment.remaining())
        self.assert_kept_files()
        self.assertEqual(
            ["removed template-only files: tests/, .env.example"],
            bootstrapper.actions,
        )
        self.assertEqual([], bootstrapper.warnings)
        self.assertTrue(bootstrapper.done.get("template_cleanup"))

    def test_derived_repository_second_run_is_idempotent(self) -> None:
        first, _ = self.run_cleanup(is_template="false")
        with mock.patch.object(bootstrap_repo.Bootstrapper, "gh") as persisted_gh:
            persisted = bootstrap_repo.Bootstrapper(auto=True)
            persisted.done.update(first.done)
            persisted.step_template_cleanup()
        self.assertEqual(0, persisted_gh.call_count)
        self.assertEqual([], persisted.actions)
        second, _ = self.run_cleanup(is_template="false")
        self.assertEqual([], second.actions)
        self.assertEqual([], second.warnings)
        self.assertTrue(second.done.get("template_cleanup"))

    def test_dry_run_reports_without_deleting(self) -> None:
        bootstrapper, _ = self.run_cleanup(is_template="false", dry_run=True)
        self.assertEqual(list(TEMPLATE_ONLY), self.environment.remaining())
        self.assertEqual(
            ["would remove template-only files: tests/, .env.example"],
            bootstrapper.actions,
        )
        self.assertNotIn("template_cleanup", bootstrapper.done)

    def test_unknown_template_status_warns_and_keeps_files(self) -> None:
        bootstrapper, _ = self.run_cleanup(is_template="error")
        self.assertEqual(list(TEMPLATE_ONLY), self.environment.remaining())
        self.assertEqual([], bootstrapper.actions)
        self.assertTrue(
            any("could not determine whether this is a template repository" in w for w in bootstrapper.warnings)
        )
        self.assertNotIn("template_cleanup", bootstrapper.done)
        self.assertNotIn("template", bootstrapper.done)

    def test_garbage_template_status_warns_and_keeps_files(self) -> None:
        bootstrapper, _ = self.run_cleanup(is_template="maybe")
        self.assertEqual(list(TEMPLATE_ONLY), self.environment.remaining())
        self.assertTrue(bootstrapper.warnings)

    def test_missing_template_only_paths_are_skipped(self) -> None:
        (self.environment.root / "tests" / "test_sample.py").unlink()
        (self.environment.root / "tests").rmdir()
        bootstrapper, _ = self.run_cleanup(is_template="false")
        self.assertEqual([], self.environment.remaining())
        self.assertEqual(
            ["removed template-only files: .env.example"], bootstrapper.actions
        )
        self.assertTrue(bootstrapper.done.get("template_cleanup"))

    def test_nothing_to_remove_finishes_without_action(self) -> None:
        (self.environment.root / "tests" / "test_sample.py").unlink()
        (self.environment.root / "tests").rmdir()
        (self.environment.root / ".env.example").unlink()
        bootstrapper, _ = self.run_cleanup(is_template="false")
        self.assertEqual([], bootstrapper.actions)
        self.assertTrue(bootstrapper.done.get("template_cleanup"))

    def test_untracked_user_file_in_tests_keeps_tests_with_warning(self) -> None:
        (self.environment.root / "tests" / "test_user.py").write_text("", encoding="utf-8")
        bootstrapper, _ = self.run_cleanup(is_template="false")
        self.assertEqual(["tests"], self.environment.remaining())
        self.assertTrue((self.environment.root / "tests" / "test_sample.py").is_file())
        self.assertTrue((self.environment.root / "tests" / "test_user.py").is_file())
        self.assertTrue(any("kept tests" in warning for warning in bootstrapper.warnings))
        self.assertEqual(
            ["removed template-only files: .env.example"], bootstrapper.actions
        )
        self.assertTrue(bootstrapper.done.get("template_cleanup"))

    def test_tracked_user_file_in_tests_keeps_tests_with_warning(self) -> None:
        (self.environment.root / "tests" / "test_user.py").write_text("", encoding="utf-8")
        self.environment.git("add", "--all")
        self.environment.git("commit", "--quiet", "-m", "add user test")
        bootstrapper, _ = self.run_cleanup(is_template="false")
        self.assertEqual(["tests"], self.environment.remaining())
        self.assertTrue((self.environment.root / "tests" / "test_user.py").is_file())
        self.assertTrue(any("kept tests" in warning for warning in bootstrapper.warnings))

    def test_ignored_user_file_in_tests_keeps_tests_with_warning(self) -> None:
        exclude = self.environment.root / ".git" / "info" / "exclude"
        exclude.write_text("*.local\n", encoding="utf-8")
        (self.environment.root / "tests" / "keep.local").write_text("data\n", encoding="utf-8")
        bootstrapper, _ = self.run_cleanup(is_template="false")
        self.assertEqual(["tests"], self.environment.remaining())
        self.assertTrue((self.environment.root / "tests" / "keep.local").is_file())
        self.assertTrue(any("kept tests" in warning for warning in bootstrapper.warnings))
        self.assertEqual(["removed template-only files: .env.example"], bootstrapper.actions)

    def test_python_bytecode_cache_does_not_block_removal(self) -> None:
        cache = self.environment.root / "tests" / "__pycache__"
        cache.mkdir()
        (cache / "test_sample.cpython-312.pyc").write_bytes(b"")
        bootstrapper, _ = self.run_cleanup(is_template="false")
        self.assertEqual([], self.environment.remaining())
        self.assertEqual(
            ["removed template-only files: tests/, .env.example"], bootstrapper.actions
        )
        self.assertEqual([], bootstrapper.warnings)

    def test_modified_env_example_is_kept_with_warning(self) -> None:
        env_example = self.environment.root / ".env.example"
        env_example.write_text("CUSTOM=\n", encoding="utf-8")
        bootstrapper, _ = self.run_cleanup(is_template="false")
        self.assertEqual([".env.example"], self.environment.remaining())
        self.assertEqual("CUSTOM=\n", env_example.read_text(encoding="utf-8"))
        self.assertTrue(any("kept .env.example" in warning for warning in bootstrapper.warnings))
        self.assertEqual(["removed template-only files: tests/"], bootstrapper.actions)

    def test_committed_change_to_env_example_is_kept_with_warning(self) -> None:
        env_example = self.environment.root / ".env.example"
        env_example.write_text("CUSTOM=\n", encoding="utf-8")
        self.environment.git("add", "--all")
        self.environment.git("commit", "--quiet", "-m", "customize env example")
        bootstrapper, _ = self.run_cleanup(is_template="false")
        self.assertEqual([".env.example"], self.environment.remaining())
        self.assertTrue(any("kept .env.example" in warning for warning in bootstrapper.warnings))

    def test_non_git_checkout_warns_and_keeps_files(self) -> None:
        shutil.rmtree(self.environment.root / ".git")
        bootstrapper, _ = self.run_cleanup(is_template="false")
        self.assertEqual(list(TEMPLATE_ONLY), self.environment.remaining())
        self.assertTrue(
            any("could not verify template-only files" in warning for warning in bootstrapper.warnings)
        )
        self.assertEqual([], bootstrapper.actions)
        self.assertNotIn("template_cleanup", bootstrapper.done)

    def test_deletion_failure_warns_and_does_not_mark_done(self) -> None:
        with mock.patch.object(
            bootstrap_repo.shutil, "rmtree", side_effect=OSError("permission denied")
        ):
            bootstrapper, _ = self.run_cleanup(is_template="false")
        self.assertEqual(["tests"], self.environment.remaining())
        self.assertTrue(
            any("could not remove template-only path tests" in w for w in bootstrapper.warnings)
        )
        self.assertEqual(
            ["removed template-only files: .env.example"], bootstrapper.actions
        )
        self.assertNotIn("template_cleanup", bootstrapper.done)


class TemplateCleanupWiringTest(unittest.TestCase):
    def test_full_bootstrap_runs_template_cleanup(self) -> None:
        steps = (
            "step_hooks",
            "step_auto_mode",
            "step_develop",
            "step_repo_settings",
            "step_labels",
            "step_rulesets",
            "step_secrets",
            "step_plugins",
            "save_state",
        )
        with ExitStack() as stack:
            stack.enter_context(mock.patch.object(bootstrap_repo.Bootstrapper, "load_state", return_value={}))
            mocks = {
                name: stack.enter_context(mock.patch.object(bootstrap_repo.Bootstrapper, name))
                for name in steps
            }
            cleanup = stack.enter_context(
                mock.patch.object(bootstrap_repo.Bootstrapper, "step_template_cleanup")
            )
            stack.enter_context(redirect_stdout(io.StringIO()))
            exit_code = bootstrap_repo.Bootstrapper(auto=True).execute()
        self.assertEqual(0, exit_code)
        self.assertEqual(1, cleanup.call_count)
        self.assertTrue(all(mock_.called for mock_ in mocks.values()))

    def test_partial_modes_do_not_run_template_cleanup(self) -> None:
        cases = ((["--hooks-only"], "step_hooks"), (["--auto-mode-only"], "step_auto_mode"))
        for argv, enabled_step in cases:
            with (
                self.subTest(argv=argv),
                mock.patch.object(bootstrap_repo.Bootstrapper, "load_state", return_value={}),
                mock.patch.object(bootstrap_repo.Bootstrapper, enabled_step),
                mock.patch.object(bootstrap_repo.Bootstrapper, "step_template_cleanup") as cleanup,
                redirect_stdout(io.StringIO()),
            ):
                exit_code = bootstrap_repo.main(argv)
            self.assertEqual(0, exit_code)
            cleanup.assert_not_called()


class DerivedRepositoryTestRunnerTest(unittest.TestCase):
    def test_make_test_skips_without_tests_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            result = run(
                ["make", "-s", "-f", str(MAKEFILE_PATH), "test"],
                cwd=tmp,
                text=True,
                capture_output=True,
            )
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("no tests/ directory; skipping", result.stdout)

    def test_make_test_still_runs_with_tests_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tests = Path(tmp) / "tests"
            tests.mkdir()
            (tests / "test_sample.py").write_text(
                "import unittest\n\nclass SampleTest(unittest.TestCase):\n"
                "    def test_passes(self) -> None:\n        self.assertTrue(True)\n",
                encoding="utf-8",
            )
            result = run(
                ["make", "-s", "-f", str(MAKEFILE_PATH), "test"],
                cwd=tmp,
                text=True,
                capture_output=True,
                env={**os.environ, "PYTHON": sys.executable},
            )
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertNotIn("no tests/ directory; skipping", result.stdout)
        self.assertIn("Ran 1 test", result.stderr)


if __name__ == "__main__":
    unittest.main()
