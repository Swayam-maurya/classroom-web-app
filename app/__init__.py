"""
Flask Application Factory
Creates and configures the Flask app instance
"""

from flask import Flask, send_from_directory, session, abort
from flask_sqlalchemy import SQLAlchemy
from datetime import timedelta
from dotenv import load_dotenv
from flask_migrate import Migrate
from sqlalchemy import MetaData
import os
from flask import send_from_directory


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

def create_app():
    """
    Application factory function
    Creates and configures the Flask application
    """
    app = Flask(__name__, template_folder="templates", static_folder="static")
    
     # ── Database ─────────────────────────────────────────────────────────────
    # Render sets DATABASE_URL automatically if you add a Postgres service.
    # Neon also provides DATABASE_URL. Both use postgresql:// prefix.
    database_url = os.getenv('DATABASE_URL', 'sqlite:///site.db')


    # SQLAlchemy requires postgresql+psycopg2:// not postgres:// or postgresql://
    if database_url.startswith('postgres://'):
        database_url = database_url.replace('postgres://', 'postgresql+psycopg2://', 1)
    elif database_url.startswith('postgresql://'):
        database_url = database_url.replace('postgresql://', 'postgresql+psycopg2://', 1)


    # ==================== CONFIGURATION ====================
    
    # Flask Configuration
    app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', '4f9c8b3a7d2e1f564c9a0b8d7e6f5c4b3a2d1e0f9c8b7a6d5e4f3c2b1a0d9e8f')
    app.config['FLASK_ENV'] = os.getenv('FLASK_ENV', 'production')
    
    # Database Configuration
    app.config['SQLALCHEMY_DATABASE_URI'] = database_url
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    app.config['SQLALCHEMY_ENGINE_OPTIONS']      = {
        'pool_pre_ping':    True,    # reconnect if DB connection drops
        'pool_recycle':     300,     # recycle connections every 5 min (Neon sleeps)
        'connect_args':     {'sslmode': 'require'} if 'neon.tech' in database_url else {},
    }
    
    # Email Configuration
    app.config['MAIL_DEFAULT_SENDER'] = os.getenv('MAIL_DEFAULT_SENDER', 'swayammaurya1908@gmail.com')
    
    # Session Configuration
    app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(days=30)
    app.config['REMEMBER_COOKIE_DURATION'] = timedelta(days=30)
    app.config['SESSION_COOKIE_SECURE'] = os.getenv('FLASK_ENV') == 'production'
    app.config['SESSION_COOKIE_HTTPONLY'] = True
    app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
    # app.config['SESSION_REFRESH_EACH_REQUEST'] = True

    app.config["VAPID_PUBLIC_KEY"] =  os.getenv('VAPID_PUBLIC_KEY', 'BKiw1jFb_8ucojKLkbu7cp-u9paId-GRlRHc0BZTtlA48t2JDlVcgK4c9rG_4L1LJUoaoCw27_tlriw2duJv6uw')
    
    # ==================== ATTACH EXTENSIONS TO APP ====================
    # Configuration is now loaded, so extensions can bind successfully
    db.init_app(app)
    migrate.init_app(app, db)
    
    # ==================== REGISTER BLUEPRINTS ====================
    
    from app.routes.main import main_bp
    from app.routes.auth import auth_bp
    from app.routes.notes import notes_bp
    from app.routes.chat import chat_bp
    from app.routes.calendar import calendar_bp
    from app.routes.parent import parent_bp
    from app.routes.admin import admin_bp
    from app.routes.profile_settings_suggestions import profile_bp, settings_bp, suggestions_bp
    from app.routes.teacher import teacher_bp
    from app.routes.student import student_bp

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
    app.register_blueprint(teacher_bp)
    app.register_blueprint(student_bp)

#   # ── Serve uploaded files (for in-browser preview) ───────────────────────
#     NOTES_UPLOAD = os.path.join(app.root_path, 'uploads', 'notes')
#     os.makedirs(NOTES_UPLOAD, exist_ok=True)

    #  No local file serving route here ────────────────────────────────
    # In production, all uploaded files are on Cloudflare R2.
    # SubjectFile.file_url already contains the full R2 public URL.
    # Flask does not need to serve any uploaded files.

    # @app.route('/uploads/notes/<path:filename>')
    # def serve_uploaded_file(filename):
    #     """Serve uploaded note files for in-browser preview (PDF, images).
    #     Login required — prevents public access to uploaded content."""
    #     if not session.get('user_id'):
    #         abort(401)
    #     if '..' in filename or filename.startswith('/'):
    #         abort(400)
    #     return send_from_directory(NOTES_UPLOAD, filename)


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

    # ── Create DB tables ──────────────────────────────────────────────────────
    with app.app_context():
        db.create_all()    
    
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
    
    from commands import calculate_attendance
    app.cli.add_command(calculate_attendance)

    # from commands import seed_july_data
    # app.cli.add_command(seed_july_data)
    from commands import fix_july_data
    app.cli.add_command(fix_july_data)

    # from commands import rebuild_august
    # app.cli.add_command(rebuild_august)

    from commands import extend_timetable_safely
    app.cli.add_command(extend_timetable_safely)
    return app