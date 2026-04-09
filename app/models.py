from datetime import datetime, timezone
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()


class User(UserMixin, db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False)
    name = db.Column(db.String(255))
    picture = db.Column(db.String(500))
    password_hash = db.Column(db.String(256))
    google_id = db.Column(db.String(100), unique=True, nullable=True)
    gender = db.Column(db.String(20))
    preferences = db.Column(db.JSON, default=dict)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        if not self.password_hash:
            return False
        return check_password_hash(self.password_hash, password)


class Perfume(db.Model):
    __tablename__ = "perfumes"
    id = db.Column(db.Integer, primary_key=True)
    sku = db.Column(db.String(50), index=True)
    brand = db.Column(db.String(100), index=True)
    range_name = db.Column(db.String(200))
    product = db.Column(db.String(300))
    top_notes = db.Column(db.Text)
    mid_notes = db.Column(db.Text)
    base_notes = db.Column(db.Text)
    # Scraped data fields
    description = db.Column(db.Text)
    image_url = db.Column(db.String(500))
    price = db.Column(db.String(50))
    tps_url = db.Column(db.String(500))
    fragrantica_url = db.Column(db.String(500))
    gender = db.Column(db.String(20))
    rating = db.Column(db.Float)
    accords = db.Column(db.JSON, default=list)


class ChatSession(db.Model):
    __tablename__ = "chat_sessions"
    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.String(64), unique=True, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    preferences = db.Column(db.JSON, default=dict)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    messages = db.relationship("ChatMessage", backref="session", lazy="dynamic")


class ChatMessage(db.Model):
    __tablename__ = "chat_messages"
    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey("chat_sessions.id"), nullable=False)
    role = db.Column(db.String(20), nullable=False)
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
