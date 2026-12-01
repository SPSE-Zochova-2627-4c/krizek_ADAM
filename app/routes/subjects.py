from flask import Blueprint, flash, redirect, render_template, url_for
from flask_login import current_user, login_required

from app.forms import TimetableImportForm
from app.services.edupage import EdupageImportError, import_from_edupage

# modul "subjects": trieda, predmety a rozvrh (pozri url-zoznam.md)
bp = Blueprint("subjects", __name__)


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
