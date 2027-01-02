"""SQLite WAL project, artifact lineage, and LoRA library store."""

from __future__ import annotations

import json
import sqlite3
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any


SCHEMA_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    active_mode TEXT NOT NULL DEFAULT 'concept',
    workspace_dir TEXT NOT NULL,
    config_json TEXT NOT NULL DEFAULT '{}',
    active_source_artifact_id TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS artifacts (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    parent_artifact_id TEXT,
    mode TEXT NOT NULL,
    pipeline TEXT NOT NULL,
    image_path TEXT NOT NULL,
    width INTEGER NOT NULL,
    height INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    recipe_json TEXT NOT NULL,
    compiled_json TEXT NOT NULL,
    qa_json TEXT NOT NULL DEFAULT '{}',
    extras_json TEXT NOT NULL DEFAULT '{}',
    starred INTEGER NOT NULL DEFAULT 0,
    preset_id TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS my_presets (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'custom',
    recipe_json TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS loras (
    id TEXT PRIMARY KEY,
    filename TEXT NOT NULL UNIQUE,
    path TEXT NOT NULL,
    display_name TEXT NOT NULL DEFAULT '',
    family TEXT NOT NULL DEFAULT 'krea2',
    base_variant TEXT NOT NULL DEFAULT 'default',
    category TEXT NOT NULL DEFAULT 'style',
    trigger_word TEXT NOT NULL DEFAULT '',
    recommended_strength REAL NOT NULL DEFAULT 0.85,
    tags_json TEXT NOT NULL DEFAULT '[]',
    sha256 TEXT NOT NULL DEFAULT '',
    license TEXT NOT NULL DEFAULT 'custom',
    nsfw INTEGER NOT NULL DEFAULT 0,
    favorite INTEGER NOT NULL DEFAULT 0,
    source_url TEXT NOT NULL DEFAULT '',
    repo TEXT NOT NULL DEFAULT '',
    compat_status TEXT NOT NULL DEFAULT 'ok',
    compat_note TEXT NOT NULL DEFAULT '',
    size_mb REAL NOT NULL DEFAULT 0.0,
    rank_hint TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL
);
"""

LORA_MIGRATIONS: list[tuple[str, str]] = [
    ("display_name", "TEXT NOT NULL DEFAULT ''"),
    ("base_variant", "TEXT NOT NULL DEFAULT 'default'"),
    ("favorite", "INTEGER NOT NULL DEFAULT 0"),
    ("source_url", "TEXT NOT NULL DEFAULT ''"),
    ("repo", "TEXT NOT NULL DEFAULT ''"),
    ("compat_status", "TEXT NOT NULL DEFAULT 'ok'"),
    ("compat_note", "TEXT NOT NULL DEFAULT ''"),
    ("size_mb", "REAL NOT NULL DEFAULT 0.0"),
    ("rank_hint", "TEXT NOT NULL DEFAULT ''"),
]

ARTIFACT_MIGRATIONS: list[tuple[str, str]] = [
    ("starred", "INTEGER NOT NULL DEFAULT 0"),
    ("preset_id", "TEXT NOT NULL DEFAULT ''"),
]

INTERNAL_PROJECT_IDS = {"lora-quick-test"}


class StudioStore:
    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path).expanduser().resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        # `with sqlite3.connect()` only commits; close too, or the handle stays open until garbage
        # collection and Windows keeps the database locked (no rename or delete of the data folder).
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys=ON;")
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA_SQL)
            existing_cols = {r["name"] for r in conn.execute("PRAGMA table_info(loras)").fetchall()}
            for col, col_def in LORA_MIGRATIONS:
                if col not in existing_cols:
                    conn.execute(f"ALTER TABLE loras ADD COLUMN {col} {col_def}")
            art_cols = {r["name"] for r in conn.execute("PRAGMA table_info(artifacts)").fetchall()}
            for col, col_def in ARTIFACT_MIGRATIONS:
                if col not in art_cols:
                    conn.execute(f"ALTER TABLE artifacts ADD COLUMN {col} {col_def}")

    def list_projects(self, *, include_hidden: bool = False) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM projects ORDER BY updated_at DESC").fetchall()
        out = [self._row_to_project(r) for r in rows]
        if not include_hidden:
            out = [p for p in out if p["id"] not in INTERNAL_PROJECT_IDS]
        return out

    def rename_project(self, project_id: str, name: str) -> dict[str, Any]:
        cur = self.get_project(project_id)
        if not cur:
            raise KeyError(f"Project not found: {project_id}")
        clean = name.strip() or cur["name"]
        with self._connect() as conn:
            conn.execute("UPDATE projects SET name=?, updated_at=? WHERE id=?", (clean, time.time(), project_id))
        return self.get_project(project_id)  # type: ignore[return-value]

    def delete_project(self, project_id: str) -> dict[str, Any]:
        cur = self.get_project(project_id)
        if not cur:
            raise KeyError(f"Project not found: {project_id}")
        with self._connect() as conn:
            conn.execute("DELETE FROM projects WHERE id=?", (project_id,))
        return cur

    def get_project(self, project_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        return self._row_to_project(row) if row else None

    def create_project(
        self,
        name: str,
        workspace_dir: Path | str,
        *,
        active_mode: str = "concept",
        config: dict[str, Any] | None = None,
        project_id: str | None = None,
    ) -> dict[str, Any]:
        pid = project_id or f"proj-{uuid.uuid4().hex[:8]}"
        now = time.time()
        wdir = Path(workspace_dir).expanduser().resolve()
        wdir.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO projects (id, name, active_mode, workspace_dir, config_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (pid, name, active_mode, str(wdir), json.dumps(config or {}, ensure_ascii=False), now, now),
            )
        return self.get_project(pid)  # type: ignore[return-value]

    def update_project(
        self,
        project_id: str,
        *,
        active_mode: str | None = None,
        config: dict[str, Any] | None = None,
        active_source_artifact_id: str | None = ...,  # type: ignore[assignment]
    ) -> dict[str, Any]:
        cur = self.get_project(project_id)
        if not cur:
            raise KeyError(f"Project not found: {project_id}")
        new_mode = active_mode if active_mode is not None else cur["active_mode"]
        new_cfg = {**cur["config"], **(config or {})} if config is not None else cur["config"]
        new_src = cur["active_source_artifact_id"] if active_source_artifact_id is ... else active_source_artifact_id
        with self._connect() as conn:
            conn.execute(
                "UPDATE projects SET active_mode=?, config_json=?, active_source_artifact_id=?, updated_at=? WHERE id=?",
                (new_mode, json.dumps(new_cfg, ensure_ascii=False), new_src, time.time(), project_id),
            )
        return self.get_project(project_id)  # type: ignore[return-value]

    def record_artifact(
        self,
        *,
        project_id: str,
        mode: str,
        pipeline: str,
        image_path: Path | str,
        width: int,
        height: int,
        sha256: str,
        recipe: dict[str, Any],
        compiled: dict[str, Any],
        qa: dict[str, Any] | None = None,
        extras: dict[str, Any] | None = None,
        parent_artifact_id: str | None = None,
        starred: bool = False,
        preset_id: str = "",
    ) -> dict[str, Any]:
        aid = f"art-{uuid.uuid4().hex[:10]}"
        now = time.time()
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO artifacts
                (id, project_id, parent_artifact_id, mode, pipeline, image_path, width, height, sha256, recipe_json, compiled_json, qa_json, extras_json, starred, preset_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    aid,
                    project_id,
                    parent_artifact_id,
                    mode,
                    pipeline,
                    str(Path(image_path).resolve()),
                    int(width),
                    int(height),
                    sha256,
                    json.dumps(recipe, ensure_ascii=False),
                    json.dumps(compiled, ensure_ascii=False),
                    json.dumps(qa or {}, ensure_ascii=False),
                    json.dumps(extras or {}, ensure_ascii=False),
                    1 if starred else 0,
                    str(preset_id or recipe.get("preset_id") or ""),
                    now,
                ),
            )
            conn.execute("UPDATE projects SET updated_at=? WHERE id=?", (now, project_id))
        return self.get_artifact(aid)  # type: ignore[return-value]

    def set_artifact_starred(self, artifact_id: str, starred: bool) -> dict[str, Any]:
        cur = self.get_artifact(artifact_id)
        if not cur:
            raise KeyError(f"Artifact not found: {artifact_id}")
        with self._connect() as conn:
            conn.execute("UPDATE artifacts SET starred=? WHERE id=?", (1 if starred else 0, artifact_id))
        return self.get_artifact(artifact_id)  # type: ignore[return-value]

    def delete_artifact(self, artifact_id: str) -> dict[str, Any]:
        cur = self.get_artifact(artifact_id)
        if not cur:
            raise KeyError(f"Artifact not found: {artifact_id}")
        with self._connect() as conn:
            conn.execute(
                "UPDATE projects SET active_source_artifact_id=NULL WHERE active_source_artifact_id=?",
                (artifact_id,),
            )
            conn.execute("DELETE FROM artifacts WHERE id=?", (artifact_id,))
        return cur

    def list_my_presets(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM my_presets ORDER BY updated_at DESC").fetchall()
        return [
            {
                "id": r["id"],
                "name": r["name"],
                "category": r["category"],
                "recipe": json.loads(r["recipe_json"]),
                "created_at": r["created_at"],
                "updated_at": r["updated_at"],
            }
            for r in rows
        ]

    def save_my_preset(
        self,
        name: str,
        recipe: dict[str, Any],
        *,
        category: str = "custom",
        preset_id: str | None = None,
    ) -> dict[str, Any]:
        pid = preset_id or f"my-{uuid.uuid4().hex[:8]}"
        now = time.time()
        clean = name.strip() or "Untitled Preset"
        with self._connect() as conn:
            existing = conn.execute("SELECT id FROM my_presets WHERE id=?", (pid,)).fetchone()
            if existing:
                conn.execute(
                    "UPDATE my_presets SET name=?, category=?, recipe_json=?, updated_at=? WHERE id=?",
                    (clean, category, json.dumps(recipe, ensure_ascii=False), now, pid),
                )
            else:
                conn.execute(
                    "INSERT INTO my_presets (id, name, category, recipe_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (pid, clean, category, json.dumps(recipe, ensure_ascii=False), now, now),
                )
        return next(p for p in self.list_my_presets() if p["id"] == pid)

    def delete_my_preset(self, preset_id: str) -> dict[str, Any]:
        existing = [p for p in self.list_my_presets() if p["id"] == preset_id]
        if not existing:
            raise KeyError(f"Custom preset not found: {preset_id}")
        with self._connect() as conn:
            conn.execute("DELETE FROM my_presets WHERE id=?", (preset_id,))
        return existing[0]

    def get_artifact(self, artifact_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM artifacts WHERE id = ?", (artifact_id,)).fetchone()
        return self._row_to_artifact(row) if row else None

    def list_artifacts(self, project_id: str, mode: str | None = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if mode:
                rows = conn.execute(
                    "SELECT * FROM artifacts WHERE project_id=? AND mode=? ORDER BY created_at DESC",
                    (project_id, mode),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM artifacts WHERE project_id=? ORDER BY created_at DESC",
                    (project_id,),
                ).fetchall()
        return [self._row_to_artifact(r) for r in rows]

    def upsert_lora(
        self,
        *,
        filename: str,
        path: str,
        display_name: str = "",
        family: str = "krea2",
        base_variant: str = "default",
        category: str = "style",
        trigger_word: str = "",
        recommended_strength: float = 0.85,
        tags: list[str] | None = None,
        sha256: str = "",
        license_name: str = "custom",
        nsfw: bool = False,
        favorite: bool | None = None,
        source_url: str = "",
        repo: str = "",
        compat_status: str = "ok",
        compat_note: str = "",
        size_mb: float = 0.0,
        rank_hint: str = "",
    ) -> dict[str, Any]:
        lid = f"lora-{uuid.uuid4().hex[:8]}"
        now = time.time()
        with self._connect() as conn:
            existing = conn.execute("SELECT * FROM loras WHERE filename = ?", (filename,)).fetchone()
            if existing:
                lid = existing["id"]
                fav_val = existing["favorite"] if favorite is None else (1 if favorite else 0)
                disp = display_name or existing["display_name"] or Path(filename).stem
                src_u = source_url or existing["source_url"]
                repo_v = repo or existing["repo"]
                conn.execute(
                    """UPDATE loras SET path=?, display_name=?, family=?, base_variant=?, category=?, trigger_word=?,
                    recommended_strength=?, tags_json=?, sha256=?, license=?, nsfw=?, favorite=?, source_url=?, repo=?,
                    compat_status=?, compat_note=?, size_mb=?, rank_hint=? WHERE id=?""",
                    (
                        path,
                        disp,
                        family,
                        base_variant or existing["base_variant"] or "default",
                        category,
                        trigger_word,
                        float(recommended_strength),
                        json.dumps(tags or [], ensure_ascii=False),
                        sha256 or existing["sha256"],
                        license_name,
                        1 if nsfw else 0,
                        fav_val,
                        src_u,
                        repo_v,
                        compat_status,
                        compat_note,
                        float(size_mb or existing["size_mb"] or 0.0),
                        rank_hint or existing["rank_hint"] or "",
                        lid,
                    ),
                )
            else:
                conn.execute(
                    """INSERT INTO loras
                    (id, filename, path, display_name, family, base_variant, category, trigger_word, recommended_strength,
                    tags_json, sha256, license, nsfw, favorite, source_url, repo, compat_status, compat_note, size_mb, rank_hint, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        lid,
                        filename,
                        path,
                        display_name or Path(filename).stem,
                        family,
                        base_variant or "default",
                        category,
                        trigger_word,
                        float(recommended_strength),
                        json.dumps(tags or [], ensure_ascii=False),
                        sha256,
                        license_name,
                        1 if nsfw else 0,
                        1 if favorite else 0,
                        source_url,
                        repo,
                        compat_status,
                        compat_note,
                        float(size_mb),
                        rank_hint,
                        now,
                    ),
                )
            row = conn.execute("SELECT * FROM loras WHERE id = ?", (lid,)).fetchone()
        return self._row_to_lora(row)

    def get_lora(self, id_or_filename: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM loras WHERE id = ? OR filename = ?",
                (id_or_filename, id_or_filename),
            ).fetchone()
        return self._row_to_lora(row) if row else None

    def update_lora_meta(self, lora_id: str, **fields: Any) -> dict[str, Any]:
        cur = self.get_lora(lora_id)
        if not cur:
            raise KeyError(f"LoRA not found: {lora_id}")
        allowed = {
            "display_name": str,
            "family": str,
            "base_variant": str,
            "category": str,
            "trigger_word": str,
            "recommended_strength": float,
            "nsfw": lambda v: 1 if v else 0,
            "favorite": lambda v: 1 if v else 0,
        }
        sets: list[str] = []
        vals: list[Any] = []
        for k, caster in allowed.items():
            if k in fields and fields[k] is not None:
                sets.append(f"{k} = ?")
                vals.append(caster(fields[k]))
        if "tags" in fields and fields["tags"] is not None:
            sets.append("tags_json = ?")
            vals.append(json.dumps(list(fields["tags"]), ensure_ascii=False))
        if sets:
            vals.append(cur["id"])
            with self._connect() as conn:
                conn.execute(f"UPDATE loras SET {', '.join(sets)} WHERE id = ?", vals)
        return self.get_lora(cur["id"])  # type: ignore[return-value]

    def delete_lora(self, lora_id: str) -> dict[str, Any]:
        cur = self.get_lora(lora_id)
        if not cur:
            raise KeyError(f"LoRA not found: {lora_id}")
        with self._connect() as conn:
            conn.execute("DELETE FROM loras WHERE id = ?", (cur["id"],))
        return cur

    def list_loras(
        self,
        family: str | None = None,
        category: str | None = None,
        favorite_only: bool = False,
    ) -> list[dict[str, Any]]:
        clauses = []
        params: list[Any] = []
        if family:
            clauses.append("family = ?")
            params.append(family)
        if category:
            clauses.append("category = ?")
            params.append(category)
        if favorite_only:
            clauses.append("favorite = 1")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM loras {where} ORDER BY favorite DESC, family, category, filename",
                params,
            ).fetchall()
        return [self._row_to_lora(r) for r in rows]

    @staticmethod
    def _row_to_project(r: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": r["id"],
            "name": r["name"],
            "active_mode": r["active_mode"],
            "workspace_dir": r["workspace_dir"],
            "config": json.loads(r["config_json"]),
            "active_source_artifact_id": r["active_source_artifact_id"],
            "created_at": r["created_at"],
            "updated_at": r["updated_at"],
        }

    @staticmethod
    def _row_to_artifact(r: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": r["id"],
            "project_id": r["project_id"],
            "parent_artifact_id": r["parent_artifact_id"],
            "mode": r["mode"],
            "pipeline": r["pipeline"],
            "image_path": r["image_path"],
            "width": r["width"],
            "height": r["height"],
            "sha256": r["sha256"],
            "recipe": json.loads(r["recipe_json"]),
            "compiled": json.loads(r["compiled_json"]),
            "qa": json.loads(r["qa_json"]),
            "extras": json.loads(r["extras_json"]),
            "starred": bool(r["starred"]) if "starred" in r.keys() else False,
            "preset_id": (r["preset_id"] or "") if "preset_id" in r.keys() else "",
            "created_at": r["created_at"],
        }

    @staticmethod
    def _row_to_lora(r: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": r["id"],
            "filename": r["filename"],
            "path": r["path"],
            "display_name": r["display_name"] or Path(r["filename"]).stem,
            "family": r["family"],
            "base_variant": r["base_variant"] or "default",
            "category": r["category"],
            "trigger_word": r["trigger_word"],
            "recommended_strength": r["recommended_strength"],
            "tags": json.loads(r["tags_json"]),
            "sha256": r["sha256"],
            "license": r["license"],
            "nsfw": bool(r["nsfw"]),
            "favorite": bool(r["favorite"]),
            "source_url": r["source_url"],
            "repo": r["repo"],
            "compat_status": r["compat_status"] or "ok",
            "compat_note": r["compat_note"] or "",
            "size_mb": float(r["size_mb"] or 0.0),
            "rank_hint": r["rank_hint"] or "",
            "created_at": r["created_at"],
        }
