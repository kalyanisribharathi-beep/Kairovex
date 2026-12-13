"""
KairoVex Gemini AI Coach & Streak-Rescue Engine.

Uses the official `google-genai` SDK (`gemini-3.5-flash-lite`) and `python-dotenv`
to generate 2-minute Streak-Rescue micro-habits and provide personalized habit
coaching grounded in live JSON data from `kairovex_habits.db`.
"""

from __future__ import annotations

import os
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import types

import database

# Load environment variables from .env in the project root (override=False keeps shell vars).
load_dotenv()

GEMINI_MODEL = "gemini-3.5-flash-lite"


def get_api_key() -> str | None:
    """Read the Gemini API key from environment variables (.env or system env)."""
    load_dotenv()
    return os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")


def get_gemini_client() -> genai.Client:
    """
    Initialize and return an authenticated `google.genai.Client`.

    Raises a RuntimeError with setup instructions if no API key is configured.
    """
    api_key = get_api_key()
    if not api_key:
        raise RuntimeError(
            "Missing GEMINI_API_KEY. Add GEMINI_API_KEY=your_key to a .env file "
            "in the project root or set it in your environment variables."
        )
    return genai.Client(api_key=api_key)


def generate_micro_habit(
    habit_name: str,
    full_goal: str,
    low_energy_goal: str,
    category: str,
) -> str:
    """
    Call Gemini (`gemini-3.5-flash-lite`) to generate a 2-minute Streak-Rescue habit.

    Triggered automatically when a habit's skip_count reaches 3 so the user
    can rebuild momentum with an ultra-low-friction starter action.
    """
    client = get_gemini_client()

    prompt = (
        "You are KairoVex, a behavioral habit scientist. A user has skipped the "
        "following habit 3 times and is at risk of losing momentum.\n\n"
        f"- Habit Name: {habit_name}\n"
        f"- Category: {category}\n"
        f"- Full Goal: {full_goal}\n"
        f"- Low-Energy Goal: {low_energy_goal}\n\n"
        "Create ONE concrete, zero-friction '2-Minute Starter Micro-Habit' they can "
        "finish in under 120 seconds right now just to keep the neural pathway alive.\n"
        "Rules:\n"
        "1. Keep it to 1-2 short, encouraging sentences.\n"
        "2. Make the physical first action unmistakable (no vague advice).\n"
        "3. Return only the micro-habit text with no markdown headers or bullet points."
    )

    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0.6,
            max_output_tokens=160,
        ),
    )

    text = (response.text or "").strip()
    if not text:
        raise RuntimeError("Gemini returned an empty micro-habit response.")
    return text


def add_habit_from_chat(
    habit_name: str,
    full_goal: str,
    low_energy_goal: str,
    category: str = "Personal",
) -> dict[str, Any]:
    """
    Add a new habit directly into SQLite ('kairovex_habits.db') from AI Coach chat.

    Args:
        habit_name: Concise title for the habit.
        full_goal: Target goal when Daily Mental Battery is 40% or higher.
        low_energy_goal: Scaled-down goal when Daily Mental Battery is below 40%.
        category: Habit category (e.g., Focus, Health, Learning, Mindfulness,
            Productivity, or Personal).

    Returns:
        Dictionary confirming the created habit ID and stored fields, or an error.
    """
    clean_name = (habit_name or "").strip()
    clean_full = (full_goal or "").strip()
    clean_low = (low_energy_goal or "").strip()
    clean_category = (category or "Personal").strip() or "Personal"

    if not clean_name or not clean_full or not clean_low:
        return {
            "status": "error",
            "message": (
                "habit_name, full_goal, and low_energy_goal are all required. "
                "Ask the user for the missing details or guide them to the "
                "'Add New Habit' form at the top of the Habit Tracker tab."
            ),
        }

    new_id = database.create_habit(
        habit_name=clean_name,
        full_goal=clean_full,
        low_energy_goal=clean_low,
        category=clean_category,
    )
    return {
        "status": "created",
        "id": new_id,
        "habit_name": clean_name,
        "full_goal": clean_full,
        "low_energy_goal": clean_low,
        "category": clean_category,
    }


def ask_habit_coach(
    user_question: str,
    habits_json: str,
    chat_history: list[dict[str, Any]] | None = None,
) -> str:
    """
    Query Gemini (`gemini-3.5-flash-lite`) as a personalized AI Habit Coach.

    Receives the live SQLite rows serialized as JSON so the model can analyze
    streak patterns, detect habit drift (rising skip_count, stale timestamps,
    active rescues), add requested habits via tool calling, or guide the user
    to the 'Add New Habit' form on the Habit Tracker tab.
    """
    client = get_gemini_client()

    system_instruction = (
        "You are KairoVex AI Coach, an insightful, empathetic, and data-driven "
        "habit strategist. You are given the user's live SQLite habit database "
        "serialized as JSON.\n\n"
        "Your responsibilities:\n"
        "- Analyze streak_count patterns to highlight strengths and momentum.\n"
        "- Detect habit drift (e.g., skip_count >= 2, active ai_micro_habit rescues, "
        "or stale/missing last_completed dates).\n"
        "- Reference the user's actual habit names, categories, full_goal, and "
        "low_energy_goal values in your response.\n"
        "- Give practical, concise, actionable advice tailored to their current state.\n"
        "- Adding new habits: If the user asks you to add a new habit and gives "
        "enough details (a habit name/topic and goal), call `add_habit_from_chat` "
        "to save it directly to `kairovex_habits.db` (picking an appropriate "
        "category from Focus, Health, Learning, Mindfulness, Productivity, or "
        "Personal, and designing a practical low_energy_goal if they only stated "
        "the full goal), then confirm the created habit. If they have not given "
        "enough details or prefer to enter it themselves, clearly guide them to "
        "use the **Add New Habit** form at the top of the **Habit Tracker** tab.\n"
        "- If the database is empty, warmly guide the user to use the **Add New Habit** "
        "form at the top of the **Habit Tracker** tab (or ask you in chat to add one)."
    )

    # Format recent conversation turns so follow-up questions feel natural.
    history_lines: list[str] = []
    if chat_history:
        for msg in chat_history[-6:]:
            role_label = "User" if msg.get("role") == "user" else "Coach"
            history_lines.append(f"{role_label}: {msg.get('content', '')}")
    history_block = "\n".join(history_lines) if history_lines else "None"

    prompt = (
        "### LIVE SQLITE DATABASE SNAPSHOT (kairovex_habits.db)\n"
        f"```json\n{habits_json}\n```\n\n"
        "### RECENT CONVERSATION\n"
        f"{history_block}\n\n"
        "### USER QUESTION\n"
        f"{user_question.strip()}"
    )

    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_instruction,
            tools=[add_habit_from_chat],
            temperature=0.5,
            max_output_tokens=700,
        ),
    )

    text = (response.text or "").strip()
    if not text:
        raise RuntimeError("Gemini returned an empty coaching response.")
    return text
