"""
Flask Application Factory
Creates and configures the Flask app instance
"""

from flask import Flask, send_from_directory, session, abort
from flask_sqlalchemy import SQLAlchemy
from flask_mail import Mail
from datetime import timedelta
from dotenv import load_dotenv
from flask_migrate import Migrate
from sqlalchemy import MetaData
import os

naming_convention = {
    "ix": 'ix_%(column_0_label)s',
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s"
}
# Load environment variables from .env file
load_dotenv()

# ==================== INITIALIZE EXTENSIONS GLOBALLY ====================
# Extensions are declared here so models can import them safely without circular dependencies.
db = SQLAlchemy(metadata=MetaData(naming_convention=naming_convention))
migrate = Migrate()    
mail = Mail()   

def create_app():
    """
    Application factory function
    Creates and configures the Flask application
    """
    app = Flask(__name__, template_folder="templates", static_folder="static")
    
    # ==================== CONFIGURATION ====================
    
    # Flask Configuration
    app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'dev-secret-key-change-me')
    app.config['FLASK_ENV'] = os.getenv('FLASK_ENV', 'development')
    
    # Database Configuration
    app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv(
        'SQLALCHEMY_DATABASE_URI', 
        'sqlite:///site.db'
    )
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    
    # Email Configuration
    app.config['MAIL_SERVER'] = os.getenv('MAIL_SERVER', 'smtp.gmail.com')
    app.config['MAIL_PORT'] = int(os.getenv('MAIL_PORT', 587))
    app.config['MAIL_USE_TLS'] = os.getenv('MAIL_USE_TLS', 'True').lower() in ['true', 'yes', '1']
    app.config['MAIL_USERNAME'] = os.getenv('MAIL_USERNAME')
    app.config['MAIL_PASSWORD'] = os.getenv('MAIL_PASSWORD')
    app.config['MAIL_DEFAULT_SENDER'] = os.getenv('MAIL_DEFAULT_SENDER', 'noreply@share-it.com')
    
    # Session Configuration
    app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(days=7)
    app.config['SESSION_COOKIE_SECURE'] = False  # Set to True in production with HTTPS
    app.config['SESSION_COOKIE_HTTPONLY'] = True
    app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
    app.config['SESSION_REFRESH_EACH_REQUEST'] = True
    
    # ==================== ATTACH EXTENSIONS TO APP ====================
    # Configuration is now loaded, so extensions can bind successfully
    db.init_app(app)
    migrate.init_app(app, db)
    mail.init_app(app)
    
    # ==================== REGISTER BLUEPRINTS ====================
    
    from app.routes.main import main_bp
    from app.routes.auth import auth_bp
    from app.routes.notes import notes_bp
    from app.routes.chat import chat_bp
    from app.routes.calendar import calendar_bp
    from app.routes.parent import parent_bp
    from app.routes.admin import admin_bp
    from app.routes.profile_settings_suggestions import profile_bp, settings_bp, suggestions_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(notes_bp)
    app.register_blueprint(chat_bp)
    app.register_blueprint(calendar_bp)
    app.register_blueprint(parent_bp) 
    app.register_blueprint(admin_bp)
    app.register_blueprint(profile_bp)
    app.register_blueprint(settings_bp)
    app.register_blueprint(suggestions_bp)

  # ── Serve uploaded files (for in-browser preview) ───────────────────────
    NOTES_UPLOAD = os.path.join(app.root_path, 'uploads', 'notes')
    os.makedirs(NOTES_UPLOAD, exist_ok=True)

    @app.route('/uploads/notes/<path:filename>')
    def serve_uploaded_file(filename):
        """Serve uploaded note files for in-browser preview (PDF, images).
        Login required — prevents public access to uploaded content."""
        if not session.get('user_id'):
            abort(401)
        if '..' in filename or filename.startswith('/'):
            abort(400)
        return send_from_directory(NOTES_UPLOAD, filename)


    # ==================== JINJA FILTERS ====================
    
    @app.template_filter('format_size')
    def format_file_size(size_bytes):
        """Format bytes to human-readable size (B, KB, MB)"""
        if not size_bytes:
            return 'Unknown'
        if size_bytes < 1024:
            return f'{size_bytes} B'
        if size_bytes < 1024 * 1024:
            return f'{size_bytes / 1024:.1f} KB'
        return f'{size_bytes / (1024 * 1024):.1f} MB'
    
    @app.template_filter('file_icon')
    def get_file_icon(file_type):
        """Get Tabler icon class for file type"""
        icons = {
            'pdf': 'ti-file-type-pdf',
            'doc': 'ti-file-type-doc',
            'docx': 'ti-file-type-doc',
            'ppt': 'ti-presentation',
            'pptx': 'ti-presentation',
            'txt': 'ti-file-text',
            'xls': 'ti-table',
            'xlsx': 'ti-table',
            'jpg':'fa-file-image',
            'jpeg':'fa-file-image',
            'png':'fa-file-image'

        }
        return icons.get(file_type, 'ti-file')
    
    @app.template_filter('file_color')
    def get_file_color(file_type):
        """Get Bootstrap color for file type badge"""
        colors = {
            'pdf': 'danger',
            'doc': 'primary',
            'docx': 'primary',
            'ppt': 'warning',
            'pptx': 'warning',
            'txt': 'secondary',
            'xls': 'success',
            'xlsx': 'success',
        }
        return colors.get(file_type, 'secondary')
    
    # ==================== ERROR HANDLERS ====================
    
    @app.errorhandler(404)
    def page_not_found(e):
        return """
        <!DOCTYPE html>
        <html>
        <head>
            <title>Page Not Found</title>
            <style>
                body { font-family: Arial; text-align: center; padding: 50px; }
                h1 { color: #d32f2f; }
                a { color: #1976d2; text-decoration: none; }
            </style>
        </head>
        <body>
            <h1>404 - Page Not Found</h1>
            <p>The page you're looking for doesn't exist.</p>
            <a href="/">Go Home</a>
        </body>
        </html>
        """, 404
    
    @app.errorhandler(500)
    def server_error(e):
        return """
        <!DOCTYPE html>
        <html>
        <head>
            <title>Server Error</title>
            <style>
                body { font-family: Arial; text-align: center; padding: 50px; }
                h1 { color: #d32f2f; }
                a { color: #1976d2; text-decoration: none; }
            </style>
        </head>
        <body>
            <h1>500 - Server Error</h1>
            <p>Something went wrong. Please try again later.</p>
            <a href="/">Go Home</a>
        </body>
        </html>
        """, 500
    
    return app
