"""SQLite WAL project, artifact lineage, and LoRA library store."""

from __future__ import annotations

import json
import sqlite3
import time
import uuid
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
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS loras (
    id TEXT PRIMARY KEY,
    filename TEXT NOT NULL UNIQUE,
    path TEXT NOT NULL,
    family TEXT NOT NULL DEFAULT 'krea2',
    category TEXT NOT NULL DEFAULT 'style',
    trigger_word TEXT NOT NULL DEFAULT '',
    recommended_strength REAL NOT NULL DEFAULT 0.85,
    tags_json TEXT NOT NULL DEFAULT '[]',
    sha256 TEXT NOT NULL DEFAULT '',
    license TEXT NOT NULL DEFAULT 'custom',
    nsfw INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
);
"""


class StudioStore:
    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path).expanduser().resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA_SQL)

    def list_projects(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM projects ORDER BY updated_at DESC").fetchall()
        return [self._row_to_project(r) for r in rows]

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
    ) -> dict[str, Any]:
        aid = f"art-{uuid.uuid4().hex[:10]}"
        now = time.time()
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO artifacts
                (id, project_id, parent_artifact_id, mode, pipeline, image_path, width, height, sha256, recipe_json, compiled_json, qa_json, extras_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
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
                    now,
                ),
            )
            conn.execute("UPDATE projects SET updated_at=? WHERE id=?", (now, project_id))
        return self.get_artifact(aid)  # type: ignore[return-value]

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
        family: str = "krea2",
        category: str = "style",
        trigger_word: str = "",
        recommended_strength: float = 0.85,
        tags: list[str] | None = None,
        sha256: str = "",
        license_name: str = "custom",
        nsfw: bool = False,
    ) -> dict[str, Any]:
        lid = f"lora-{uuid.uuid4().hex[:8]}"
        now = time.time()
        with self._connect() as conn:
            existing = conn.execute("SELECT id FROM loras WHERE filename = ?", (filename,)).fetchone()
            if existing:
                lid = existing["id"]
                conn.execute(
                    """UPDATE loras SET path=?, family=?, category=?, trigger_word=?, recommended_strength=?,
                    tags_json=?, sha256=?, license=?, nsfw=? WHERE id=?""",
                    (
                        path,
                        family,
                        category,
                        trigger_word,
                        float(recommended_strength),
                        json.dumps(tags or [], ensure_ascii=False),
                        sha256,
                        license_name,
                        1 if nsfw else 0,
                        lid,
                    ),
                )
            else:
                conn.execute(
                    """INSERT INTO loras
                    (id, filename, path, family, category, trigger_word, recommended_strength, tags_json, sha256, license, nsfw, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        lid,
                        filename,
                        path,
                        family,
                        category,
                        trigger_word,
                        float(recommended_strength),
                        json.dumps(tags or [], ensure_ascii=False),
                        sha256,
                        license_name,
                        1 if nsfw else 0,
                        now,
                    ),
                )
            row = conn.execute("SELECT * FROM loras WHERE id = ?", (lid,)).fetchone()
        return self._row_to_lora(row)

    def list_loras(self, family: str | None = None, category: str | None = None) -> list[dict[str, Any]]:
        clauses = []
        params: list[Any] = []
        if family:
            clauses.append("family = ?")
            params.append(family)
        if category:
            clauses.append("category = ?")
            params.append(category)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connect() as conn:
            rows = conn.execute(f"SELECT * FROM loras {where} ORDER BY family, category, filename", params).fetchall()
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
            "created_at": r["created_at"],
        }

    @staticmethod
    def _row_to_lora(r: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": r["id"],
            "filename": r["filename"],
            "path": r["path"],
            "family": r["family"],
            "category": r["category"],
            "trigger_word": r["trigger_word"],
            "recommended_strength": r["recommended_strength"],
            "tags": json.loads(r["tags_json"]),
            "sha256": r["sha256"],
            "license": r["license"],
            "nsfw": bool(r["nsfw"]),
            "created_at": r["created_at"],
        }
