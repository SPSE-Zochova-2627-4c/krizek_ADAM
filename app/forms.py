from flask_wtf import FlaskForm
from wtforms import BooleanField, DateField, IntegerField, PasswordField, SelectField, StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Email, EqualTo, Length, NumberRange, Optional


# Každý formulár je trieda. Každé pole má popis (label) a zoznam kontrol (validators).
# Flask-WTF ich overí na serveri pri form.validate_on_submit() v routes/auth.py.

class LoginForm(FlaskForm):
    email = StringField("Email", validators=[DataRequired(), Email()])
    password = PasswordField("Password", validators=[DataRequired()])
    remember = BooleanField("Keep me logged in")
    submit = SubmitField("Log in")

class RegisterForm(FlaskForm):
    nick = StringField("Nick", validators=[DataRequired(),Length(max=50)])
    email = StringField("Email", validators=[DataRequired(), Email()])
    password = PasswordField("Password", validators=[DataRequired()])
    password2 = PasswordField("Password2", validators=[DataRequired(), EqualTo("password", message="Passwords must match")])
    submit = SubmitField("Register in")


class TimetableImportForm(FlaskForm):
    # odkaz na EduPage kalendár; či je to naozaj EduPage, kontroluje services/edupage.py (normalize_url)
    # PasswordField: odkaz obsahuje tajné heslo, tak ho na obrazovke nezobrazíme celý (N11)
    ics_url = PasswordField("EduPage calendar link", validators=[DataRequired(), Length(max=500)])
    submit = SubmitField("Import timetable")


class TaskForm(FlaskForm):
    title = StringField("Title", validators=[DataRequired(), Length(max=200)])
    # zoznam predmetov sa doplní v routes/tasks.py podľa prihláseného používateľa (každý má iné predmety)
    # coerce=int: z formulára príde text "5", do databázy chceme číslo 5 (id predmetu)
    subject_id = SelectField("Subject", coerce=int, validators=[DataRequired()])
    type = SelectField("Type", choices=[
        ("homework", "Homework"),
        ("test", "Test"),
        ("project", "Project"),
        ("other", "Other"),
    ])
    due_date = DateField("Due date", validators=[DataRequired()])
    # o koľko dní skôr pripomenúť (R24); 0 = iba v deň termínu
    reminder_days = IntegerField("Remind me (days before)", default=3, validators=[NumberRange(min=0, max=30)])
    description = TextAreaField("Notes", validators=[Optional(), Length(max=2000)])
    submit = SubmitField("Save task")

