from datetime import date, time

from flask import Blueprint, redirect, render_template, url_for
from flask_login import current_user, login_required

bp = Blueprint("dashboard", __name__)


# DOČASNÉ: ukážkové údaje, kým nemáme databázu a prihlásenie.
# Tvar údajov kopíruje stĺpce z models.py, aby sa neskôr dali
# jednoducho nahradiť skutočnými záznamami z databázy.
SAMPLE_LESSONS = [
    {"subject": "Mathematics", "color": "#1C7ED6", "start_time": time(8, 0), "end_time": time(8, 45), "room": "B12", "teacher": "JK"},
    {"subject": "Slovak Language", "color": "#E8590C", "start_time": time(8, 55), "end_time": time(9, 40), "room": "A04", "teacher": "MH"},
    {"subject": "Biology", "color": "#2F9E44", "start_time": time(10, 0), "end_time": time(10, 45), "room": "LAB2", "teacher": "PV"},
    {"subject": "English", "color": "#AE3EC9", "start_time": time(10, 55), "end_time": time(11, 40), "room": "C21", "teacher": "DS"},
    {"subject": "Computer Science", "color": "#0CA678", "start_time": time(11, 50), "end_time": time(12, 35), "room": "PC1", "teacher": "RT"},
]

SAMPLE_TASKS = [
    {"title": "Worksheet: limits, ex. 4–12", "subject": "Mathematics", "color": "#1C7ED6", "due_date": date(2026, 11, 22)},
    {"title": "Revise for the test", "subject": "Mathematics", "color": "#1C7ED6", "due_date": date(2026, 11, 26)},
    {"title": "Essay: Romanticism", "subject": "Slovak Language", "color": "#E8590C", "due_date": date(2026, 11, 27)},
    {"title": "Draw the ER diagram", "subject": "Computer Science", "color": "#0CA678", "due_date": date(2026, 11, 30)},
]

SAMPLE_EVENTS = [
    {"title": "Maths test – derivatives", "start": date(2026, 11, 26), "detail": "Mathematics · 8:00"},
    {"title": "Open day at school", "start": date(2026, 11, 28), "detail": "School event"},
    {"title": "Thesis checkpoint 1", "start": date(2026, 12, 4), "detail": "5 pages written"},
]

SAMPLE_GRADES = [
    {"subject": "Mathematics", "color": "#1C7ED6", "average": 2.0},
    {"subject": "Slovak Language", "color": "#E8590C", "average": 3.5},
    {"subject": "Biology", "color": "#2F9E44", "average": 1.3},
    {"subject": "English", "color": "#AE3EC9", "average": 4.0},
]

SAMPLE_NOTIFICATIONS = [
    {"title": "Overdue task", "text": "Maths worksheet was due on Sunday.", "overdue": True},
    {"title": "Reminder", "text": "Maths test in 2 days.", "overdue": False},
]


@bp.route("/")
@login_required
def index():
    # bez rozvrhu sa na dashboard nedostane - najprv musí prejsť importom z EduPage (F26)
    if not any(subject.timetable_entries for subject in current_user.subjects):
        return redirect(url_for("subjects.timetable_import"))

    # DOČASNÉ: pevný dátum, aby ukážkové údaje vždy dávali zmysel
    today = date(2026, 11, 24)

    # úloha je po termíne, ak jej termín už bol pred dneškom
    for task in SAMPLE_TASKS:
        task["days_late"] = (today - task["due_date"]).days

    overdue_count = sum(1 for t in SAMPLE_TASKS if t["days_late"] > 0)

    return render_template(
        "dashboard/index.html",
        today=today,
        nick=current_user.nick,
        lessons=SAMPLE_LESSONS,
        tasks=SAMPLE_TASKS[:5],
        events=SAMPLE_EVENTS[:5],
        grades=SAMPLE_GRADES[:5],
        notifications=SAMPLE_NOTIFICATIONS,
        overdue_count=overdue_count,
    )
