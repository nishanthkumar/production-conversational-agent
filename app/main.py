from flask import Blueprint, render_template
from flask_login import current_user, login_required

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def landing():
    if current_user.is_authenticated:
        return render_template("dashboard.html")
    return render_template("landing.html")


@main_bp.route("/dashboard")
def dashboard():
    if not current_user.is_authenticated:
        return render_template("landing.html")
    return render_template("dashboard.html")


@main_bp.route("/perfume-finder")
def perfume_finder():
    return render_template("perfume_finder.html")


@main_bp.route("/videos")
@login_required
def videos():
    return render_template("videos.html")


@main_bp.route("/local")
@login_required
def local_discovery():
    return render_template("local.html")
