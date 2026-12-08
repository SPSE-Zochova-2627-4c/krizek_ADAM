from datetime import date

from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import event
from sqlalchemy.engine import Engine
from config import Config

db = SQLAlchemy()
login_manager = LoginManager()
csrf = CSRFProtect()

# kam Flask-Login pošle neprihláseného používateľa (@login_required)
login_manager.login_view = "auth.login"
login_manager.login_message = "Please log in to continue."
login_manager.login_message_category = "info"


@event.listens_for(Engine, "connect")
def enable_foreign_keys(dbapi_connection, connection_record):
    # SQLite má cudzie kľúče defaultne vypnuté; bez toho by nefungovalo ON DELETE CASCADE
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)
    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)  # CSRF token pre všetky POST formuláre (aj odhlásenie)

    from app import models  # načíta modely, aby o nich SQLAlchemy vedel

    @login_manager.user_loader
    def load_user(user_id):
        # Flask-Login si v cookie pamätá iba id; pri každej požiadavke podľa neho načíta používateľa
        return db.session.get(models.User, int(user_id))

    with app.app_context():
        db.create_all()  # vytvorí tabuľky, ktoré ešte neexistujú

    # pripojenie blueprintov (každý modul aplikácie má vlastný súbor v routes/)
    from app.routes import auth, dashboard, subjects, tasks
    app.register_blueprint(auth.bp)
    app.register_blueprint(dashboard.bp)
    app.register_blueprint(subjects.bp)
    app.register_blueprint(tasks.bp)

    @app.context_processor
    def inject_notifications():
        # upozornenia pod zvončekom sú v hornej lište na každej stránke, preto ich pridáme do všetkých šablón naraz
        from flask_login import current_user
        from app.services.reminders import build_notifications
        if current_user.is_authenticated:
            return {"notifications": build_notifications(current_user, date.today())}
        return {"notifications": []}

    @app.template_filter("grade_class")
    def grade_class(average):
        # priemer 1.0–5.0 zaokrúhli na celú známku, podľa nej sa vyberie farba (g1–g5)
        return f"g{min(5, max(1, round(average)))}"

    return app