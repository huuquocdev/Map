from datetime import datetime

from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash, generate_password_hash


db = SQLAlchemy()


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    is_admin = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Unit(db.Model):
    __tablename__ = "units"

    id = db.Column(db.Integer, primary_key=True)
    slug = db.Column(db.String(180), unique=True, nullable=False, index=True)
    name = db.Column(db.String(255), nullable=False)
    group = db.Column(db.String(80), nullable=False, index=True)
    location_text = db.Column(db.String(255), nullable=False, default="Đang cập nhật")
    building = db.Column(db.String(120), nullable=False, default="")
    room_number = db.Column(db.String(80), nullable=False, default="")
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    map_x = db.Column(db.Integer, nullable=False, default=50)
    map_y = db.Column(db.Integer, nullable=False, default=50)
    description = db.Column(db.Text, nullable=False, default="")
    use_for = db.Column(db.Text, nullable=False, default="")
    when_to_go = db.Column(db.Text, nullable=False, default="")
    tips = db.Column(db.Text, nullable=False, default="")
    keywords = db.Column(db.Text, nullable=False, default="")
    faq = db.Column(db.Text, nullable=False, default="")
    order_index = db.Column(db.Integer, nullable=False, default=0)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    def lines(self, field_name):
        value = getattr(self, field_name) or ""
        return [line.strip() for line in value.splitlines() if line.strip()]

    @property
    def keyword_list(self):
        words = []
        for line in self.lines("keywords"):
            words.extend([part.strip() for part in line.split(",") if part.strip()])
        return words

    @property
    def faq_items(self):
        items = []
        for line in self.lines("faq"):
            if "|" in line:
                question, answer = line.split("|", 1)
                items.append({"question": question.strip(), "answer": answer.strip()})
        return items


class SearchLog(db.Model):
    __tablename__ = "search_logs"

    id = db.Column(db.Integer, primary_key=True)
    query_text = db.Column("query", db.String(255), nullable=False)
    matched_unit_id = db.Column(db.Integer, db.ForeignKey("units.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    matched_unit = db.relationship("Unit")
