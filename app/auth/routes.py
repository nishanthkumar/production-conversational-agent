"""Auth routes — Google OAuth + demo email/password login."""

from flask import (
    Blueprint, redirect, request, url_for, session,
    flash, current_app, render_template,
)
from flask_login import login_user, logout_user, login_required

from ..models import db, User

auth_bp = Blueprint("auth", __name__)

SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
]


# ── Demo email/password login ─────────────────────────────


@auth_bp.route("/login", methods=["GET", "POST"])
def login_page():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = User.query.filter_by(email=email).first()
        if user and user.check_password(password):
            login_user(user, remember=True)
            return redirect(url_for("main.dashboard"))
        flash("Invalid email or password.", "error")
    return render_template("auth/login.html")


# ── Google OAuth ───────────────────────────────────────────


def _build_flow():
    from google.oauth2 import id_token  # noqa
    from google_auth_oauthlib.flow import Flow
    return Flow.from_client_config(
        {
            "web": {
                "client_id": current_app.config["GOOGLE_CLIENT_ID"],
                "client_secret": current_app.config["GOOGLE_CLIENT_SECRET"],
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
            }
        },
        scopes=SCOPES,
        redirect_uri=current_app.config["GOOGLE_REDIRECT_URI"],
    )


@auth_bp.route("/google")
def google_login():
    if not current_app.config.get("GOOGLE_CLIENT_ID"):
        flash("Google OAuth not configured.", "error")
        return redirect(url_for("auth.login_page"))
    flow = _build_flow()
    auth_url, state = flow.authorization_url(prompt="select_account")
    session["oauth_state"] = state
    return redirect(auth_url)


@auth_bp.route("/callback")
def callback():
    from google.oauth2 import id_token
    from google.auth.transport import requests as google_requests

    flow = _build_flow()
    flow.fetch_token(authorization_response=request.url)
    credentials = flow.credentials
    id_info = id_token.verify_oauth2_token(
        credentials.id_token,
        google_requests.Request(),
        current_app.config["GOOGLE_CLIENT_ID"],
    )
    google_id = id_info["sub"]
    email = id_info.get("email", "")
    name = id_info.get("name", "")
    picture = id_info.get("picture", "")

    user = User.query.filter_by(google_id=google_id).first()
    if not user:
        user = User.query.filter_by(email=email).first()
        if user:
            user.google_id = google_id
        else:
            user = User(google_id=google_id, email=email, name=name, picture=picture)
            db.session.add(user)
    user.name = name
    user.picture = picture
    db.session.commit()

    login_user(user, remember=True)
    return redirect(url_for("main.dashboard"))


@auth_bp.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("main.landing"))
