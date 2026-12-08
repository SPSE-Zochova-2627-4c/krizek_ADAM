"""Import rozvrhu z EduPage (F25, F26, F27, F28).

EduPage vie pre každého študenta vyrobiť odkaz na kalendár vo formáte iCalendar (.ics).
Tento súbor ho stiahne, roztriedi udalosti a uloží ich do databázy:

    hodiny a krúžky   -> subjects + timetable_entries   (týždenný rozvrh)
    zadania učiteľov  -> tasks                         (F28)
    školské akcie     -> events                        (F27)

Pravidlá, podľa ktorých sa udalosti triedia, sú popísané v DOKUMENTACIA/05databaza/edupage-ics.md.

Súbor je rozdelený na 3 kroky, aby sa dal každý pochopiť (a otestovať) samostatne:
    1. download_ics()   stiahne súbor z internetu
    2. parse_ics()      prečíta súbor a vráti obyčajné Python zoznamy (ešte bez databázy)
    3. save_import()    uloží výsledok do databázy pre konkrétneho používateľa
Funkcia import_from_edupage() ich spustí za sebou, tú volá route v routes/subjects.py.
"""

import re
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import requests
from icalendar import Calendar

from app import db
from app.models import Event, Subject, Task, TimetableEntry

# EduPage posiela časy v UTC, my chceme slovenský čas (aj so zimným/letným časom)
LOCAL_TZ = ZoneInfo("Europe/Bratislava")

# číslo hodiny je v UID za posledným podčiarkovníkom, napr. "2026-10-06:e0807c53_3@skola.edupage.org" = 3. hodina
LESSON_NUMBER_RE = re.compile(r"_(\d+)@")

# hodina sa dostane do rozvrhu, až keď sa v danom čase opakuje aspoň toľkokrát
# (jednorazová hodina navyše teda nevytvorí trvalý záznam v rozvrhu)
MIN_OCCURRENCES = 2

# najväčší povolený súbor (bežný export má okolo 130 kB), aby sa import nedal zneužiť na sťahovanie obrovských súborov
MAX_FILE_SIZE = 5 * 1024 * 1024

# pevná paleta navzájom odlišných farieb pre predmety; používateľ si ich neskôr môže zmeniť (F06)
SUBJECT_COLORS = [
    "#1C7ED6", "#E8590C", "#2F9E44", "#AE3EC9", "#0CA678", "#F59F00",
    "#E03131", "#3B5BDB", "#D6336C", "#66A80F", "#1098AD", "#9C36B5",
    "#F76707", "#5C7CFA", "#74B816", "#C2255C",
]


class EdupageImportError(Exception):
    """Chyba, ktorú vieme používateľovi zrozumiteľne vysvetliť (text je v angličtine, lebo ide do UI)."""


# ---------------------------------------------------------------------------
# 1. Stiahnutie súboru
# ---------------------------------------------------------------------------

def normalize_url(url):
    """Skontroluje odkaz a vráti ho v tvare https://...

    Povolíme iba adresy *.edupage.org, inak by sa cez náš server dalo sťahovať
    čokoľvek z internetu (pozri bezpecnost.md, F25).
    """
    url = (url or "").strip()
    # webcal:// je len iný názov pre https://, knižnica requests pozná iba https
    if url.lower().startswith("webcal://"):
        url = "https://" + url[len("webcal://"):]

    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or not host.endswith(".edupage.org"):
        raise EdupageImportError("This is not an EduPage calendar link. It should start with webcal:// or https:// and contain edupage.org.")
    return url


def download_ics(url):
    """Stiahne .ics súbor a vráti jeho obsah ako bytes.

    Odkaz nikdy nevypisujeme do chybových hlášok ani logov - obsahuje tajné heslo (N11).
    """
    try:
        # stream=True: sťahujeme po kúskoch, aby sme vedeli skončiť, ak je súbor príliš veľký
        with requests.get(url, timeout=20, stream=True) as response:
            response.raise_for_status()
            content = b""
            for chunk in response.iter_content(chunk_size=64 * 1024):
                content += chunk
                if len(content) > MAX_FILE_SIZE:
                    raise EdupageImportError("The calendar file is too large.")
    except requests.Timeout:
        raise EdupageImportError("EduPage did not respond in time. Please try again later.")
    except requests.RequestException:
        raise EdupageImportError("The calendar could not be downloaded. Check that you copied the whole link.")
    return content


# ---------------------------------------------------------------------------
# 2. Čítanie súboru (bez databázy)
# ---------------------------------------------------------------------------

def to_local(value):
    """Prevedie čas z UTC na miestny čas a odstráni z neho časové pásmo.

    SQLite časové pásma neukladá, preto v databáze držíme všetko v miestnom čase.
    Celodenné udalosti (iba dátum, bez času) nechá tak.
    """
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            value = value.astimezone(LOCAL_TZ)
        return value.replace(tzinfo=None)
    return value


def is_all_day(start, end):
    """Celodenná udalosť = iba dátum, alebo od polnoci do polnoci miestneho času."""
    if not isinstance(start, datetime):
        return True
    return start.time() == time(0, 0) and end is not None and (end - start).total_seconds() % 86400 == 0


def split_lines(text):
    """Rozdelí text na neprázdne riadky bez medzier na krajoch."""
    return [line.strip() for line in str(text or "").splitlines() if line.strip()]


def classify(summary, description, uid):
    """Zatriedi jednu udalosť podľa pravidiel z edupage-ics.md."""
    if description.startswith("Predmet:"):
        return "assignment"  # zadanie od učiteľa -> tasks (F28)
    if summary.startswith("Krúžok"):
        return "club"  # krúžok -> rozvrh ako samostatný predmet (R26)
    if LESSON_NUMBER_RE.search(uid):
        if "->" in summary or "->" in description:
            return "substitution"  # suplovanie, do rozvrhu ho nedávame
        return "lesson"
    return "school_event"  # všetko ostatné -> events (F27)


def most_common(values):
    """Vráti hodnotu, ktorá sa v zozname vyskytuje najčastejšie (prázdne hodnoty ignoruje)."""
    counter = Counter(v for v in values if v)
    return counter.most_common(1)[0][0] if counter else None


def parse_ics(content):
    """Prečíta obsah .ics súboru a vráti slovník so zoznamami:

        lessons      týždenný rozvrh (každý prvok = jedna hodina v týždni)
        tasks        zadania od učiteľov
        events       školské akcie
        subject_names  skratka predmetu -> celý názov (EduPage ho píše pri zadaniach)

    Nič sa tu neukladá, vracajú sa iba obyčajné slovníky.
    """
    try:
        calendar = Calendar.from_ical(content)
    except Exception:
        raise EdupageImportError("The downloaded file is not a valid calendar.")

    # sem si odkladáme každý výskyt hodiny podľa "políčka" v rozvrhu:
    # kľúč = (deň v týždni, číslo hodiny alebo čas začiatku), hodnota = zoznam výskytov
    slots = defaultdict(list)
    tasks = []
    events = []
    subject_names = {}

    for item in calendar.walk("VEVENT"):
        summary = str(item.get("SUMMARY", "")).strip()
        description = str(item.get("DESCRIPTION", "")).strip()
        uid = str(item.get("UID", "")).strip()
        if "DTSTART" not in item:
            continue
        start = to_local(item.decoded("DTSTART"))
        end = to_local(item.decoded("DTEND")) if "DTEND" in item else None
        all_day = is_all_day(start, end)
        kind = classify(summary, description, uid)

        if kind == "lesson" or kind == "club":
            if all_day:
                continue  # hodina musí mať čas; celodenné "hodiny" by v rozvrhu nedávali zmysel
            lines = split_lines(description)
            match = LESSON_NUMBER_RE.search(uid)
            number = int(match.group(1)) if match else None  # krúžok po vyučovaní (napr. "_17-30") číslo nemá

            if kind == "lesson":
                # SUMMARY = skratka predmetu (MAT), DESCRIPTION = "IV.C\nXy" (trieda, učiteľ)
                code = summary
                name = summary
                teacher = lines[-1] if len(lines) > 1 else None
            else:
                # krúžok: SUMMARY je iba "Krúžok", názov je v 1. riadku DESCRIPTION, učiteľ v 2.
                code = None
                name = lines[0] if lines else "Club"
                teacher = lines[1] if len(lines) > 1 else None

            # políčko v rozvrhu = deň + číslo hodiny (krúžok bez čísla podľa času začiatku);
            # pri krúžkoch pridáme aj názov, lebo dva krúžky môžu byť v rovnakom čase a chceme oba
            slot_key = (start.weekday(), number if number is not None else start.strftime("%H:%M"),
                        name if kind == "club" else "")
            slots[slot_key].append({
                "short_name": code,
                "name": name,
                "lesson_number": number,
                "start_time": start.time(),
                "end_time": end.time() if end else start.time(),
                # LOCATION môže byť prázdne alebo "210 , 211" (viac učební)
                "room": str(item.get("LOCATION", "")).strip() or None,
                "teacher": teacher,
            })

        elif kind == "assignment":
            # DESCRIPTION = "Predmet: UMIcv\nTriedy: IV.C 1. Skupina\nUčitelia: HO\n: Umelá inteligencia cvičenia"
            lines = split_lines(description)
            code = lines[0][len("Predmet:"):].strip()
            for line in lines:
                if line.startswith(":"):
                    subject_names[code] = line[1:].strip()  # celý názov predmetu
            due = start if not isinstance(start, datetime) else start.date()
            tasks.append({"subject_code": code, "title": summary or "Assignment", "due_date": due, "edupage_uid": uid})

        elif kind == "school_event":
            # celodenná akcia: uložíme ju od polnoci do polnoci
            if not isinstance(start, datetime):
                start = datetime.combine(start, time(0, 0))
                end = datetime.combine(end, time(0, 0)) if end else start + timedelta(days=1)
            events.append({
                "title": summary or "School event",
                "description": description or None,
                "start": start,
                "end": end,
                "all_day": all_day,
                "edupage_uid": uid,
            })
        # suplovania ("substitution") zámerne preskakujeme

    # z výskytov poskladáme týždenný rozvrh: v každom políčku vyhrá predmet, ktorý tam bol najčastejšie
    lessons = []
    # zoradíme podľa dňa a hodiny (čísla hodín aj časy prevedieme na text rovnakej dĺžky, aby sa dali porovnať)
    for (weekday, _, _), occurrences in sorted(slots.items(), key=lambda kv: (kv[0][0], str(kv[0][1]).zfill(5), kv[0][2])):
        winner = most_common(o["name"] for o in occurrences)
        same_subject = [o for o in occurrences if o["name"] == winner]
        if len(same_subject) < MIN_OCCURRENCES:
            continue
        first = same_subject[0]
        lessons.append({
            "short_name": first["short_name"],
            "name": winner,
            "weekday": weekday,
            "lesson_number": first["lesson_number"],
            # čas, učebňu a učiteľa berieme tiež najčastejšie (napr. keď sa raz učilo v inej učebni)
            "start_time": most_common(o["start_time"] for o in same_subject),
            "end_time": most_common(o["end_time"] for o in same_subject),
            "room": most_common(o["room"] for o in same_subject),
            "teacher": most_common(o["teacher"] for o in same_subject),
        })

    if not lessons:
        raise EdupageImportError("No lessons were found in this calendar. Is it the timetable export from EduPage?")

    return {"lessons": lessons, "tasks": tasks, "events": events, "subject_names": subject_names}


# ---------------------------------------------------------------------------
# 3. Uloženie do databázy
# ---------------------------------------------------------------------------

def next_color(used_colors):
    """Vráti prvú farbu z palety, ktorú používateľ ešte nemá (keď sú všetky použité, začne odznova)."""
    for color in SUBJECT_COLORS:
        if color not in used_colors:
            return color
    return SUBJECT_COLORS[len(used_colors) % len(SUBJECT_COLORS)]


def get_or_create_subject(user, short_name, name, cache):
    """Nájde predmet používateľa (podľa skratky, krúžok podľa názvu) alebo vytvorí nový.

    cache = slovník už nájdených predmetov, aby sme sa databázy nepýtali stále dookola.
    Vracia (predmet, True ak bol práve vytvorený).
    """
    key = short_name or name
    if key in cache:
        return cache[key], False

    query = Subject.query.filter_by(user_id=user.id)
    subject = query.filter_by(short_name=short_name).first() if short_name else query.filter_by(name=name).first()
    created = False
    if subject is None:
        used = {s.color for s in user.subjects}
        subject = Subject(user=user, name=name, short_name=short_name, color=next_color(used))
        db.session.add(subject)
        db.session.flush()  # predmet dostane id hneď, ešte pred commit
        created = True
    cache[key] = subject
    return subject, created


def save_import(user, data):
    """Uloží výsledok z parse_ics() do databázy a vráti súhrn (koľko čoho pribudlo).

    Opakovaný import (user-flows.md, tok 8):
      - rozvrh sa celý nahradí novým,
      - predmety sa nemažú (môžu mať zadania a známky), iba pribudnú nové,
      - zadania a akcie sa podľa edupage_uid nájdu a aktualizujú, takže nevzniknú duplicity (F27, F28).
    """
    cache = {}
    stats = {"subjects": 0, "lessons": 0, "tasks": 0, "events": 0}

    # starý rozvrh zmažeme (predmety, zadania a známky ostávajú)
    subject_ids = [s.id for s in user.subjects]
    if subject_ids:
        TimetableEntry.query.filter(TimetableEntry.subject_id.in_(subject_ids)).delete(synchronize_session=False)

    for lesson in data["lessons"]:
        subject, created = get_or_create_subject(user, lesson["short_name"], lesson["name"], cache)
        stats["subjects"] += created
        db.session.add(TimetableEntry(
            subject=subject,
            weekday=lesson["weekday"],
            lesson_number=lesson["lesson_number"],
            start_time=lesson["start_time"],
            end_time=lesson["end_time"],
            room=lesson["room"],
            teacher=lesson["teacher"],
        ))
        stats["lessons"] += 1

    for task_data in data["tasks"]:
        code = task_data["subject_code"]
        subject, created = get_or_create_subject(user, code, code, cache)
        stats["subjects"] += created
        task = (Task.query.join(Subject)
                .filter(Subject.user_id == user.id, Task.edupage_uid == task_data["edupage_uid"])
                .first())
        if task is None:
            # EduPage nepovie, či je úloha odovzdaná. Úlohu, ktorej termín už uplynul,
            # preto pri prvom importe rovno označíme ako hotovú - inak by všetky staré
            # zadania svietili na dashboarde ako "overdue".
            # "done" ani "reminder_days" pri opakovanom importe nemeníme - to si nastavil používateľ
            task = Task(subject=subject, type="homework", edupage_uid=task_data["edupage_uid"],
                        done=task_data["due_date"] < date.today())
            db.session.add(task)
            stats["tasks"] += 1
        task.title = task_data["title"][:200]
        task.due_date = task_data["due_date"]

    for event_data in data["events"]:
        event = Event.query.filter_by(user_id=user.id, edupage_uid=event_data["edupage_uid"]).first()
        if event is None:
            event = Event(user=user, edupage_uid=event_data["edupage_uid"])
            db.session.add(event)
            stats["events"] += 1
        event.title = event_data["title"][:200]
        event.description = event_data["description"]
        event.start = event_data["start"]
        event.end = event_data["end"]
        event.all_day = event_data["all_day"]

    # EduPage pri zadaniach prezradí celý názov predmetu ("UMIcv" -> "Umelá inteligencia cvičenia");
    # použijeme ho, iba ak sa predmet stále volá ako skratka (teda si ho používateľ ešte nepremenoval)
    taken_names = {s.name for s in user.subjects}
    for subject in user.subjects:
        full_name = data["subject_names"].get(subject.short_name)
        if full_name and subject.name == subject.short_name and full_name not in taken_names:
            subject.name = full_name[:100]
            taken_names.add(full_name)

    return stats


def import_from_edupage(user, url):
    """Celý import: skontroluje odkaz, stiahne súbor, prečíta ho a uloží. Vracia súhrn pre používateľa.

    Pri chybe vyhodí EdupageImportError a v databáze sa nič nezmení.
    """
    url = normalize_url(url)
    data = parse_ics(download_ics(url))
    try:
        stats = save_import(user, data)
        user.edupage_ics_url = url  # uložíme ho kvôli neskoršiemu opakovanému importu (citlivý údaj, N11)
        db.session.commit()
    except Exception:
        db.session.rollback()  # keď sa niečo pokazí uprostred, neuloží sa nič (žiadny polovičný rozvrh)
        raise
    return stats
