from flask_wtf import FlaskForm
from wtforms import BooleanField, PasswordField, StringField, SubmitField
from wtforms.validators import DataRequired, Email, Length, EqualTo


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
