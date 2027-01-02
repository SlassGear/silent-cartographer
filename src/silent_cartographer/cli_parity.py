"""GUI <-> CLI <-> Agent Skill mechanical parity table for The Silent Cartographer.

Every RPC method handled by `dispatch()` in `src/silent_cartographer/worker.py` (the sole bridge
from Electron `desktop/main.cjs` into Python) maps to either the `silent-cartographer` CLI command
path covering it (`{"cli": ...}`) or a concise justification for why it is GUI-only
(`{"gui_only": ...}`). `tests/test_cli_parity.py` enforces mechanical equality across
`worker.py`, `desktop/main.cjs` (`ALLOWED_OPS` / `KIT_OPS`), `cli.py`, and
`skills/silent-cartographer/SKILL.md` + `references/cli-schema.md`.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]

WORKER_METHOD_PARITY: dict[str, dict[str, str]] = {
    # Studio state, doctor & projects
    "state": {
        "gui_only": "Hydrates the desktop window's active project and artifact strip; CLI commands emit structured JSON directly.",
    },
    "doctor": {"cli": "doctor"},
    "project.new": {
        "gui_only": "Creates an interactive desktop project tab; CLI commands auto-create or select a project via --project.",
    },
    "project.sample": {
        "gui_only": "Seeds desktop onboarding sample projects for first-run walkthroughs.",
    },
    "project.open": {
        "gui_only": "Switches the open project in the desktop window; CLI passes --project per invocation.",
    },
    "project.setMode": {
        "gui_only": "Switches the desktop studio mode tab; CLI selects mode via dedicated subcommands (gen, pixel, ui, etc.).",
    },
    "project.importImage": {
        "gui_only": "Imports a local file into the desktop project strip; CLI accepts image paths directly via --source.",
    },
    "project.rename": {
        "gui_only": "Renames a project in the desktop topbar; CLI selects projects by ID via --project.",
    },
    "project.delete": {
        "gui_only": "Deletes a project from the desktop project switcher.",
    },
    "project.setStyleLock": {
        "gui_only": "Pins a reference style/preset lock on the active desktop project; CLI passes --style/--preset per run.",
    },
    # Mask canvas helpers
    "mask.load": {
        "gui_only": "Loads a painted mask as a data URL for the Electron canvas overlay; CLI takes --mask <path>.",
    },
    "mask.save": {
        "gui_only": "Persists canvas mask strokes from the desktop editor; CLI takes --mask <path>.",
    },
    # Styles, presets, visual blocks & reverse
    "styles.search": {"cli": "styles search"},
    "presets.list": {"cli": "presets list"},
    "presets.resolve": {"cli": "presets resolve"},
    "presets.saveCustom": {
        "gui_only": "Saves a user custom preset card into the desktop My Presets library.",
    },
    "presets.deleteCustom": {
        "gui_only": "Deletes a user custom preset card from the desktop My Presets library.",
    },
    "blocks.list": {"cli": "blocks list"},
    "reverse.analyze": {"cli": "reverse analyze"},
    "reverse.compile": {"cli": "reverse compile"},
    "recipe.compile": {"cli": "compile"},
    # Generation, vary, cancel, QA & chaining
    "job.run": {"cli": "gen"},
    "job.runBatch": {"cli": "batch"},
    "job.vary": {"cli": "gen"},
    "job.cancel": {
        "gui_only": "Cancels an in-flight desktop generation via ComfyUI /interrupt; CLI uses Ctrl+C.",
    },
    "runtime.verifyNodes": {"cli": "runtime verify-nodes"},
    "runtime.setEndpoint": {"cli": "runtime set-remote"},
    "qa.evaluate": {"cli": "qa"},
    "qa.lint": {"cli": "qa-gate lint"},
    "qa.applyFix": {"cli": "qa-gate apply-fix"},
    "qa.checkStatic": {"cli": "qa-gate check-static"},
    "qa.checkReverse": {"cli": "qa-gate check-reverse"},
    "qa.checkPresets": {"cli": "qa-gate check-presets"},
    "pipeline.chain": {
        "gui_only": "Chains an artifact into another desktop mode tab; CLI chains via --source <artifact_path>.",
    },
    "pipeline.clearSource": {
        "gui_only": "Clears the active desktop source slot; CLI omits --source.",
    },
    # Export & artifact management
    "artifact.export": {
        "gui_only": "Saves a single artifact via desktop Save As flow; CLI exports directly via -o / --output.",
    },
    "artifact.exportFolder": {
        "gui_only": "Exports a UI kit/icon folder from the desktop inspector; CLI exports via `ui --export-dir`.",
    },
    "artifact.star": {
        "gui_only": "Stars or unstars a favorite artifact in the desktop Shot Rail history.",
    },
    "artifact.delete": {
        "gui_only": "Removes a discarded take from the desktop Shot Rail history.",
    },
    # Models, runtime & data folder
    "models.inspect": {"cli": "models inspect"},
    "kit.release": {
        "gui_only": "Stops the managed ComfyUI child before desktop kakunouko file operations.",
    },
    "data.get": {
        "gui_only": "Displays the active data folder path in desktop settings; CLI accepts --data-dir.",
    },
    "data.move": {
        "gui_only": "Moves the desktop studio data folder interactively from settings.",
    },
    # LoRA library & registry
    "loras.list": {"cli": "loras list"},
    "loras.registry": {"cli": "loras registry"},
    "loras.resolveUrl": {"cli": "loras resolve-url"},
    "loras.installFromRegistry": {"cli": "loras install-registry"},
    "loras.installFromUrl": {"cli": "loras install-url"},
    "loras.updateMeta": {"cli": "loras favorite"},
    "loras.uninstall": {"cli": "loras uninstall"},
    "loras.quickTest": {"cli": "loras quick-test"},
    "loras.strengthSweep": {"cli": "loras strength-sweep"},
    "loras.budget": {"cli": "loras budget"},
    "loras.setCivitaiToken": {"cli": "loras token"},
    "loras.civitaiTokenStatus": {"cli": "loras token"},
    "loras.candidates": {"cli": "loras candidates"},
    "loras.promote": {"cli": "loras promote"},
    "loras.import": {"cli": "loras import"},
    "loras.exportTrainingKit": {"cli": "loras export-trainer"},
    # ComfyUI connection preference
    "comfy.setMode": {
        "gui_only": "Toggles managed vs external ComfyUI in desktop settings; CLI uses --comfy-url / --backend.",
    },
}

# Operations permitted for the desktop environment page via `kit.call` (KIT_OPS in desktop/main.cjs).
KIT_METHOD_PARITY: dict[str, dict[str, str]] = {
    "status": {"cli": "models inspect"},
    "install": {"cli": "models download"},
    "repair": {"cli": "kakunouko"},
    "model.choose": {"cli": "kakunouko"},
    "locations.get": {"cli": "models inspect"},
    "locations.check": {
        "gui_only": "Checks free disk space before picking a folder in the desktop dialog.",
    },
    "locations.set": {"cli": "kakunouko"},
    "locations.move": {"cli": "kakunouko"},
    "mirrors.get": {"cli": "kakunouko"},
    "mirrors.set": {"cli": "kakunouko"},
    "bundle.inspect": {"cli": "bundle verify"},
    "bundle.import": {"cli": "bundle install"},
    "bundle.create": {"cli": "bundle create"},
    "usage": {"cli": "kakunouko"},
    "clean": {"cli": "kakunouko"},
    "checkup": {"cli": "kakunouko"},
    "diagnostics": {"cli": "kakunouko"},
}

# Desktop-only Electron IPC helpers outside worker dispatch.
DESKTOP_BEHAVIOUR_PARITY: dict[str, dict[str, str]] = {
    "studio:choose (file/directory pickers)": {
        "gui_only": "Native OS file/folder chooser; CLI accepts paths as command arguments.",
    },
    "studio:saveAs (export destination dialog)": {
        "gui_only": "Native Save As dialog; CLI writes directly to -o / --output.",
    },
    "studio:reveal (open OS file manager)": {
        "gui_only": "Reveals exported files in OS file manager; CLI prints output paths in JSON.",
    },
    "studio:openExternal / studio:openSlassgear": {
        "gui_only": "Opens documentation and external links in the user's browser.",
    },
    "studio-asset:// local media protocol": {
        "gui_only": "Streams local PNG/JSON artifacts into the Electron renderer.",
    },
}


def cli_command_paths() -> set[str]:
    """Return all CLI command paths referenced across WORKER_METHOD_PARITY and KIT_METHOD_PARITY."""
    return {
        entry["cli"]
        for table in (WORKER_METHOD_PARITY, KIT_METHOD_PARITY, DESKTOP_BEHAVIOUR_PARITY)
        for entry in table.values()
        if "cli" in entry
    }


def worker_dispatch_methods(worker_source: str | Path | None = None) -> set[str]:
    """Parse all RPC method names handled by `dispatch()` in worker.py."""
    path = Path(worker_source) if worker_source else Path(__file__).with_name("worker.py")
    text = path.read_text(encoding="utf-8")
    match = re.search(r"^def\s+dispatch\b.*?(?=^(?:def|class)\s|\Z)", text, re.S | re.M)
    body = match.group(0) if match else text
    return set(re.findall(r'method\s*==\s*"([^"]+)"', body))


def electron_allowed_ops(
    main_cjs_path: str | Path | None = None,
    const_name: str = "ALLOWED_OPS",
) -> set[str]:
    """Parse a JS `const <const_name> = new Set([...])` allowlist from desktop/main.cjs."""
    path = Path(main_cjs_path) if main_cjs_path else REPO_ROOT / "desktop" / "main.cjs"
    text = path.read_text(encoding="utf-8")
    match = re.search(rf"const\s+{re.escape(const_name)}\s*=\s*new\s+Set\(\[(.*?)\]\)", text, re.S)
    if not match:
        raise ValueError(f"Could not locate {const_name} in {path}")
    return set(re.findall(r"['\"]([^'\"]+)['\"]", match.group(1)))


def walk_argparse_commands(
    parser: argparse.ArgumentParser,
    prefix: tuple[str, ...] = (),
) -> dict[str, argparse.ArgumentParser]:
    """Return mapping of 'cmd subcmd' -> ArgumentParser for every registered subcommand."""
    discovered: dict[str, argparse.ArgumentParser] = {}
    if prefix:
        discovered[" ".join(prefix)] = parser
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for name, subparser in action.choices.items():
                discovered.update(walk_argparse_commands(subparser, (*prefix, name)))
    return discovered


def parse_skill_frontmatter(skill_md: Path) -> dict[str, str]:
    """Parse simple YAML frontmatter key: value pairs from SKILL.md."""
    lines = skill_md.read_text(encoding="utf-8").splitlines()
    if len(lines) < 3 or lines[0].strip() != "---":
        raise ValueError(f"Missing YAML frontmatter in {skill_md}")
    end = lines.index("---", 1)
    result: dict[str, str] = {}
    for line in lines[1:end]:
        if ":" in line:
            key, val = line.split(":", 1)
            result[key.strip()] = val.strip()
    return result


def inspect_skill_docs(repo_root: Path | None = None) -> dict[str, Any]:
    """Inspect SKILL.md line-count budget (<= 120 lines) and references/cli-schema.md coverage."""
    root = Path(repo_root) if repo_root else REPO_ROOT
    skill_md = root / "skills" / "silent-cartographer" / "SKILL.md"
    schema_md = root / "skills" / "silent-cartographer" / "references" / "cli-schema.md"

    skill_text = skill_md.read_text(encoding="utf-8") if skill_md.is_file() else ""
    schema_text = schema_md.read_text(encoding="utf-8") if schema_md.is_file() else ""
    skill_lines = skill_text.splitlines()
    frontmatter = parse_skill_frontmatter(skill_md) if skill_md.is_file() else {}

    # Extract backticked command entries from the cli-schema.md table (`| \`cmd\` | ...`)
    documented_table_cmds: set[str] = set()
    for m in re.finditer(r"^\|\s*`([^`]+)`\s*\|", schema_text, re.M):
        raw = m.group(1).strip().replace(r"\|", "|").replace("…", "").strip()
        if "|" in raw:
            # e.g. "bundle create|verify|install"
            parts = raw.split()
            if len(parts) == 2 and "|" in parts[1]:
                for sub in parts[1].split("|"):
                    documented_table_cmds.add(f"{parts[0]} {sub.strip()}")
            else:
                documented_table_cmds.add(raw)
        elif raw:
            documented_table_cmds.add(raw)

    return {
        "skill_md_exists": skill_md.is_file(),
        "cli_schema_md_exists": schema_md.is_file(),
        "skill_line_count": len(skill_lines),
        "skill_within_120_lines": len(skill_lines) <= 120,
        "frontmatter": frontmatter,
        "documented_commands": sorted(documented_table_cmds),
    }


def check_cli_parity(repo_root: Path | None = None) -> dict[str, Any]:
    """Run full mechanical parity audit across worker.py, desktop/main.cjs, cli.py, and SKILL docs."""
    from . import cli

    root = Path(repo_root) if repo_root else REPO_ROOT
    worker_ops = worker_dispatch_methods(root / "src" / "silent_cartographer" / "worker.py")
    parity_ops = set(WORKER_METHOD_PARITY)
    allowed_ops = electron_allowed_ops(root / "desktop" / "main.cjs", "ALLOWED_OPS")
    kit_ops = electron_allowed_ops(root / "desktop" / "main.cjs", "KIT_OPS")
    parity_kit_ops = set(KIT_METHOD_PARITY)
    argparse_cmds = set(walk_argparse_commands(cli.build_parser()))
    skill_info = inspect_skill_docs(root)

    missing_in_parity = sorted(worker_ops - parity_ops)
    extra_in_parity = sorted(parity_ops - worker_ops)
    allowed_missing_in_worker = sorted(allowed_ops - worker_ops)
    worker_missing_in_allowed = sorted(worker_ops - allowed_ops)
    kit_diff = sorted(kit_ops ^ parity_kit_ops)
    missing_cli_paths = sorted(cli_command_paths() - argparse_cmds)

    passed = (
        not missing_in_parity
        and not extra_in_parity
        and not allowed_missing_in_worker
        and not worker_missing_in_allowed
        and not kit_diff
        and not missing_cli_paths
        and skill_info["skill_md_exists"]
        and skill_info["cli_schema_md_exists"]
        and skill_info["skill_within_120_lines"]
    )
    return {
        "passed": passed,
        "worker_method_count": len(worker_ops),
        "allowed_ops_count": len(allowed_ops),
        "kit_ops_count": len(kit_ops),
        "argparse_command_count": len(argparse_cmds),
        "missing_in_parity": missing_in_parity,
        "extra_in_parity": extra_in_parity,
        "allowed_missing_in_worker": allowed_missing_in_worker,
        "worker_missing_in_allowed": worker_missing_in_allowed,
        "kit_diff": kit_diff,
        "missing_cli_paths": missing_cli_paths,
        "skill": skill_info,
    }
