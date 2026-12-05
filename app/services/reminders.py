"""Upozornenia pre používateľa (F19, F20) - zobrazujú sa na dashboarde v sekcii "Updates" a pod zvončekom.

Nič sa neukladá do databázy: zoznam sa vypočíta pri každom načítaní stránky
z úloh a udalostí, ktoré už v databáze sú.
"""

from datetime import datetime, time, timedelta, timezone

from app.models import Event, Subject, Task

# o školskej akcii upozorníme, ak je o toľkoto dní alebo skôr
EVENT_REMINDER_DAYS = 3

# zadanie z EduPage považujeme za "nové" toľko dní od importu
NEW_TASK_DAYS = 7

TYPE_LABELS = {"homework": "Homework", "test": "Test", "project": "Project", "other": "Task"}


def due_text(days_left):
    """Čitateľný text, kedy je termín: "today", "tomorrow", "in 3 days"."""
    if days_left == 0:
        return "today"
    if days_left == 1:
        return "tomorrow"
    return f"in {days_left} days"


def build_notifications(user, today):
    """Vráti zoznam upozornení, najdôležitejšie (po termíne) sú prvé.

    Každé upozornenie je slovník:
        kind     overdue / reminder / new   (podľa neho sa vyberie farba)
        title    krátky nadpis
        text     jedna veta s detailom
        date     ku ktorému dňu sa viaže (na zoradenie)
        overdue  True pri úlohe po termíne (base.html ju zafarbí na červeno)
    """
    overdue, reminders, new = [], [], []

    # iba nehotové úlohy prihláseného používateľa (cez predmet, lebo úloha nemá user_id - F03)
    tasks = (Task.query.join(Subject)
             .filter(Subject.user_id == user.id, Task.done.is_(False))
             .all())

    # created_at je uložený v UTC bez časového pásma, preto porovnávame s UTC časom
    new_since = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=NEW_TASK_DAYS)

    for task in tasks:
        days_left = (task.due_date - today).days
        label = TYPE_LABELS.get(task.type, "Task")

        if days_left < 0:  # F20: po termíne
            days = -days_left
            overdue.append({
                "kind": "overdue", "title": f"{label} overdue",
                "text": f"{task.title} ({task.subject.name}) was due {days} day{'s' if days > 1 else ''} ago.",
                "date": task.due_date, "overdue": True,
            })
        elif days_left <= task.reminder_days:  # F19: blíži sa termín (počet dní si nastaví používateľ, R24)
            reminders.append({
                "kind": "reminder", "title": f"{label} {due_text(days_left)}",
                "text": f"{task.title} ({task.subject.name})",
                "date": task.due_date, "overdue": False,
            })
        elif task.edupage_uid and task.created_at and task.created_at >= new_since:
            # nové zadanie z EduPage, ktoré ešte nie je blízko termínu
            new.append({
                "kind": "new", "title": "New assignment from EduPage",
                "text": f"{task.title} ({task.subject.name}), due {task.due_date.strftime('%d %b')}",
                "date": task.due_date, "overdue": False,
            })

    # školské akcie v najbližších dňoch
    soon = datetime.combine(today + timedelta(days=EVENT_REMINDER_DAYS + 1), time.min)
    events = (Event.query
              .filter(Event.user_id == user.id,
                      Event.start >= datetime.combine(today, time.min),
                      Event.start < soon)
              .all())
    for event in events:
        reminders.append({
            "kind": "reminder", "title": f"Event {due_text((event.start.date() - today).days)}",
            "text": event.title,
            "date": event.start.date(), "overdue": False,
        })

    # v každej skupine zoradíme podľa dátumu (najbližší / najstarší prvý)
    for group in (overdue, reminders, new):
        group.sort(key=lambda n: n["date"])
    return overdue + reminders + new
