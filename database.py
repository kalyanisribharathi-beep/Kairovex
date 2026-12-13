"""
KairoVex SQLite Database Layer.

Manages all persistence for the local 'kairovex_habits.db' SQLite database,
including schema setup, CRUD operations, Streak-Rescue updates, DataFrame
synchronization for the Database Inspector, and demo seed data.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

# Store the SQLite database directly in the project root folder.
DB_FILENAME = "kairovex_habits.db"
DB_PATH = Path(__file__).resolve().parent / DB_FILENAME

# Ordered list of columns matching the exact 'habits' table schema.
HABIT_COLUMNS = [
    "id",
    "habit_name",
    "full_goal",
    "low_energy_goal",
    "category",
    "streak_count",
    "skip_count",
    "ai_micro_habit",
    "last_completed",
]

# Columns permitted in generic partial updates to prevent SQL injection.
UPDATABLE_COLUMNS = {
    "habit_name",
    "full_goal",
    "low_energy_goal",
    "category",
    "streak_count",
    "skip_count",
    "ai_micro_habit",
    "last_completed",
}


def get_db_path() -> str:
    """Return the exact absolute filesystem path to 'kairovex_habits.db'."""
    return str(DB_PATH)


def get_connection() -> sqlite3.Connection:
    """Create and return a SQLite connection with dict-like Row access enabled."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Initialize the SQLite database and create the 'habits' table if missing."""
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS habits (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                habit_name TEXT,
                full_goal TEXT,
                low_energy_goal TEXT,
                category TEXT,
                streak_count INTEGER DEFAULT 0,
                skip_count INTEGER DEFAULT 0,
                ai_micro_habit TEXT,
                last_completed TEXT
            )
            """
        )
        conn.commit()


# ---------------------------------------------------------------------------
# CREATE
# ---------------------------------------------------------------------------


def create_habit(
    habit_name: str,
    full_goal: str,
    low_energy_goal: str,
    category: str,
    streak_count: int = 0,
    skip_count: int = 0,
    ai_micro_habit: str | None = None,
    last_completed: str | None = None,
) -> int:
    """Insert a new habit into SQLite and return its auto-generated row ID."""
    init_db()
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO habits (
                habit_name,
                full_goal,
                low_energy_goal,
                category,
                streak_count,
                skip_count,
                ai_micro_habit,
                last_completed
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                habit_name.strip(),
                full_goal.strip(),
                low_energy_goal.strip(),
                category.strip(),
                int(streak_count),
                int(skip_count),
                ai_micro_habit,
                last_completed,
            ),
        )
        conn.commit()
        return int(cursor.lastrowid)


# ---------------------------------------------------------------------------
# READ
# ---------------------------------------------------------------------------


def get_all_habits() -> list[dict[str, Any]]:
    """Fetch all habit records from SQLite as a list of dictionaries."""
    init_db()
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM habits ORDER BY id ASC").fetchall()
        return [dict(row) for row in rows]


def get_habit_by_id(habit_id: int) -> dict[str, Any] | None:
    """Fetch a single habit record by ID, or return None if it does not exist."""
    init_db()
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM habits WHERE id = ?", (int(habit_id),)
        ).fetchone()
        return dict(row) if row else None


def get_habits_dataframe() -> pd.DataFrame:
    """Read the entire 'habits' table into a Pandas DataFrame with fixed columns."""
    habits = get_all_habits()
    if not habits:
        return pd.DataFrame(columns=HABIT_COLUMNS)
    df = pd.DataFrame(habits)
    return df[HABIT_COLUMNS]


def get_habits_as_json() -> str:
    """Serialize all rows in 'kairovex_habits.db' to formatted JSON for AI context."""
    habits = get_all_habits()
    return json.dumps(habits, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------------------
# UPDATE
# ---------------------------------------------------------------------------


def update_habit(habit_id: int, **fields: Any) -> bool:
    """Update specific whitelisted fields on an existing habit row by ID."""
    filtered = {k: v for k, v in fields.items() if k in UPDATABLE_COLUMNS}
    if not filtered:
        return False

    assignments = ", ".join(f"{col} = ?" for col in filtered)
    values = list(filtered.values()) + [int(habit_id)]

    init_db()
    with get_connection() as conn:
        cursor = conn.execute(
            f"UPDATE habits SET {assignments} WHERE id = ?",
            values,
        )
        conn.commit()
        return cursor.rowcount > 0


def check_in_habit(habit_id: int) -> dict[str, Any] | None:
    """
    Record a completed check-in for a habit.

    Increments streak_count by 1, resets skip_count to 0, clears any active
    ai_micro_habit rescue prompt, and stamps last_completed with the local time.
    """
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    init_db()
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE habits
            SET streak_count = COALESCE(streak_count, 0) + 1,
                skip_count = 0,
                ai_micro_habit = NULL,
                last_completed = ?
            WHERE id = ?
            """,
            (timestamp, int(habit_id)),
        )
        conn.commit()
    return get_habit_by_id(habit_id)


def skip_habit(habit_id: int) -> dict[str, Any] | None:
    """Increment skip_count by 1 for a habit and return the updated record."""
    init_db()
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE habits
            SET skip_count = COALESCE(skip_count, 0) + 1
            WHERE id = ?
            """,
            (int(habit_id),),
        )
        conn.commit()
    return get_habit_by_id(habit_id)


def save_ai_micro_habit(habit_id: int, micro_habit: str) -> None:
    """Persist a Gemini-generated 2-minute micro-habit in 'ai_micro_habit'."""
    update_habit(habit_id, ai_micro_habit=micro_habit.strip())


def _clean_text(value: Any) -> str | None:
    """Convert Pandas NaN/None cell values into clean strings or None."""
    if value is None or pd.isna(value):
        return None
    text = str(value).strip()
    return text if text else None


def _clean_int(value: Any, default: int = 0) -> int:
    """Convert Pandas cell values into non-negative integers safely."""
    if value is None or pd.isna(value):
        return default
    try:
        return max(0, int(float(value)))
    except (TypeError, ValueError):
        return default


def sync_dataframe_to_db(edited_df: pd.DataFrame) -> None:
    """
    Commit edits made in the Database Inspector's st.data_editor to SQLite.

    Updates existing rows matched by ID, deletes rows removed in the editor,
    and inserts newly added rows that have a non-empty habit_name.
    """
    init_db()
    with get_connection() as conn:
        existing_ids = {
            row["id"] for row in conn.execute("SELECT id FROM habits").fetchall()
        }
        kept_ids: set[int] = set()

        for _, row in edited_df.iterrows():
            raw_id = row.get("id")
            habit_name = _clean_text(row.get("habit_name"))
            full_goal = _clean_text(row.get("full_goal")) or ""
            low_energy_goal = _clean_text(row.get("low_energy_goal")) or ""
            category = _clean_text(row.get("category")) or "General"
            streak_count = _clean_int(row.get("streak_count"), default=0)
            skip_count = _clean_int(row.get("skip_count"), default=0)
            ai_micro_habit = _clean_text(row.get("ai_micro_habit"))
            last_completed = _clean_text(row.get("last_completed"))

            if raw_id is not None and not pd.isna(raw_id):
                habit_id = int(float(raw_id))
                kept_ids.add(habit_id)
                conn.execute(
                    """
                    UPDATE habits
                    SET habit_name = ?,
                        full_goal = ?,
                        low_energy_goal = ?,
                        category = ?,
                        streak_count = ?,
                        skip_count = ?,
                        ai_micro_habit = ?,
                        last_completed = ?
                    WHERE id = ?
                    """,
                    (
                        habit_name or "Untitled Habit",
                        full_goal,
                        low_energy_goal,
                        category,
                        streak_count,
                        skip_count,
                        ai_micro_habit,
                        last_completed,
                        habit_id,
                    ),
                )
            elif habit_name:
                # Insert newly added rows that contain at least a habit name.
                cursor = conn.execute(
                    """
                    INSERT INTO habits (
                        habit_name,
                        full_goal,
                        low_energy_goal,
                        category,
                        streak_count,
                        skip_count,
                        ai_micro_habit,
                        last_completed
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        habit_name,
                        full_goal,
                        low_energy_goal,
                        category,
                        streak_count,
                        skip_count,
                        ai_micro_habit,
                        last_completed,
                    ),
                )
                kept_ids.add(int(cursor.lastrowid))

        # Remove any existing rows that were deleted inside st.data_editor.
        ids_to_delete = existing_ids - kept_ids
        for del_id in ids_to_delete:
            conn.execute("DELETE FROM habits WHERE id = ?", (del_id,))

        conn.commit()


# ---------------------------------------------------------------------------
# DELETE & DEMO SEEDING
# ---------------------------------------------------------------------------


def delete_habit(habit_id: int) -> bool:
    """Delete a habit record by ID and return True if a row was removed."""
    init_db()
    with get_connection() as conn:
        cursor = conn.execute("DELETE FROM habits WHERE id = ?", (int(habit_id),))
        conn.commit()
        return cursor.rowcount > 0


def load_sample_habits() -> int:
    """
    Insert 4 curated sample habits into SQLite for rapid live demos.

    Includes varied categories, streaks, and a habit at skip_count=2 so
    one 'Skip Today' click immediately demonstrates the Gemini Streak-Rescue rule.
    """
    samples = [
        {
            "habit_name": "Deep Work Coding Sprint",
            "full_goal": "Complete 60 minutes of uninterrupted feature coding before noon.",
            "low_energy_goal": "Review one open pull request or fix a single small bug.",
            "category": "Focus",
            "streak_count": 7,
            "skip_count": 0,
            "ai_micro_habit": None,
            "last_completed": "2026-12-12 09:45",
        },
        {
            "habit_name": "Evening Strength & Mobility",
            "full_goal": "40-minute kettlebell circuit and 10-minute hip mobility flow.",
            "low_energy_goal": "Do 10 bodyweight squats and 3 minutes of shoulder stretches.",
            "category": "Health",
            "streak_count": 3,
            "skip_count": 2,
            "ai_micro_habit": None,
            "last_completed": "2026-12-09 19:20",
        },
        {
            "habit_name": "Technical Reading & Notes",
            "full_goal": "Read 25 pages of systems design literature and write 3 takeaways.",
            "low_energy_goal": "Read 2 pages and highlight one useful concept.",
            "category": "Learning",
            "streak_count": 12,
            "skip_count": 0,
            "ai_micro_habit": None,
            "last_completed": "2026-12-12 21:10",
        },
        {
            "habit_name": "Mindful Evening Wind-Down",
            "full_goal": "Screen-free 30 minutes with journaling and 10-minute breathwork.",
            "low_energy_goal": "Put phone on charger outside bedroom and take 5 deep breaths.",
            "category": "Mindfulness",
            "streak_count": 1,
            "skip_count": 3,
            "ai_micro_habit": "Set your phone across the room, open your notebook, and write just one sentence about today.",
            "last_completed": "2026-12-07 22:30",
        },
    ]

    for item in samples:
        create_habit(**item)

    return len(samples)
