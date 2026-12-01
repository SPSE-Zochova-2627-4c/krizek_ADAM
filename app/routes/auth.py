from urllib.parse import urlsplit

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from werkzeug.security import check_password_hash, generate_password_hash

from app import db
from app.forms import LoginForm, RegisterForm
from app.models import User

bp = Blueprint("auth", __name__)


def is_safe_next(target):
    # ?next= smie viesť iba na stránku v našej aplikácii (napr. "/tasks"),
    # nie na cudziu adresu - inak by sa dal odkaz na prihlásenie zneužiť (open redirect)
    return bool(target) and target.startswith("/") and urlsplit(target).netloc == ""


@bp.route("/register", methods=["GET", "POST"])
def register():
    # prihlásený používateľ sa už nemusí registrovať
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))

    form = RegisterForm()
    # validate_on_submit() = formulár bol odoslaný (POST) a prešli všetky kontroly z forms.py
    if form.validate_on_submit():
        email = form.email.data.strip().lower()  # e-mail ukladáme malými písmenami, aby sa dal porovnávať

        if User.query.filter_by(email=email).first():
            form.email.errors.append("An account with this email already exists.")
        else:
            user = User(
                email=email,
                nick=form.nick.data.strip(),
                # heslo nikdy neukladáme priamo, iba jeho hash so soľou (N06)
                password_hash=generate_password_hash(form.password.data),
            )
            db.session.add(user)
            db.session.commit()

            login_user(user)  # po registrácii je používateľ rovno prihlásený
            flash("Welcome to ADAM! Start by importing your timetable.", "success")
            # po registrácii ide používateľ rovno na povinný import rozvrhu (F26)
            return redirect(url_for("subjects.timetable_import"))

    return render_template("auth/register.html", form=form)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))

    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data.strip().lower()).first()

        # rovnaká hláška pre zlý e-mail aj zlé heslo, aby sa nedalo zistiť, ktoré e-maily majú účet
        if user is None or not check_password_hash(user.password_hash, form.password.data):
            flash("Wrong email or password.", "danger")
        else:
            # remember=True: prihlásenie prežije aj zatvorenie prehliadača
            login_user(user, remember=form.remember.data)
            next_page = request.args.get("next")
            if is_safe_next(next_page):
                return redirect(next_page)
            return redirect(url_for("dashboard.index"))

    return render_template("auth/login.html", form=form)


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("auth.login"))
