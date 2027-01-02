"""Mechanical parity tests across worker.py, desktop/main.cjs, cli.py, and Agent Skill docs."""

from __future__ import annotations

from pathlib import Path
import unittest

from silent_cartographer import cli, cli_parity

REPO_ROOT = Path(__file__).resolve().parents[1]
MAIN_CJS = REPO_ROOT / "desktop" / "main.cjs"
SKILL_MD = REPO_ROOT / "skills" / "silent-cartographer" / "SKILL.md"
SKILL_CLI_MD = REPO_ROOT / "skills" / "silent-cartographer" / "references" / "cli-schema.md"


class TestCliParity(unittest.TestCase):
    def test_worker_dispatch_matches_parity_and_electron_allowed_ops(self) -> None:
        dispatch_methods = cli_parity.worker_dispatch_methods()
        parity_keys = set(cli_parity.WORKER_METHOD_PARITY)
        self.assertEqual(
            dispatch_methods,
            parity_keys,
            f"Mismatch between worker.py dispatch() and WORKER_METHOD_PARITY: "
            f"missing={dispatch_methods - parity_keys}, extra={parity_keys - dispatch_methods}",
        )

        allowed_ops = cli_parity.electron_allowed_ops(MAIN_CJS, "ALLOWED_OPS")
        self.assertEqual(
            allowed_ops,
            parity_keys,
            f"Mismatch between desktop/main.cjs ALLOWED_OPS and WORKER_METHOD_PARITY: "
            f"only_in_electron={allowed_ops - parity_keys}, only_in_worker={parity_keys - allowed_ops}",
        )

        kit_ops = cli_parity.electron_allowed_ops(MAIN_CJS, "KIT_OPS")
        self.assertEqual(
            kit_ops,
            set(cli_parity.KIT_METHOD_PARITY),
            f"Mismatch between desktop/main.cjs KIT_OPS and KIT_METHOD_PARITY: "
            f"diff={kit_ops ^ set(cli_parity.KIT_METHOD_PARITY)}",
        )

        for method, entry in {**cli_parity.WORKER_METHOD_PARITY, **cli_parity.KIT_METHOD_PARITY}.items():
            has_cli = bool(entry.get("cli", "").strip())
            has_gui_only = bool(entry.get("gui_only", "").strip())
            self.assertNotEqual(
                has_cli,
                has_gui_only,
                f"Parity entry for {method!r} must specify exactly one of 'cli' or 'gui_only'",
            )

    def test_all_parity_cli_paths_exist_in_argparse(self) -> None:
        discovered = cli_parity.walk_argparse_commands(cli.build_parser())
        for path in sorted(cli_parity.cli_command_paths()):
            self.assertIn(
                path,
                discovered,
                f"CLI command path {path!r} from cli_parity.py not found in cli.build_parser()",
            )

    def test_skill_docs_compact_and_valid(self) -> None:
        info = cli_parity.inspect_skill_docs(REPO_ROOT)
        self.assertTrue(info["skill_md_exists"], f"Missing {SKILL_MD}")
        self.assertTrue(info["cli_schema_md_exists"], f"Missing {SKILL_CLI_MD}")
        self.assertTrue(
            info["skill_within_120_lines"],
            f"skills/silent-cartographer/SKILL.md must stay <= 120 lines (found {info['skill_line_count']})",
        )
        self.assertEqual(info["frontmatter"].get("name"), "silent-cartographer")
        self.assertTrue(bool(info["frontmatter"].get("description")))

        # Every command documented in references/cli-schema.md must exist in cli.py (no stale commands)
        discovered = set(cli_parity.walk_argparse_commands(cli.build_parser()))
        stale = [cmd for cmd in info["documented_commands"] if cmd not in discovered]
        self.assertEqual(stale, [], f"Stale commands in references/cli-schema.md not found in cli.py: {stale}")

    def test_full_check_cli_parity_passes(self) -> None:
        report = cli_parity.check_cli_parity(REPO_ROOT)
        self.assertTrue(report["passed"], report)


if __name__ == "__main__":
    unittest.main()
