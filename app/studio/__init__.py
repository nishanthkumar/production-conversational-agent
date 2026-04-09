from flask import Blueprint

studio_bp = Blueprint('studio', __name__, url_prefix='/api/studio')

from . import routes  # noqa: E402, F401
