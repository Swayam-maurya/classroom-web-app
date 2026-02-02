from flask import Flask
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()   # GLOBAL

def create_app():
    app = Flask(__name__, template_folder="templates", static_folder="static")

    app.config['SECRET_KEY'] = 'dev-secret-key'
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///site.db'
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

    db.init_app(app)

    from app.routes.main import main_bp
    app.register_blueprint(main_bp)

    return app