"""Skúšobný skript: prihlási sa do EduPage cez neoficiálnu knižnicu edupage-api a vypíše, čo z nej vieme dostať.

Do databázy nič neukladá a nič neposiela, iba číta. Slúži na rozhodnutie, či sa oplatí
stavať známky, domáce úlohy a správy na EduPage API (issue #64), alebo ich robiť ručne.

Spustenie (z koreňa repozitára, so zapnutým .venv):
    pip install edupage-api
    python scripts/try_edupage_api.py

Meno, heslo a prefix školy sa zadávajú pri spustení. Nikde sa neukladajú
a heslo sa pri písaní ani nezobrazuje (getpass).
"""

import sys
from collections import Counter
from datetime import date, datetime, timedelta
from getpass import getpass

from edupage_api import Edupage
from edupage_api.exceptions import BadCredentialsException

LINE = "-" * 60


def name_of(person):
    """Autor/príjemca môže byť objekt (EduAccount) alebo iba text."""
    return getattr(person, "name", None) or str(person)


def short(text, length=80):
    """Skráti dlhý text na jeden riadok."""
    text = " ".join(str(text or "").split())
    return text if len(text) <= length else text[:length - 1] + "…"


def kind_of(event):
    """Typ udalosti (napr. "sprava", "homework"). Knižnica dá None, ak typ nepozná."""
    return event.event_type.value if event.event_type else "neznámy"


def fmt_time(value, pattern):
    """Bezpečne naformátuje čas/dátum; ak chýba, vráti "?"."""
    return value.strftime(pattern) if value else "?"


def section(title):
    print(f"\n{LINE}\n{title}\n{LINE}")


def show_grades(edupage):
    section("1. ZNÁMKY")
    grades = edupage.get_grades()
    print(f"Počet známok: {len(grades)}")
    # najnovšie navrchu
    for g in sorted(grades, key=lambda g: g.date, reverse=True)[:8]:
        print(f"  {g.date:%d.%m.%Y}  {short(g.subject_name, 20):20}  {str(g.grade_n):>5}  "
              f"váha {g.importance}  {short(g.title, 35)}")


def show_timeline(edupage):
    section("2. UDALOSTI Z ČASOVEJ OSI (správy, úlohy, testy, známky...)")
    events = edupage.get_notifications()
    print(f"Počet udalostí: {len(events)}")
    print("Pozor: niektoré typy knižnica nepozná, tie sú ako 'neznámy'.")

    # koľko je ktorého typu (sprava, homework, znamka, bexam...)
    counts = Counter(kind_of(e) for e in events)
    for kind, count in counts.most_common():
        print(f"  {kind:25} {count}")

    messages = [e for e in events if kind_of(e) in ("sprava", "news")]
    print("\nPosledné správy:")
    for e in sorted(messages, key=lambda e: e.timestamp or datetime.min, reverse=True)[:5]:
        print(f"  {fmt_time(e.timestamp, '%d.%m. %H:%M')}  od: {short(name_of(e.author), 20):20}  {short(e.text, 50)}")

    # pri domácich úlohách nás zaujíma hlavne, či vieme zistiť "odovzdané / neodovzdané"
    homework = [e for e in events if kind_of(e) in ("homework", "etesthw")]
    print("\nDomáce úlohy (is_done = či je označená ako hotová):")
    for e in sorted(homework, key=lambda e: e.timestamp or datetime.min, reverse=True)[:8]:
        due = fmt_time(e.event_time, "%d.%m.")
        print(f"  termín {due:7} hotová: {str(e.is_done):5}  {short(e.text, 50)}")

    exams = [e for e in events if kind_of(e) in ("bexam", "sexam", "oexam", "rexam", "pexam", "testing")]
    print("\nTesty a skúšky:")
    for e in sorted(exams, key=lambda e: e.event_time or e.timestamp or datetime.min, reverse=True)[:5]:
        print(f"  {fmt_time(e.event_time or e.timestamp, '%d.%m.%Y')}  {kind_of(e):12}  {short(e.text, 45)}")


def show_timetable(edupage):
    section("3. ROZVRH NA NAJBLIŽŠÍ ŠKOLSKÝ DEŇ")
    day = date.today() + timedelta(days=1)
    while day.weekday() >= 5:  # preskočíme sobotu a nedeľu
        day += timedelta(days=1)
    timetable = edupage.get_my_timetable(day)
    if not timetable:
        print("Rozvrh sa nepodarilo načítať.")
        return
    print(f"Deň: {day:%A %d.%m.%Y}")
    for lesson in timetable.lessons:
        subject = lesson.subject.name if lesson.subject else "?"
        room = ", ".join(c.name for c in lesson.classrooms or [])
        state = " (ZRUŠENÁ)" if lesson.is_cancelled else ""
        print(f"  {lesson.period!s:>4}. {fmt_time(lesson.start_time, '%H:%M'):5}  {short(subject, 30):30} {room}{state}")


def main():
    print("Prihlásenie do EduPage (nič sa neukladá).")
    subdomain = input("Prefix školy (napr. 'spsezoska' z spsezoska.edupage.org): ").strip()
    username = input("Prihlasovacie meno: ").strip()
    password = getpass("Heslo (pri písaní sa nezobrazuje): ")

    edupage = Edupage()
    try:
        second_factor = edupage.login(username, password, subdomain)
    except BadCredentialsException:
        sys.exit("Zlé meno alebo heslo.")
    except Exception as error:
        sys.exit(f"Prihlásenie zlyhalo: {type(error).__name__}")
    if second_factor is not None:
        sys.exit("Účet vyžaduje dvojfaktorové overenie. To tento pokus zatiaľ nepodporuje.")
    print("Prihlásenie OK.")

    # každú časť skúsime zvlášť: keď jedna spadne, ostatné aj tak uvidíme
    for step in (show_grades, show_timeline, show_timetable):
        try:
            step(edupage)
        except Exception as error:
            print(f"  !! Táto časť zlyhala: {type(error).__name__}: {short(error, 100)}")

    edupage.logout()
    print(f"\n{LINE}\nHotovo. Výstup mi môžeš poslať, ale najprv z neho vymaž mená a citlivé veci.")


if __name__ == "__main__":
    main()
