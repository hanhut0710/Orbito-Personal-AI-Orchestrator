"""Milestone 2.1 verification tests: Alembic lifecycle, ADR-0001 constraints, and FTS5."""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from orbito.modules.conversations.models import Conversation, ConversationMessage
from orbito.modules.memories.models import Memory
from orbito.modules.planning.models import Goal, Milestone, Project, Task, TaskDependency
from orbito.modules.preferences.models import UserPreferences
from orbito.shared.database import create_session_factory, create_sqlite_engine

BACKEND_ROOT = Path(__file__).resolve().parents[1]

EXPECTED_DOMAIN_TABLES = {
    "goals",
    "projects",
    "milestones",
    "tasks",
    "task_dependencies",
    "user_preferences",
    "conversations",
    "conversation_messages",
    "memories",
    "user_action_logs",
    "agent_action_logs",
}


def _make_alembic_config(db_path: Path) -> Config:
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path.as_posix()}")
    return cfg


@pytest.fixture()
def migrated_session(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Session:
    monkeypatch.setenv("ORBITO_DATA_DIR", str(tmp_path))
    db_path = tmp_path / "orbito.db"
    cfg = _make_alembic_config(db_path)
    command.upgrade(cfg, "head")

    engine = create_sqlite_engine(db_path)
    session_factory = create_session_factory(engine)
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def test_alembic_upgrade_downgrade_roundtrip(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ORBITO_DATA_DIR", str(tmp_path))
    db_path = tmp_path / "orbito.db"
    cfg = _make_alembic_config(db_path)

    command.upgrade(cfg, "head")
    engine = create_sqlite_engine(db_path)
    try:
        tables = set(inspect(engine).get_table_names())
        assert EXPECTED_DOMAIN_TABLES.issubset(tables)
        assert "memories_fts" in tables
        with engine.connect() as conn:
            assert conn.execute(text("PRAGMA foreign_keys")).scalar_one() == 1
            assert str(conn.execute(text("PRAGMA journal_mode")).scalar_one()).lower() == "wal"
    finally:
        engine.dispose()

    command.downgrade(cfg, "base")
    engine = create_sqlite_engine(db_path)
    try:
        tables_after_downgrade = set(inspect(engine).get_table_names())
        assert EXPECTED_DOMAIN_TABLES.isdisjoint(tables_after_downgrade)
        assert "memories_fts" not in tables_after_downgrade
    finally:
        engine.dispose()

    command.upgrade(cfg, "head")
    engine = create_sqlite_engine(db_path)
    try:
        assert EXPECTED_DOMAIN_TABLES.issubset(set(inspect(engine).get_table_names()))
    finally:
        engine.dispose()


def test_migration_0002_migrates_existing_ollama_preferences_and_roundtrips(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ORBITO_DATA_DIR", str(tmp_path))
    db_path = tmp_path / "orbito.db"
    cfg = _make_alembic_config(db_path)

    # Start at revision 0001 with an existing Ollama row
    command.upgrade(cfg, "0001_initial_schema")
    engine = create_sqlite_engine(db_path)
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO user_preferences (
                        id, ollama_base_url, ollama_model, timezone,
                        work_day_start, work_day_end, default_approval_mode, updated_at
                    ) VALUES (
                        1, 'http://127.0.0.1:11434', 'qwen3:4b', 'Asia/Ho_Chi_Minh',
                        '09:00', '18:00', 'always_ask', '2026-12-14T00:00:00Z'
                    )
                    """
                )
            )
    finally:
        engine.dispose()

    # Upgrade to head (0002) and verify column rename + Gemini default migration
    command.upgrade(cfg, "head")
    engine = create_sqlite_engine(db_path)
    try:
        cols = {c["name"] for c in inspect(engine).get_columns("user_preferences")}
        assert {"llm_base_url", "llm_model"}.issubset(cols)
        assert "ollama_base_url" not in cols
        assert "ollama_model" not in cols
        with engine.connect() as conn:
            row = conn.execute(
                text("SELECT llm_base_url, llm_model, timezone FROM user_preferences WHERE id = 1")
            ).one()
            assert row[0] == "https://generativelanguage.googleapis.com/v1beta"
            assert row[1] == "gemini-3.5-flash-lite"
            assert row[2] == "Asia/Ho_Chi_Minh"
    finally:
        engine.dispose()

    # Downgrade -1 restores legacy columns cleanly
    command.downgrade(cfg, "-1")
    engine = create_sqlite_engine(db_path)
    try:
        cols = {c["name"] for c in inspect(engine).get_columns("user_preferences")}
        assert {"ollama_base_url", "ollama_model"}.issubset(cols)
        assert "llm_base_url" not in cols
    finally:
        engine.dispose()

    # Re-upgrade to head succeeds cleanly
    command.upgrade(cfg, "head")
    engine = create_sqlite_engine(db_path)
    try:
        cols = {c["name"] for c in inspect(engine).get_columns("user_preferences")}
        assert {"llm_base_url", "llm_model"}.issubset(cols)
    finally:
        engine.dispose()


def test_composite_fk_prevents_milestone_project_mismatch(migrated_session: Session) -> None:
    project_a = Project(title="Project A")
    project_b = Project(title="Project B")
    migrated_session.add_all([project_a, project_b])
    migrated_session.flush()

    milestone_a = Milestone(project_id=project_a.id, title="Milestone A1")
    migrated_session.add(milestone_a)
    migrated_session.commit()

    # Valid: standalone task, direct project task, and matching milestone+project task
    standalone = Task(title="Standalone inbox task")
    project_task = Task(project_id=project_a.id, title="Direct project task")
    milestone_task = Task(
        project_id=project_a.id,
        milestone_id=milestone_a.id,
        title="Milestone task",
    )
    migrated_session.add_all([standalone, project_task, milestone_task])
    migrated_session.commit()

    # Invalid: milestone belongs to Project A, but task points to Project B
    mismatched = Task(project_id=project_b.id, milestone_id=milestone_a.id, title="Bad task")
    migrated_session.add(mismatched)
    with pytest.raises(IntegrityError):
        migrated_session.commit()
    migrated_session.rollback()

    # Invalid: milestone_id set while project_id is NULL
    missing_project = Task(project_id=None, milestone_id=milestone_a.id, title="Orphan milestone")
    migrated_session.add(missing_project)
    with pytest.raises(IntegrityError):
        migrated_session.commit()
    migrated_session.rollback()


def test_on_delete_restrict_protects_hierarchy_children(migrated_session: Session) -> None:
    goal = Goal(title="Launch Orbito")
    migrated_session.add(goal)
    migrated_session.flush()

    project = Project(goal_id=goal.id, title="Backend Core")
    migrated_session.add(project)
    migrated_session.flush()

    milestone = Milestone(project_id=project.id, title="M2.1")
    migrated_session.add(milestone)
    migrated_session.flush()

    task = Task(project_id=project.id, milestone_id=milestone.id, title="Write migrations")
    migrated_session.add(task)
    migrated_session.commit()

    # Deleting Goal while Project references it must fail
    migrated_session.delete(goal)
    with pytest.raises(IntegrityError):
        migrated_session.commit()
    migrated_session.rollback()

    # Deleting Milestone while Task references it must fail
    migrated_session.delete(milestone)
    with pytest.raises(IntegrityError):
        migrated_session.commit()
    migrated_session.rollback()

    # Deleting Project while Milestone/Task reference it must fail
    migrated_session.delete(project)
    with pytest.raises(IntegrityError):
        migrated_session.commit()
    migrated_session.rollback()


def test_task_dependencies_check_and_cascade(migrated_session: Session) -> None:
    t1 = Task(title="Task 1")
    t2 = Task(title="Task 2")
    migrated_session.add_all([t1, t2])
    migrated_session.commit()

    # Self-dependency must be blocked by CHECK constraint
    migrated_session.add(TaskDependency(task_id=t1.id, depends_on_task_id=t1.id))
    with pytest.raises(IntegrityError):
        migrated_session.commit()
    migrated_session.rollback()

    # Valid dependency cascades cleanly when Task 2 is deleted
    migrated_session.add(TaskDependency(task_id=t1.id, depends_on_task_id=t2.id))
    migrated_session.commit()

    migrated_session.delete(t2)
    migrated_session.commit()

    remaining = migrated_session.query(TaskDependency).all()
    assert remaining == []


def test_conversation_exclusive_arc_and_set_null(migrated_session: Session) -> None:
    goal = Goal(title="Goal 1")
    project = Project(title="Project 1")
    migrated_session.add_all([goal, project])
    migrated_session.commit()

    # Setting both goal_id and project_id violates Exclusive Arc CHECK
    migrated_session.add(Conversation(title="Invalid", goal_id=goal.id, project_id=project.id))
    with pytest.raises(IntegrityError):
        migrated_session.commit()
    migrated_session.rollback()

    # Valid project-scoped conversation survives project deletion via SET NULL
    conv = Conversation(title="Project chat", project_id=project.id, summary="Initial plan")
    migrated_session.add(conv)
    migrated_session.flush()
    migrated_session.add(ConversationMessage(conversation_id=conv.id, role="user", content="Hi"))
    migrated_session.commit()

    migrated_session.delete(project)
    migrated_session.commit()
    migrated_session.refresh(conv)
    assert conv.project_id is None


def test_singleton_user_preferences_constraint(migrated_session: Session) -> None:
    migrated_session.add(UserPreferences(id=1))
    migrated_session.commit()

    migrated_session.add(UserPreferences(id=2))
    with pytest.raises(IntegrityError):
        migrated_session.commit()
    migrated_session.rollback()


def test_memories_fts5_stays_in_sync(migrated_session: Session) -> None:
    mem = Memory(
        content="Prefer deep work blocks after 20:00 in the evening",
        memory_type="preference",
        status="active",
    )
    migrated_session.add(mem)
    migrated_session.commit()

    hits = migrated_session.execute(
        text(
            """
            SELECT m.id
            FROM memories m
            JOIN memories_fts fts ON m.rowid = fts.rowid
            WHERE memories_fts MATCH 'evening'
            """
        )
    ).scalars().all()
    assert hits == [mem.id]

    # Update content and verify FTS5 index updates automatically via trigger
    mem.content = "Prefer morning deep work before 10:00"
    migrated_session.commit()

    old_hits = migrated_session.execute(
        text("SELECT rowid FROM memories_fts WHERE memories_fts MATCH 'evening'")
    ).all()
    new_hits = migrated_session.execute(
        text("SELECT rowid FROM memories_fts WHERE memories_fts MATCH 'morning'")
    ).all()
    assert old_hits == []
    assert len(new_hits) == 1

    # Delete memory and verify FTS5 row is removed
    migrated_session.delete(mem)
    migrated_session.commit()
    after_delete = migrated_session.execute(
        text("SELECT rowid FROM memories_fts WHERE memories_fts MATCH 'morning'")
    ).all()
    assert after_delete == []
