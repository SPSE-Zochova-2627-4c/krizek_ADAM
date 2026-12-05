from flask import Blueprint, abort, flash, redirect, render_template, url_for
from flask_login import current_user, login_required

from app import db
from app.forms import ClassForm, SubjectForm, TimetableImportForm
from app.models import Subject, TimetableEntry
from app.services.edupage import SUBJECT_COLORS, EdupageImportError, import_from_edupage

# modul "subjects": trieda, predmety a rozvrh (pozri url-zoznam.md)
bp = Blueprint("subjects", __name__)

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]


def get_own_subject(subject_id):
    """Predmet prihláseného používateľa, inak chyba 404 (F03)."""
    subject = Subject.query.filter_by(id=subject_id, user_id=current_user.id).first()
    if subject is None:
        abort(404)
    return subject


def name_taken(name, except_id=None):
    """Má už používateľ predmet s týmto názvom? (v databáze je pravidlo unique(user_id, name))"""
    query = Subject.query.filter_by(user_id=current_user.id, name=name)
    if except_id:
        query = query.filter(Subject.id != except_id)
    return query.first() is not None


# ---------------------------------------------------------------------------
# rozvrh
# ---------------------------------------------------------------------------

@bp.route("/timetable")
@login_required
def timetable():
    """Týždenný rozvrh ako tabuľka: riadky = hodiny, stĺpce = dni (F08)."""
    entries = (TimetableEntry.query.join(Subject)
               .filter(Subject.user_id == current_user.id)
               .order_by(TimetableEntry.start_time)
               .all())

    # riadok tabuľky = jedna hodina v dni (číslo hodiny + čas); krúžok bez čísla má vlastný riadok podľa času
    rows = {}
    for entry in entries:
        key = (entry.start_time, entry.lesson_number)
        row = rows.setdefault(key, {"number": entry.lesson_number, "start": entry.start_time,
                                    "end": entry.end_time, "days": [[] for _ in WEEKDAYS]})
        if entry.weekday < len(WEEKDAYS):  # víkend v rozvrhu nezobrazujeme
            row["days"][entry.weekday].append(entry)

    return render_template("subjects/timetable.html", rows=list(rows.values()), weekdays=WEEKDAYS)


@bp.route("/timetable/lessons/<int:entry_id>/delete", methods=["POST"])
@login_required
def delete_lesson(entry_id):
    """Zmazanie jednej hodiny z rozvrhu (F29), napr. keď na ňu študent nechodí. Predmet ostáva."""
    entry = (TimetableEntry.query.join(Subject)
             .filter(TimetableEntry.id == entry_id, Subject.user_id == current_user.id)
             .first())
    if entry is None:
        abort(404)
    db.session.delete(entry)
    db.session.commit()
    flash("Lesson removed from your timetable.", "info")
    return redirect(url_for("subjects.timetable"))


@bp.route("/timetable/import", methods=["GET", "POST"])
@login_required
def timetable_import():
    form = TimetableImportForm()
    if form.validate_on_submit():
        try:
            stats = import_from_edupage(current_user, form.ics_url.data)
        except EdupageImportError as error:
            # zrozumiteľná chyba (zlý odkaz, EduPage neodpovedá...) - používateľ ostane na stránke a skúsi znova
            form.ics_url.errors.append(str(error))
        else:
            flash(
                f"Imported {stats['lessons']} lessons, {stats['subjects']} new subjects, "
                f"{stats['events']} new school events and {stats['tasks']} new assignments.",
                "success",
            )
            return redirect(url_for("dashboard.index"))

    # has_timetable: prvý import je povinný (F26), opakovaný sa dá zrušiť a vrátiť späť
    has_timetable = any(subject.timetable_entries for subject in current_user.subjects)
    return render_template("subjects/timetable_import.html", form=form, has_timetable=has_timetable)


# ---------------------------------------------------------------------------
# predmety (F06)
# ---------------------------------------------------------------------------

@bp.route("/subjects")
@login_required
def subjects():
    subjects = Subject.query.filter_by(user_id=current_user.id).order_by(Subject.name).all()
    return render_template("subjects/subjects.html", subjects=subjects)


@bp.route("/subjects/add", methods=["GET", "POST"])
@login_required
def add_subject():
    """Predmet mimo rozvrhu, napr. doučovanie alebo kurz (R22)."""
    form = SubjectForm()
    if form.is_submitted() is False:
        # nový predmet dostane farbu, ktorú používateľ ešte nemá
        used = {s.color for s in current_user.subjects}
        form.color.data = next((c for c in SUBJECT_COLORS if c not in used), SUBJECT_COLORS[0])

    if form.validate_on_submit():
        if name_taken(form.name.data.strip()):
            form.name.errors.append("You already have a subject with this name.")
        else:
            subject = Subject(user_id=current_user.id)
            form.populate_obj(subject)
            subject.name = subject.name.strip()
            subject.short_name = (subject.short_name or "").strip() or None
            db.session.add(subject)
            db.session.commit()
            flash("Subject added.", "success")
            return redirect(url_for("subjects.subjects"))

    return render_template("subjects/subject_form.html", form=form, subject=None)


@bp.route("/subjects/<int:subject_id>/edit", methods=["GET", "POST"])
@login_required
def edit_subject(subject_id):
    subject = get_own_subject(subject_id)
    form = SubjectForm(obj=subject)

    if form.validate_on_submit():
        if name_taken(form.name.data.strip(), except_id=subject.id):
            form.name.errors.append("You already have a subject with this name.")
        else:
            form.populate_obj(subject)
            subject.name = subject.name.strip()
            subject.short_name = (subject.short_name or "").strip() or None
            db.session.commit()
            flash("Subject saved.", "success")
            return redirect(url_for("subjects.subjects"))

    return render_template("subjects/subject_form.html", form=form, subject=subject)


@bp.route("/subjects/<int:subject_id>/delete", methods=["POST"])
@login_required
def delete_subject(subject_id):
    """Zmazanie predmetu aj s jeho hodinami, zadaniami a známkami (R16).

    Potvrdenie robí prehliadač (confirm v šablóne); databáza zmaže súvisiace záznamy
    automaticky: cascade="all, delete-orphan" v models.py (a v databáze ON DELETE CASCADE).
    """
    subject = get_own_subject(subject_id)
    db.session.delete(subject)
    db.session.commit()
    flash(f"Subject {subject.name} deleted.", "info")
    return redirect(url_for("subjects.subjects"))


# ---------------------------------------------------------------------------
# trieda (F05)
# ---------------------------------------------------------------------------

@bp.route("/class", methods=["GET", "POST"])
@login_required
def school_class():
    form = ClassForm(obj=current_user)
    if form.validate_on_submit():
        form.populate_obj(current_user)
        # prázdne pole uložíme ako NULL, nie prázdny text
        for field in ("school_name", "school_year", "class_name"):
            setattr(current_user, field, (getattr(current_user, field) or "").strip() or None)
        db.session.commit()
        flash("Class saved.", "success")
        return redirect(url_for("subjects.school_class"))
    return render_template("subjects/class.html", form=form)
