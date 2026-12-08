from datetime import datetime, timezone
from flask_login import UserMixin
from app import db


def utc_now():
    # aktuálny čas v UTC (pre stĺpce created_at)
    return datetime.now(timezone.utc)


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False)
    nick = db.Column(db.String(50), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    school_name = db.Column(db.String(100))
    school_year = db.Column(db.String(20))
    class_name = db.Column(db.String(20))
    edupage_ics_url = db.Column(db.String(500))  # citlivý údaj (N11)
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)

    subjects = db.relationship("Subject", back_populates="user", cascade="all, delete-orphan")
    events = db.relationship("Event", back_populates="user", cascade="all, delete-orphan")


class Subject(db.Model):
    __tablename__ = "subjects"
    __table_args__ = (db.UniqueConstraint("user_id", "name"),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    short_name = db.Column(db.String(20))
    color = db.Column(db.String(7))  # napr. #3b82f6

    user = db.relationship("User", back_populates="subjects")
    timetable_entries = db.relationship("TimetableEntry", back_populates="subject", cascade="all, delete-orphan")
    tasks = db.relationship("Task", back_populates="subject", cascade="all, delete-orphan")
    grades = db.relationship("Grade", back_populates="subject", cascade="all, delete-orphan")
    events = db.relationship("Event", back_populates="subject")


class TimetableEntry(db.Model):
    # jedna hodina v týždennom rozvrhu
    __tablename__ = "timetable_entries"

    id = db.Column(db.Integer, primary_key=True)
    subject_id = db.Column(db.Integer, db.ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    weekday = db.Column(db.Integer, nullable=False)  # 0 = pondelok ... 4 = piatok
    lesson_number = db.Column(db.Integer)  # prázdne pri krúžku po vyučovaní, ktorý nemá číslo hodiny
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)
    room = db.Column(db.String(50))
    teacher = db.Column(db.String(20))  # iba skratka učiteľa (R26)

    subject = db.relationship("Subject", back_populates="timetable_entries")


class Task(db.Model):
    __tablename__ = "tasks"
    __table_args__ = (db.UniqueConstraint("subject_id", "edupage_uid"),)

    id = db.Column(db.Integer, primary_key=True)
    subject_id = db.Column(db.Integer, db.ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    type = db.Column(db.String(20), nullable=False)  # homework / test / project / other
    due_date = db.Column(db.Date, nullable=False)
    done = db.Column(db.Boolean, nullable=False, default=False)
    reminder_days = db.Column(db.Integer, nullable=False, default=3)  # R24
    edupage_uid = db.Column(db.String(255))  # ak zadanie prišlo z importu EduPage (F28)
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)

    subject = db.relationship("Subject", back_populates="tasks")
    grade = db.relationship("Grade", back_populates="task", uselist=False)


class Grade(db.Model):
    __tablename__ = "grades"

    id = db.Column(db.Integer, primary_key=True)
    subject_id = db.Column(db.Integer, db.ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    task_id = db.Column(db.Integer, db.ForeignKey("tasks.id", ondelete="SET NULL"))  # voliteľné
    kind = db.Column(db.String(10), nullable=False)  # mark / points / percent (R21)
    mark = db.Column(db.Integer)  # 1-5, iba pri mark
    mark_modifier = db.Column(db.String(1))  # + alebo -, iba pri mark
    points = db.Column(db.Float)  # iba pri points
    max_points = db.Column(db.Float)  # iba pri points
    percent = db.Column(db.Float)  # 0-100, iba pri percent
    weight = db.Column(db.Float, nullable=False, default=1)
    date = db.Column(db.Date, nullable=False)
    note = db.Column(db.Text)

    subject = db.relationship("Subject", back_populates="grades")
    task = db.relationship("Task", back_populates="grade")


class Event(db.Model):
    __tablename__ = "events"
    __table_args__ = (db.UniqueConstraint("user_id", "edupage_uid"),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    subject_id = db.Column(db.Integer, db.ForeignKey("subjects.id", ondelete="SET NULL"))  # voliteľné
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    start = db.Column(db.DateTime, nullable=False)
    end = db.Column(db.DateTime)
    all_day = db.Column(db.Boolean, nullable=False, default=False)
    edupage_uid = db.Column(db.String(255))  # ak udalosť prišla z importu EduPage (F27)

    user = db.relationship("User", back_populates="events")
    subject = db.relationship("Subject", back_populates="events")
