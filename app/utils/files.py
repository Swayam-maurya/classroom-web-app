"""
File Utilities for Notes System
Handles file validation, saving, type detection, and formatting
"""

import os
import uuid
from werkzeug.utils import secure_filename

# ── Allowed file types ─────────────────────────────────────────────────────
ALLOWED_EXTENSIONS = {'pdf', 'doc', 'docx', 'ppt', 'pptx', 'txt', 'xls', 'xlsx' ,'jpeg', 'png', 'jpg' }
MAX_FILE_SIZE = 50 * 1024 * 1024  # 50 MB

# ── File type → Tabler icon class ──────────────────────────────────────────
FILE_ICONS = {
    'pdf':  'ti-file-type-pdf',
    'doc':  'ti-file-type-doc',
    'docx': 'ti-file-type-doc',
    'ppt':  'ti-presentation',
    'pptx': 'ti-presentation',
    'txt':  'ti-file-text',
    'xls':  'ti-table',
    'xlsx': 'ti-table',
}

# ── File type → badge colour (Bootstrap contextual) ────────────────────────
FILE_COLORS = {
    'pdf':  'danger',
    'doc':  'primary',
    'docx': 'primary',
    'ppt':  'warning',
    'pptx': 'warning',
    'txt':  'secondary',
    'xls':  'success',
    'xlsx': 'success',
}


def allowed_file(filename: str) -> bool:
    """Return True if the file extension is in the allowed set."""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def get_file_type(filename: str) -> str:
    """Return the lowercase extension (e.g. 'pdf'), or 'unknown'."""
    if '.' in filename:
        return filename.rsplit('.', 1)[1].lower()
    return 'unknown'


def get_file_icon(file_type: str) -> str:
    """Return the Tabler icon class string for a given extension."""
    return FILE_ICONS.get(file_type, 'ti-file')


def get_file_color(file_type: str) -> str:
    """Return the Bootstrap colour name for a given extension."""
    return FILE_COLORS.get(file_type, 'secondary')


def format_file_size(size_bytes) -> str:
    """Convert bytes to a human-readable string (B / KB / MB)."""
    if not size_bytes:
        return 'Unknown'
    if size_bytes < 1024:
        return f'{size_bytes} B'
    if size_bytes < 1024 * 1024:
        return f'{size_bytes / 1024:.1f} KB'
    return f'{size_bytes / (1024 * 1024):.1f} MB'


def save_upload_file(file, upload_folder: str):
    """
    Save an uploaded FileStorage object to upload_folder with a unique name.

    Returns:
        tuple: (saved_filename, file_size_in_bytes)
    """
    original_name = secure_filename(file.filename)
    ext = original_name.rsplit('.', 1)[1].lower() if '.' in original_name else 'bin'

    # uuid prefix prevents filename collisions
    unique_name = f"{uuid.uuid4().hex[:10]}_{original_name}"
    filepath = os.path.join(upload_folder, unique_name)

    file.save(filepath)
    file_size = os.path.getsize(filepath)

    return unique_name, file_size


def delete_upload_file(filename: str, upload_folder: str) -> bool:
    """
    Delete a file from the upload folder.

    Returns:
        bool: True if deleted, False if file not found.
    """
    filepath = os.path.join(upload_folder, filename)
    if os.path.exists(filepath):
        os.remove(filepath)
        return True
    return False