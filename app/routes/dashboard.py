from datetime import date, datetime, time, timedelta

from flask import Blueprint, redirect, render_template, url_for
from flask_login import current_user, login_required

from app.models import Event, Subject, Task, TimetableEntry

bp = Blueprint("dashboard", __name__)

# koľko riadkov najviac ukážeme v sekcii "Coming up"
AGENDA_LIMIT = 8


def day_label(day, today):
    """Nadpis skupiny v sekcii "Coming up": Today / Tomorrow / Wednesday 09 Dec."""
    if day == today:
        return "Today"
    if day == today + timedelta(days=1):
        return "Tomorrow"
    return day.strftime("%A %d %b")


def build_agenda(user, today):
    """Úlohy a udalosti spolu v jednom zozname, zoskupené podľa dňa.

    Vracia zoznam dvojíc (nadpis dňa, položky), napr. [("Today", [...]), ("Tomorrow", [...])].
    """
    # nehotové úlohy od dnes ďalej (tie po termíne sú v "Updates" a v čísle hore, aby sa neopakovali)
    tasks = (Task.query.join(Subject)
             .filter(Subject.user_id == user.id, Task.done.is_(False), Task.due_date >= today)
             .order_by(Task.due_date)
             .limit(AGENDA_LIMIT)
             .all())
    # udalosti od dnes ďalej
    events = (Event.query
              .filter(Event.user_id == user.id, Event.start >= datetime.combine(today, time.min))
              .order_by(Event.start)
              .limit(AGENDA_LIMIT)
              .all())

    # oboje prevedieme na rovnaký tvar, aby sa dali zoradiť spolu
    items = [{
        "task_id": task.id,  # podľa neho sa dá úloha odškrtnúť alebo otvoriť
        "day": task.due_date,
        "title": task.title,
        "detail": task.subject.name,
        "color": task.subject.color,
        "tag": task.type if task.type != "homework" else None,  # pri bežnej úlohe štítok netreba
    } for task in tasks]
    items += [{
        "task_id": None,
        "day": event.start.date(),
        "title": event.title,
        "detail": "All day" if event.all_day else event.start.strftime("%H:%M"),
        "color": event.subject.color if event.subject else None,
        "tag": "event",
    } for event in events]

    items.sort(key=lambda item: item["day"])
    items = items[:AGENDA_LIMIT]

    # zoskupenie podľa nadpisu dňa (zoznam je už zoradený, takže stačí sledovať zmenu nadpisu)
    groups = []
    for item in items:
        label = day_label(item["day"], today)
        if not groups or groups[-1][0] != label:
            groups.append((label, []))
        groups[-1][1].append(item)
    return groups


@bp.route("/")
@login_required
def index():
    # bez rozvrhu sa na dashboard nedostane - najprv musí prejsť importom z EduPage (F26)
    if not any(subject.timetable_entries for subject in current_user.subjects):
        return redirect(url_for("subjects.timetable_import"))

    today = date.today()
    now = datetime.now()

    # cez víkend ukážeme rozvrh na pondelok (sobota = 5, nedeľa = 6)
    lessons_day = today
    if today.weekday() >= 5:
        lessons_day = today + timedelta(days=7 - today.weekday())

    lessons = (TimetableEntry.query
               .join(Subject)
               .filter(Subject.user_id == current_user.id,
                       TimetableEntry.weekday == lessons_day.weekday())
               .order_by(TimetableEntry.start_time)
               .all())

    # ktorá hodina práve beží a ktorá je ďalšia (v iný deň je "ďalšia" prvá hodina toho dňa)
    current_lesson = next_lesson = None
    minutes_to_next = None
    if lessons_day == today:
        for lesson in lessons:
            if lesson.start_time <= now.time() < lesson.end_time:
                current_lesson = lesson
            elif lesson.start_time > now.time() and next_lesson is None:
                next_lesson = lesson
        if next_lesson:
            minutes_to_next = int((datetime.combine(today, next_lesson.start_time) - now).total_seconds() // 60)
    elif lessons:
        next_lesson = lessons[0]

    # čísla do horného pruhu
    week_end = today + timedelta(days=7)
    open_tasks = (Task.query.join(Subject)
                  .filter(Subject.user_id == current_user.id, Task.done.is_(False)))
    stats = {
        "overdue": open_tasks.filter(Task.due_date < today).count(),
        "due_week": open_tasks.filter(Task.due_date >= today, Task.due_date < week_end).count(),
        "events_week": Event.query.filter(Event.user_id == current_user.id,
                                          Event.start >= datetime.combine(today, time.min),
                                          Event.start < datetime.combine(week_end, time.min)).count(),
    }

    return render_template(
        "dashboard/index.html",
        today=today,
        now=now.time(),
        lessons=lessons,
        lessons_day=lessons_day,
        current_lesson=current_lesson,
        next_lesson=next_lesson,
        minutes_to_next=minutes_to_next,
        agenda=build_agenda(current_user, today),
        stats=stats,
        # upozornenia (notifications) sem netreba posielať, do každej stránky ich pridáva create_app()
    )
