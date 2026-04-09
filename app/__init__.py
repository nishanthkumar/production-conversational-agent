import os
from flask import Flask
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect
from werkzeug.middleware.proxy_fix import ProxyFix

from .models import db, User

login_manager = LoginManager()
login_manager.login_view = "auth.login_page"
csrf = CSRFProtect()


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


class ScriptNameMiddleware:
    """Inject SCRIPT_NAME so Flask generates URLs with the /tps prefix."""
    def __init__(self, app, prefix):
        self.app = app
        self.prefix = prefix

    def __call__(self, environ, start_response):
        environ["SCRIPT_NAME"] = self.prefix
        path = environ.get("PATH_INFO", "")
        if path.startswith(self.prefix):
            environ["PATH_INFO"] = path[len(self.prefix):] or "/"
        return self.app(environ, start_response)


def create_app():
    app = Flask(__name__, static_url_path="/static")
    app.config.from_object("app.config.Config")

    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    # Register blueprints
    from .auth.routes import auth_bp
    from .agent.routes import agent_bp
    from .perfumes.routes import perfumes_bp
    from .local import local_bp
    from .studio import studio_bp
    from .main import main_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp, url_prefix="/auth")
    app.register_blueprint(agent_bp, url_prefix="/api/agent")
    app.register_blueprint(perfumes_bp, url_prefix="/api/perfumes")
    app.register_blueprint(local_bp)
    app.register_blueprint(studio_bp)

    # Exempt JSON API endpoints from CSRF
    csrf.exempt(agent_bp)
    csrf.exempt(perfumes_bp)
    csrf.exempt(local_bp)
    csrf.exempt(studio_bp)

    with app.app_context():
        db.create_all()

    # Mount under prefix (e.g. /tps) when SCRIPT_NAME is set
    prefix = os.environ.get("SCRIPT_NAME", "").rstrip("/")
    if prefix:
        app.wsgi_app = ScriptNameMiddleware(app.wsgi_app, prefix)

    return app
