from flask import Blueprint

local_bp = Blueprint('local', __name__, url_prefix='/api/local')

from . import routes  # noqa: E402, F401
