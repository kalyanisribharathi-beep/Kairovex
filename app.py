"""
KairoVex — Adaptive Dark-Mode Habit Tracker (Streamlit Application).

Provides two main tabs:
1. Habit Tracker: Mental-battery-adaptive goal highlighting, habit creation,
   Check-In / Skip / Delete controls, automatic Gemini (`gemini-3.5-flash-lite`)
   Streak-Rescue at 3 skips, and a JSON-contextualized AI Habit Coach chat.
2. Database Inspector: Live SQLite path inspection, editable st.data_editor
   synced back to 'kairovex_habits.db', CSV export, and 4-habit demo seeding.
"""

from __future__ import annotations

from datetime import datetime
import hmac
import html
from typing import Any

import pandas as pd
import streamlit as st

import ai_coach
import database

ADMIN_PIN = "admin2026"


def configure_page() -> None:
    """Configure Streamlit page metadata and initialize app session state."""
    st.set_page_config(
        page_title="KairoVex | Adaptive Habit Tracker",
        page_icon="⚡",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    database.init_db()

    if "coach_messages" not in st.session_state:
        st.session_state["coach_messages"] = [
            {
                "role": "assistant",
                "content": (
                    "Welcome to **KairoVex AI Coach**. Ask me about your streak "
                    "patterns, emerging habit drift, or how to adapt your goals "
                    "to today's mental battery."
                ),
            }
        ]
    if "flash_notice" not in st.session_state:
        st.session_state["flash_notice"] = None
    if "admin_unlocked" not in st.session_state:
        st.session_state["admin_unlocked"] = False
    if "pending_toasts" not in st.session_state:
        st.session_state["pending_toasts"] = []
    if "trigger_balloons" not in st.session_state:
        st.session_state["trigger_balloons"] = False


def inject_custom_css() -> None:
    """Inject modern dark-mode CSS for habit cards, goal pills, and callouts."""
    st.markdown(
        """
        <style>
        /* App canvas & typography polish */
        .stApp {
            background-color: #0B0F17;
            color: #F1F5F9;
        }
        [data-testid="stSidebar"] {
            background-color: #101622;
            border-right: 1px solid #1E293B;
        }
        .kv-header {
            padding: 0.25rem 0 1rem 0;
        }
        .kv-brand-row {
            display: flex;
            align-items: center;
            gap: 0.85rem;
        }
        .kv-sidebar-brand {
            display: flex;
            align-items: center;
            gap: 0.65rem;
            padding-bottom: 0.75rem;
            margin-bottom: 0.5rem;
            border-bottom: 1px solid #1E293B;
        }
        .kv-sidebar-brand-name {
            font-size: 1.2rem;
            font-weight: 800;
            letter-spacing: -0.01em;
            color: #F8FAFC;
        }
        .kv-title {
            font-size: 2rem;
            font-weight: 800;
            letter-spacing: -0.02em;
            background: linear-gradient(90deg, #34D399 0%, #38BDF8 55%, #A78BFA 100%);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            margin: 0;
        }
        .kv-subtitle {
            color: #94A3B8;
            font-size: 0.95rem;
            margin-top: 0.2rem;
        }

        /* Habit Card Container */
        .kv-card {
            background: linear-gradient(180deg, #131A26 0%, #0F1520 100%);
            border: 1px solid #1E293B;
            border-radius: 14px;
            padding: 1.15rem 1.25rem 0.95rem 1.25rem;
            margin-bottom: 0.65rem;
            box-shadow: 0 8px 24px rgba(0, 0, 0, 0.28);
        }
        .kv-card-header {
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            gap: 0.75rem;
            margin-bottom: 0.75rem;
            flex-wrap: wrap;
        }
        .kv-habit-name {
            font-size: 1.18rem;
            font-weight: 700;
            color: #F8FAFC;
            margin: 0;
        }
        .kv-category-pill {
            display: inline-block;
            font-size: 0.74rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            color: #93C5FD;
            background: rgba(59, 130, 246, 0.14);
            border: 1px solid rgba(59, 130, 246, 0.35);
            border-radius: 999px;
            padding: 0.2rem 0.65rem;
        }

        /* Metrics row inside card */
        .kv-stats-row {
            display: flex;
            gap: 0.75rem;
            flex-wrap: wrap;
            margin-bottom: 0.85rem;
        }
        .kv-stat-chip {
            font-size: 0.82rem;
            color: #CBD5E1;
            background: #182233;
            border: 1px solid #273449;
            border-radius: 8px;
            padding: 0.28rem 0.65rem;
        }
        .kv-stat-chip strong {
            color: #F8FAFC;
        }
        .kv-stat-warn {
            border-color: rgba(245, 158, 11, 0.45);
            background: rgba(245, 158, 11, 0.1);
            color: #FDE68A;
        }

        /* Goal boxes with Mental Battery adaptive highlighting */
        .kv-goal-box {
            border-radius: 10px;
            padding: 0.7rem 0.9rem;
            margin-bottom: 0.55rem;
            transition: all 0.2s ease;
        }
        .kv-goal-active-full {
            background: rgba(16, 185, 129, 0.12);
            border: 1.5px solid #10B981;
            box-shadow: 0 0 0 1px rgba(16, 185, 129, 0.2);
        }
        .kv-goal-active-low {
            background: rgba(245, 158, 11, 0.13);
            border: 1.5px solid #F59E0B;
            box-shadow: 0 0 0 1px rgba(245, 158, 11, 0.22);
        }
        .kv-goal-dim {
            background: rgba(15, 23, 42, 0.55);
            border: 1px solid #1E293B;
            opacity: 0.62;
        }
        .kv-goal-label {
            font-size: 0.72rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            margin-bottom: 0.2rem;
        }
        .kv-label-full { color: #34D399; }
        .kv-label-low { color: #FBBF24; }
        .kv-label-dim { color: #64748B; }
        .kv-goal-text {
            font-size: 0.93rem;
            color: #E2E8F0;
            line-height: 1.4;
        }

        /* Streak-Rescue Gemini Callout Box */
        .kv-rescue-callout {
            background: linear-gradient(135deg, rgba(139, 92, 246, 0.18), rgba(245, 158, 11, 0.14));
            border: 1.5px solid #A78BFA;
            border-left: 5px solid #A78BFA;
            border-radius: 10px;
            padding: 0.75rem 0.95rem;
            margin-top: 0.65rem;
        }
        .kv-rescue-title {
            font-size: 0.75rem;
            font-weight: 800;
            text-transform: uppercase;
            letter-spacing: 0.07em;
            color: #DDD6FE;
            margin-bottom: 0.25rem;
        }
        .kv-rescue-body {
            font-size: 0.92rem;
            color: #F5F3FF;
            line-height: 1.45;
        }

        /* Sidebar mode card */
        .kv-battery-card {
            border-radius: 12px;
            padding: 0.85rem 0.95rem;
            margin-top: 0.5rem;
            margin-bottom: 1rem;
        }
        .kv-battery-full {
            background: rgba(16, 185, 129, 0.12);
            border: 1px solid rgba(16, 185, 129, 0.45);
        }
        .kv-battery-low {
            background: rgba(245, 158, 11, 0.12);
            border: 1px solid rgba(245, 158, 11, 0.45);
        }

        /* Touch-friendly & mobile-responsive polish */
        .stButton > button, .stFormSubmitButton > button {
            min-height: 2.6rem;
            border-radius: 10px;
            font-weight: 600;
        }
        @media (max-width: 768px) {
            .kv-title {
                font-size: 1.65rem;
            }
            .kv-card {
                padding: 0.95rem 1rem 0.85rem 1rem;
                border-radius: 12px;
            }
            .kv-habit-name {
                font-size: 1.05rem;
            }
            .kv-stats-row {
                gap: 0.45rem;
            }
            .kv-stat-chip {
                font-size: 0.78rem;
                padding: 0.24rem 0.52rem;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def get_logo_svg(size: int = 46) -> str:
    """Return a sleek geometric SVG badge (lightning bolt + upward momentum arc)."""
    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 64 64" fill="none" '
        'xmlns="http://www.w3.org/2000/svg" role="img" aria-label="KairoVex Logo">'
        '<rect x="2" y="2" width="60" height="60" rx="16" fill="#0F172A" '
        'stroke="#00D4AA" stroke-width="2.5" stroke-opacity="0.9"/>'
        '<path d="M13 44 C15 24, 29 14, 49 14" stroke="#00D4AA" '
        'stroke-width="3.2" stroke-linecap="round" fill="none"/>'
        '<path d="M44 10.5 L51 14 L46.5 20.5" stroke="#00D4AA" '
        'stroke-width="3" stroke-linecap="round" stroke-linejoin="round" fill="none"/>'
        '<polygon points="35,16 22,34 31,34 27,50 42,30 33,30" '
        'fill="#00D4AA" stroke="#0F172A" stroke-width="2" stroke-linejoin="round"/>'
        "</svg>"
    )


def queue_toast(message: str, icon: str = "⚡") -> None:
    """Queue a toast notification so it renders reliably after st.rerun()."""
    st.session_state["pending_toasts"].append((message, icon))


def flush_ui_feedback() -> None:
    """Display queued toasts, milestone balloons, and flash notices once per rerun."""
    for message, icon in st.session_state.get("pending_toasts", []):
        st.toast(message, icon=icon)
    st.session_state["pending_toasts"] = []

    if st.session_state.get("trigger_balloons", False):
        st.balloons()
        st.session_state["trigger_balloons"] = False

    notice = st.session_state.get("flash_notice")
    if not notice:
        return
    level, message = notice
    if level == "success":
        st.success(message)
    elif level == "warning":
        st.warning(message)
    elif level == "error":
        st.error(message)
    else:
        st.info(message)
    st.session_state["flash_notice"] = None


def render_sidebar(habits: list[dict[str, Any]]) -> int:
    """
    Render the left sidebar with the Daily Mental Battery slider and summary stats.

    Returns the current battery percentage (0-100).
    """
    with st.sidebar:
        st.markdown(
            f"""
            <div class="kv-sidebar-brand">
                {get_logo_svg(34)}
                <span class="kv-sidebar-brand-name">KairoVex</span>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown("## ⚡ Mental Battery")
        battery = st.slider(
            "Daily Mental Battery (0-100%)",
            min_value=0,
            max_value=100,
            value=70,
            step=5,
            help="Below 40% highlights low-energy goals; 40% or above highlights full goals.",
        )

        # Notify the user via toast whenever Mental Battery crosses the 40% mode threshold.
        current_mode = "low" if battery < 40 else "full"
        if "prev_battery_mode" not in st.session_state:
            st.session_state["prev_battery_mode"] = current_mode
        elif st.session_state["prev_battery_mode"] != current_mode:
            st.session_state["prev_battery_mode"] = current_mode
            if current_mode == "low":
                st.toast(
                    f"Low-Energy Mode ({battery}%) — showing gentle goals.",
                    icon="🪫",
                )
            else:
                st.toast(
                    f"Full-Capacity Mode ({battery}%) — full goals active!",
                    icon="🔋",
                )

        if battery < 40:
            st.markdown(
                f"""
                <div class="kv-battery-card kv-battery-low">
                    <div style="font-weight:700; color:#FBBF24; font-size:0.9rem;">
                        🪫 Low-Energy Mode ({battery}%)
                    </div>
                    <div style="color:#E2E8F0; font-size:0.83rem; margin-top:0.3rem;">
                        Highlighting <strong>Low-Energy Goals</strong> across all cards
                        to protect your consistency without burnout.
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f"""
                <div class="kv-battery-card kv-battery-full">
                    <div style="font-weight:700; color:#34D399; font-size:0.9rem;">
                        🔋 Full-Capacity Mode ({battery}%)
                    </div>
                    <div style="color:#E2E8F0; font-size:0.83rem; margin-top:0.3rem;">
                        Highlighting <strong>Full Goals</strong> across all cards
                        to maximize daily momentum.
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        st.divider()
        st.markdown("### 📊 Live Snapshot")
        total_habits = len(habits)
        total_streaks = sum(int(h.get("streak_count") or 0) for h in habits)
        active_rescues = sum(1 for h in habits if h.get("ai_micro_habit"))

        col1, col2 = st.columns(2)
        col1.metric("Habits", total_habits)
        col2.metric("Total Streak", total_streaks)
        st.metric("Active AI Rescues", active_rescues)

        st.divider()
        if ai_coach.get_api_key():
            st.caption(f"🟢 Gemini API key loaded (`{ai_coach.GEMINI_MODEL}`)")
        else:
            st.caption("🟡 `GEMINI_API_KEY` not detected in `.env` or environment")

    return battery


def render_create_habit_form() -> None:
    """Render the form to create and persist a new habit in SQLite."""
    with st.expander("➕ Add New Habit", expanded=False):
        with st.form("create_habit_form", clear_on_submit=True):
            col1, col2 = st.columns([2, 1])
            with col1:
                habit_name = st.text_input(
                    "Habit Name",
                    placeholder="e.g., Morning Deep Work",
                )
            with col2:
                category = st.selectbox(
                    "Category",
                    options=[
                        "Focus",
                        "Health",
                        "Learning",
                        "Mindfulness",
                        "Productivity",
                        "Personal",
                    ],
                )

            full_goal = st.text_input(
                "Full Goal (Battery ≥ 40%)",
                placeholder="e.g., Code uninterrupted for 60 minutes",
            )
            low_energy_goal = st.text_input(
                "Low-Energy Goal (Battery < 40%)",
                placeholder="e.g., Fix one small issue or review 10 lines of code",
            )

            submitted = st.form_submit_button("Add Habit", type="primary")
            if submitted:
                if not habit_name.strip() or not full_goal.strip() or not low_energy_goal.strip():
                    st.error(
                        "Please fill in Habit Name, Full Goal, and Low-Energy Goal."
                    )
                else:
                    database.create_habit(
                        habit_name=habit_name,
                        full_goal=full_goal,
                        low_energy_goal=low_energy_goal,
                        category=category,
                    )
                    st.session_state["flash_notice"] = (
                        "success",
                        f"Added habit '{habit_name.strip()}'.",
                    )
                    st.rerun()


def handle_skip_today(habit: dict[str, Any]) -> None:
    """
    Increment skip_count and trigger Gemini Streak-Rescue when skip_count hits 3.

    Automatically calls `gemini-3.5-flash-lite` to generate a 2-minute micro-habit,
    saves it to SQLite, and surfaces status feedback across the rerun.
    """
    habit_id = int(habit["id"])
    updated = database.skip_habit(habit_id)
    if not updated:
        return

    new_skips = int(updated.get("skip_count") or 0)
    needs_rescue = new_skips == 3 or (
        new_skips > 3 and not updated.get("ai_micro_habit")
    )

    if needs_rescue:
        try:
            with st.spinner("3 skips reached — activating Gemini Streak-Rescue..."):
                micro_habit = ai_coach.generate_micro_habit(
                    habit_name=str(updated.get("habit_name") or ""),
                    full_goal=str(updated.get("full_goal") or ""),
                    low_energy_goal=str(updated.get("low_energy_goal") or ""),
                    category=str(updated.get("category") or "General"),
                )
            database.save_ai_micro_habit(habit_id, micro_habit)
            queue_toast(
                f"Streak-Rescue activated for '{updated['habit_name']}' (3 skips)!",
                icon="🛟",
            )
            st.session_state["flash_notice"] = (
                "warning",
                f"Streak-Rescue activated for '{updated['habit_name']}' (3 skips)!",
            )
        except Exception as exc:
            queue_toast(
                f"Skipped '{updated['habit_name']}' (3 skips — AI rescue failed).",
                icon="⚠️",
            )
            st.session_state["flash_notice"] = (
                "error",
                f"Skip recorded (3 skips), but Gemini Streak-Rescue failed: {exc}",
            )
    else:
        queue_toast(
            f"Skipped '{updated['habit_name']}' today (Skip count: {new_skips}).",
            icon="⏭️",
        )
        st.session_state["flash_notice"] = (
            "info",
            f"Skipped '{updated['habit_name']}' today (Skip count: {new_skips}).",
        )


def render_habit_card(habit: dict[str, Any], battery: int) -> None:
    """
    Render an individual habit card with battery-adaptive goal highlighting,
    Streak-Rescue callout display, and Check-In / Skip / Delete buttons.
    """
    habit_id = int(habit["id"])
    name = html.escape(str(habit.get("habit_name") or "Untitled Habit"))
    category = html.escape(str(habit.get("category") or "General"))
    full_goal = html.escape(str(habit.get("full_goal") or ""))
    low_energy_goal = html.escape(str(habit.get("low_energy_goal") or ""))
    streak = int(habit.get("streak_count") or 0)
    skips = int(habit.get("skip_count") or 0)
    last_completed = html.escape(str(habit.get("last_completed") or "Never"))
    ai_micro_habit = habit.get("ai_micro_habit")

    is_low_energy = battery < 40
    full_box_cls = "kv-goal-box kv-goal-dim" if is_low_energy else "kv-goal-box kv-goal-active-full"
    low_box_cls = "kv-goal-box kv-goal-active-low" if is_low_energy else "kv-goal-box kv-goal-dim"
    full_label_cls = "kv-goal-label kv-label-dim" if is_low_energy else "kv-goal-label kv-label-full"
    low_label_cls = "kv-goal-label kv-label-low" if is_low_energy else "kv-goal-label kv-label-dim"

    full_badge = "Full Goal" if is_low_energy else "★ Active Target • Full Goal"
    low_badge = "★ Active Target • Low-Energy Goal" if is_low_energy else "Low-Energy Goal"
    skip_chip_cls = "kv-stat-chip kv-stat-warn" if skips >= 2 else "kv-stat-chip"

    rescue_html = ""
    if ai_micro_habit:
        escaped_micro = html.escape(str(ai_micro_habit))
        rescue_html = (
            '<div class="kv-rescue-callout">'
            '<div class="kv-rescue-title">🛟 Streak-Rescue • 2-Minute AI Micro-Habit</div>'
            f'<div class="kv-rescue-body">{escaped_micro}</div>'
            "</div>"
        )

    card_html = (
        '<div class="kv-card">'
        '<div class="kv-card-header">'
        f'<div class="kv-habit-name">{name}</div>'
        f'<span class="kv-category-pill">{category}</span>'
        "</div>"
        '<div class="kv-stats-row">'
        f'<span class="kv-stat-chip">🔥 Streak: <strong>{streak}</strong></span>'
        f'<span class="{skip_chip_cls}">⏭️ Skips: <strong>{skips}</strong></span>'
        f'<span class="kv-stat-chip">🕒 Last Done: <strong>{last_completed}</strong></span>'
        "</div>"
        f'<div class="{full_box_cls}">'
        f'<div class="{full_label_cls}">{full_badge}</div>'
        f'<div class="kv-goal-text">{full_goal}</div>'
        "</div>"
        f'<div class="{low_box_cls}">'
        f'<div class="{low_label_cls}">{low_badge}</div>'
        f'<div class="kv-goal-text">{low_energy_goal}</div>'
        "</div>"
        f"{rescue_html}"
        "</div>"
    )
    st.markdown(card_html, unsafe_allow_html=True)

    # Render the 3 required action buttons beneath the card.
    b1, b2, b3 = st.columns(3)
    with b1:
        if st.button("✅ Check-In Done", key=f"done_{habit_id}", use_container_width=True):
            updated = database.check_in_habit(habit_id)
            if updated:
                new_streak = int(updated.get("streak_count") or 0)
                queue_toast(
                    f"Checked in '{updated['habit_name']}'! Streak: {new_streak}",
                    icon="✅",
                )
                if new_streak > 0 and new_streak % 7 == 0:
                    st.session_state["trigger_balloons"] = True
                    queue_toast(
                        f"Milestone! '{updated['habit_name']}' hit a {new_streak}-day streak!",
                        icon="🎈",
                    )
                st.session_state["flash_notice"] = (
                    "success",
                    f"Checked in '{updated['habit_name']}'! Streak is now {new_streak}.",
                )
            st.rerun()
    with b2:
        if st.button("⏭️ Skip Today", key=f"skip_{habit_id}", use_container_width=True):
            handle_skip_today(habit)
            st.rerun()
    with b3:
        if st.button("🗑️ Delete", key=f"delete_{habit_id}", use_container_width=True):
            database.delete_habit(habit_id)
            st.session_state["flash_notice"] = (
                "info",
                f"Deleted habit '{habit.get('habit_name')}'.",
            )
            st.rerun()


def run_coach_query(question: str) -> None:
    """
    Append the user question, read live SQLite habits as JSON, query ai_coach,
    and update the AI Habit Coach chat history.
    """
    clean_question = question.strip()
    if not clean_question:
        return

    prior_history = list(st.session_state["coach_messages"])
    st.session_state["coach_messages"].append(
        {"role": "user", "content": clean_question}
    )

    # Read the latest SQLite snapshot as JSON immediately before calling Gemini.
    habits_json = database.get_habits_as_json()
    try:
        with st.spinner(
            f"Analyzing live habit database with {ai_coach.GEMINI_MODEL}..."
        ):
            reply = ai_coach.ask_habit_coach(
                user_question=clean_question,
                habits_json=habits_json,
                chat_history=prior_history,
            )
    except Exception as exc:
        reply = f"⚠️ Unable to reach Gemini AI Coach: `{exc}`"

    st.session_state["coach_messages"].append(
        {"role": "assistant", "content": reply}
    )
    st.rerun()


def render_ai_coach_chat(battery: int) -> None:
    """
    Render the AI Habit Coach chat box inside Tab 1 with quick-prompt buttons.

    Before every Gemini call, reads all rows fresh from 'kairovex_habits.db'
    as JSON and passes them as context for drift and streak analysis.
    """
    st.markdown("### 🧠 AI Habit Coach")
    st.caption(
        "Reads all rows live from `kairovex_habits.db` as JSON before each reply "
        "to analyze streak patterns and detect habit drift."
    )

    chat_container = st.container(border=True)
    with chat_container:
        for msg in st.session_state["coach_messages"]:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])

    # Quick-prompt buttons immediately above the chat input for one-tap coaching.
    qp1, qp2, qp3 = st.columns(3)
    with qp1:
        if st.button(
            "🔍 Analyze my weakest habit",
            key="qp_weakest_habit",
            use_container_width=True,
        ):
            run_coach_query(
                "Analyze my weakest habit based on streak_count, skip_count, and "
                "last_completed, and give me concrete steps to turn it around."
            )
    with qp2:
        if st.button(
            "🛟 Create a 2-minute rescue plan",
            key="qp_rescue_plan",
            use_container_width=True,
        ):
            run_coach_query(
                "Create a practical 2-minute rescue plan for any habit that is "
                "drifting or has skips so I can rebuild momentum today."
            )
    with qp3:
        if st.button(
            "⚡ Plan my day at current battery",
            key="qp_plan_day",
            use_container_width=True,
        ):
            mode_label = "Low-Energy Mode" if battery < 40 else "Full-Capacity Mode"
            run_coach_query(
                f"Plan my day at my current Daily Mental Battery of {battery}% "
                f"({mode_label}). Prioritize which habits and goal levels I should "
                "tackle today."
            )

    with st.form("ai_coach_chat_form", clear_on_submit=True):
        col_input, col_send, col_clear = st.columns([6, 1.5, 1.2])
        with col_input:
            user_question = st.text_input(
                "Ask the AI Habit Coach",
                placeholder="e.g., Which habits are drifting and how should I adjust today?",
                label_visibility="collapsed",
            )
        with col_send:
            ask_submitted = st.form_submit_button(
                "Ask Coach", type="primary", use_container_width=True
            )
        with col_clear:
            clear_submitted = st.form_submit_button(
                "Clear", use_container_width=True
            )

    if clear_submitted:
        st.session_state["coach_messages"] = [
            {
                "role": "assistant",
                "content": "Chat cleared. Ask anything about your current habits!",
            }
        ]
        st.rerun()

    if ask_submitted and user_question.strip():
        run_coach_query(user_question)


def render_daily_completion_progress(habits: list[dict[str, Any]]) -> None:
    """Render a dynamic Daily Completion progress bar for habits completed today."""
    today_prefix = datetime.now().strftime("%Y-%m-%d")
    total_habits = len(habits)
    completed_today = sum(
        1
        for habit in habits
        if str(habit.get("last_completed") or "").startswith(today_prefix)
    )
    ratio = (completed_today / total_habits) if total_habits > 0 else 0.0
    percent = int(round(ratio * 100))

    st.progress(
        ratio,
        text=f"Daily Completion: {completed_today} / {total_habits} habits completed today ({percent}%)",
    )


def render_analytics_expander(habits: list[dict[str, Any]]) -> None:
    """Render a bar chart of habit streaks inside a collapsible Analytics expander."""
    with st.expander("📈 Analytics — Habit Streaks", expanded=False):
        if not habits:
            st.info("Add habits or load sample data to visualize habit streaks.")
            return

        chart_df = pd.DataFrame(
            {
                "Habit": [
                    str(h.get("habit_name") or f"Habit {h.get('id')}")
                    for h in habits
                ],
                "Streak": [int(h.get("streak_count") or 0) for h in habits],
            }
        ).set_index("Habit")

        st.bar_chart(chart_df, y="Streak", color="#10B981", use_container_width=True)
        top_habit = max(habits, key=lambda h: int(h.get("streak_count") or 0))
        st.caption(
            f"Top streak: **{top_habit.get('habit_name')}** "
            f"({int(top_habit.get('streak_count') or 0)} days)"
        )


def render_habit_tracker_tab(habits: list[dict[str, Any]], battery: int) -> None:
    """Render Tab 1: Daily progress, filters, habit cards, analytics, and AI Coach."""
    render_daily_completion_progress(habits)
    render_create_habit_form()

    if not habits:
        st.info(
            "No habits found in `kairovex_habits.db`. Use the **Add New Habit** form above "
            "or ask the **AI Habit Coach** below to create one for you."
        )
    else:
        selected_category = st.pills(
            "Filter by Category",
            options=["All", "Health", "Focus", "Learning"],
            default="All",
            selection_mode="single",
        )
        active_filter = selected_category or "All"

        if active_filter == "All":
            filtered_habits = habits
        else:
            filtered_habits = [
                h
                for h in habits
                if str(h.get("category") or "").strip().lower() == active_filter.lower()
            ]

        if not filtered_habits:
            st.info(
                f"No habits currently in **{active_filter}**. Select **All** or add a new habit."
            )
        else:
            # Display habit cards in a responsive two-column grid (stacks on mobile).
            left_col, right_col = st.columns(2, gap="medium")
            for idx, habit in enumerate(filtered_habits):
                target_col = left_col if idx % 2 == 0 else right_col
                with target_col:
                    render_habit_card(habit, battery)

    render_analytics_expander(habits)
    st.divider()
    render_ai_coach_chat(battery)


def render_admin_lock_screen() -> None:
    """Render the Admin PIN authentication form when Database Inspector is locked."""
    st.markdown("### 🔒 Database Inspector (Admin Only)")
    st.info(
        "This view exposes raw SQLite database paths, table edits, and exports. "
        "Enter the Admin PIN to unlock."
    )

    with st.form("admin_pin_form", clear_on_submit=True):
        entered_pin = st.text_input(
            "Admin PIN",
            type="password",
            placeholder="Enter Admin PIN",
        )
        submitted = st.form_submit_button("🔓 Unlock Admin View", type="primary")

    if submitted:
        if hmac.compare_digest(entered_pin, ADMIN_PIN):
            st.session_state["admin_unlocked"] = True
            st.session_state["flash_notice"] = (
                "success",
                "Database Inspector unlocked for this admin session.",
            )
            st.rerun()
        else:
            st.error("Invalid Admin PIN. Access denied.")


def render_database_inspector_tab() -> None:
    """
    Render Tab 2: Live HR Demo Database Inspector (Admin-only).

    Requires valid Admin PIN authentication stored in st.session_state before
    displaying the SQLite file path, st.data_editor, CSV export, or demo loader.
    """
    if not st.session_state.get("admin_unlocked", False):
        render_admin_lock_screen()
        return

    header_col, lock_col = st.columns([4, 1.2])
    with header_col:
        st.markdown("### 🗄️ Live SQLite Database Inspector")
    with lock_col:
        if st.button("🔒 Lock Admin View", use_container_width=True):
            st.session_state["admin_unlocked"] = False
            st.session_state["flash_notice"] = (
                "info",
                "Database Inspector locked.",
            )
            st.rerun()

    db_path = database.get_db_path()
    st.markdown("**SQLite Database File Path on Disk:**")
    st.code(db_path, language=None)

    df = database.get_habits_dataframe()

    # Action toolbar for instant demoing and CSV export.
    c1, c2, c3 = st.columns([1.4, 1.4, 1.4])
    with c1:
        save_clicked = st.button(
            "💾 Save Changes to SQLite",
            type="primary",
            use_container_width=True,
        )
    with c2:
        csv_bytes = df.to_csv(index=False).encode("utf-8")
        st.download_button(
            label="⬇️ Download Database (.csv)",
            data=csv_bytes,
            file_name="kairovex_habits.csv",
            mime="text/csv",
            use_container_width=True,
        )
    with c3:
        if st.button("🌱 Load 4 Sample Habits", use_container_width=True):
            count = database.load_sample_habits()
            st.session_state["flash_notice"] = (
                "success",
                f"Loaded {count} sample habits into kairovex_habits.db.",
            )
            st.rerun()

    st.caption(
        "Edit any cell directly below (such as `streak_count`, `skip_count`, or `habit_name`) "
        "and click **Save Changes to SQLite** to update `kairovex_habits.db` immediately."
    )

    edited_df = st.data_editor(
        df,
        key="habits_data_editor",
        use_container_width=True,
        num_rows="dynamic",
        hide_index=True,
        disabled=["id"],
        column_config={
            "id": st.column_config.NumberColumn("id", format="%d"),
            "habit_name": st.column_config.TextColumn("habit_name", required=False),
            "full_goal": st.column_config.TextColumn("full_goal"),
            "low_energy_goal": st.column_config.TextColumn("low_energy_goal"),
            "category": st.column_config.TextColumn("category"),
            "streak_count": st.column_config.NumberColumn(
                "streak_count", min_value=0, step=1, format="%d"
            ),
            "skip_count": st.column_config.NumberColumn(
                "skip_count", min_value=0, step=1, format="%d"
            ),
            "ai_micro_habit": st.column_config.TextColumn("ai_micro_habit"),
            "last_completed": st.column_config.TextColumn("last_completed"),
        },
    )

    if save_clicked:
        database.sync_dataframe_to_db(pd.DataFrame(edited_df))
        st.session_state["flash_notice"] = (
            "success",
            "All table edits saved directly to kairovex_habits.db.",
        )
        st.rerun()


def main() -> None:
    """Application entry point assembling sidebar, tabs, and live database state."""
    configure_page()
    inject_custom_css()

    st.markdown(
        f"""
        <div class="kv-header">
            <div class="kv-brand-row">
                {get_logo_svg(50)}
                <div>
                    <h1 class="kv-title">KairoVex</h1>
                    <div class="kv-subtitle">
                        Adaptive Habit Tracker • Mental-Battery Aware • Gemini Streak-Rescue
                    </div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    flush_ui_feedback()

    habits = database.get_all_habits()
    battery = render_sidebar(habits)

    tab_tracker, tab_inspector = st.tabs(
        ["Habit Tracker", "Database Inspector"]
    )

    with tab_tracker:
        render_habit_tracker_tab(habits, battery)

    with tab_inspector:
        render_database_inspector_tab()


if __name__ == "__main__":
    main()
