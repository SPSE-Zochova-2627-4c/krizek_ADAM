from datetime import date

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app import db
from app.forms import TaskForm
from app.models import Subject, Task

# modul "tasks": zadania (domáce úlohy, testy, projekty) - F09, F10, F11
bp = Blueprint("tasks", __name__, url_prefix="/tasks")


def get_own_task(task_id):
    """Nájde úlohu podľa id, ale iba medzi úlohami prihláseného používateľa.

    Úloha nemá user_id, patrí používateľovi cez predmet (tasks -> subjects -> users).
    Ak úloha neexistuje alebo patrí niekomu inému, vráti chybu 404 - cudzí človek
    sa tak ani nedozvie, že úloha s takým číslom existuje (F03, bezpecnost.md).
    """
    task = (Task.query.join(Subject)
            .filter(Task.id == task_id, Subject.user_id == current_user.id)
            .first())
    if task is None:
        abort(404)
    return task


def subject_choices():
    """Predmety prihláseného používateľa pre výber vo formulári, zoradené podľa názvu."""
    subjects = Subject.query.filter_by(user_id=current_user.id).order_by(Subject.name).all()
    return [(s.id, s.name) for s in subjects]


def back_to_list():
    """Po uložení/zmazaní sa vrátime tam, odkiaľ používateľ prišiel (napr. dashboard), inak na zoznam úloh."""
    target = request.args.get("next") or request.form.get("next")
    # iba adresa v našej aplikácii, nie cudzia stránka (rovnaká kontrola ako pri prihlásení)
    if target and target.startswith("/") and not target.startswith("//"):
        return redirect(target)
    return redirect(url_for("tasks.index"))


@bp.route("/")
@login_required
def index():
    """Zoznam úloh zoskupený podľa predmetov (F11). ?subject=<id> zobrazí iba jeden predmet, ?done=1 aj hotové."""
    show_done = request.args.get("done") == "1"
    subject_id = request.args.get("subject", type=int)

    query = (Task.query.join(Subject)
             .filter(Subject.user_id == current_user.id))
    if not show_done:
        query = query.filter(Task.done.is_(False))
    if subject_id:
        query = query.filter(Subject.id == subject_id)
    # najprv nehotové, potom podľa termínu
    tasks = query.order_by(Task.done, Task.due_date).all()

    # zoskupenie podľa predmetu: {predmet: [úlohy]}; predmet s najbližším termínom bude prvý
    groups = {}
    for task in tasks:
        groups.setdefault(task.subject, []).append(task)

    subjects = Subject.query.filter_by(user_id=current_user.id).order_by(Subject.name).all()
    return render_template(
        "tasks/index.html",
        groups=groups,
        subjects=subjects,
        subject_id=subject_id,
        show_done=show_done,
        today=date.today(),
    )


@bp.route("/add", methods=["GET", "POST"])
@login_required
def add():
    """Pridanie úlohy (F09). ?subject=<id> predvyplní predmet."""
    form = TaskForm()
    form.subject_id.choices = subject_choices()

    if request.method == "GET" and request.args.get("subject", type=int):
        form.subject_id.data = request.args.get("subject", type=int)

    if form.validate_on_submit():
        # SelectField skontroluje, že vybrané id je v choices - teda patrí tomuto používateľovi
        task = Task(subject_id=form.subject_id.data)
        form.populate_obj(task)  # skopíruje polia z formulára do objektu (title, type, due_date...)
        db.session.add(task)
        db.session.commit()
        flash("Task added.", "success")
        return back_to_list()

    return render_template("tasks/form.html", form=form, task=None)


@bp.route("/<int:task_id>/edit", methods=["GET", "POST"])
@login_required
def edit(task_id):
    """Úprava úlohy (F10)."""
    task = get_own_task(task_id)
    # obj=task: pri prvom zobrazení sa formulár predvyplní hodnotami z databázy
    form = TaskForm(obj=task)
    form.subject_id.choices = subject_choices()

    if form.validate_on_submit():
        form.populate_obj(task)
        db.session.commit()
        flash("Task saved.", "success")
        return back_to_list()

    return render_template("tasks/form.html", form=form, task=task)


@bp.route("/<int:task_id>/toggle", methods=["POST"])
@login_required
def toggle(task_id):
    """Označí úlohu ako hotovú / nehotovú (F10). Iba POST, lebo mení údaje (url-zoznam.md)."""
    task = get_own_task(task_id)
    task.done = not task.done
    db.session.commit()
    # keď kliká JavaScript (static/js/tasks.js), vrátime iba krátku odpoveď JSON a stránka sa nenačíta znova -
    # úloha tak ostane viditeľná (preškrtnutá), kým používateľ stránku sám neobnoví
    if request.headers.get("X-Requested-With") == "fetch":
        return jsonify(done=task.done)
    # bez JavaScriptu funguje obyčajný formulár: presmerovanie späť na stránku
    return back_to_list()


@bp.route("/<int:task_id>/delete", methods=["POST"])
@login_required
def delete(task_id):
    """Zmazanie úlohy (F10). Známka, ktorá bola k úlohe priradená, ostane (task_id sa nastaví na NULL)."""
    task = get_own_task(task_id)
    db.session.delete(task)
    db.session.commit()
    flash("Task deleted.", "info")
    return back_to_list()
