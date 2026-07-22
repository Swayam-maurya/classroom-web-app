import os
import uuid
import boto3
from botocore.config import Config
from werkzeug.utils import secure_filename

# ── Allowed file types ────────────────────────────────────────────────────────
ALLOWED_EXTENSIONS = {'pdf', 'doc', 'docx', 'ppt', 'pptx',
                      'txt', 'xls', 'xlsx', 'jpg', 'jpeg', 'png', 'gif', 'webp'}
MAX_FILE_SIZE = 50 * 1024 * 1024   # 50 MB


# ── R2 client (lazy-initialised so it works in app context) ──────────────────
_s3_client = None

def _get_r2_client():
    global _s3_client
    if _s3_client is None:
        account_id      = os.getenv('R2_ACCOUNT_ID')
        access_key      = os.getenv('R2_ACCESS_KEY_ID')
        secret_key      = os.getenv('R2_SECRET_ACCESS_KEY')

        if not all([account_id, access_key, secret_key]):
            raise RuntimeError(
                'R2 credentials missing. Set R2_ACCOUNT_ID, '
                'R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY in environment.'
            )

        _s3_client = boto3.client(
            's3',
            endpoint_url=f'https://{account_id}.r2.cloudflarestorage.com',
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            config=Config(signature_version='s3v4'),
            region_name='auto',
        )
    return _s3_client


def _bucket():
    return os.getenv('R2_BUCKET_NAME', 'shareit-notes')


def _public_url_base():
    """Base public URL for the R2 bucket (no trailing slash)."""
    return os.getenv('R2_PUBLIC_URL', '').rstrip('/')


# ── Public helper functions ───────────────────────────────────────────────────

def allowed_file(filename: str) -> bool:
    """Check if the file extension is allowed."""
    if not filename or '.' not in filename:
        return False
    return filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def get_file_type(filename: str) -> str:
    """Return the lowercase extension (e.g. 'pdf', 'docx')."""
    if filename and '.' in filename:
        return filename.rsplit('.', 1)[1].lower()
    return ''


def format_file_size(size_bytes: int) -> str:
    """Human-readable file size."""
    if not size_bytes:
        return ''
    if size_bytes < 1024:
        return f'{size_bytes} B'
    if size_bytes < 1024 * 1024:
        return f'{size_bytes / 1024:.1f} KB'
    return f'{size_bytes / (1024 * 1024):.1f} MB'


def save_upload_file(file_obj, _folder=None) -> tuple:
    """
    Upload a file to Cloudflare R2.

    Args:
        file_obj: werkzeug FileStorage object from request.files
        _folder:  ignored (kept for API compatibility with old code)

    Returns:
        (stored_filename, file_size_bytes)
        stored_filename is the R2 object key (unique uuid-based name)
    """
    original_name = file_obj.filename
    ext = get_file_type(original_name)
    stored_name = f"{uuid.uuid4().hex}.{ext}"   # e.g. "a3f9...b2.pdf"

    # Read file into memory to get size and upload
    file_obj.seek(0)
    file_bytes = file_obj.read()
    file_size  = len(file_bytes)

    content_type_map = {
        'pdf':  'application/pdf',
        'doc':  'application/msword',
        'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        'ppt':  'application/vnd.ms-powerpoint',
        'pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
        'xls':  'application/vnd.ms-excel',
        'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        'txt':  'text/plain',
        'jpg':  'image/jpeg',
        'jpeg': 'image/jpeg',
        'png':  'image/png',
        'gif':  'image/gif',
        'webp': 'image/webp',
    }
    content_type = content_type_map.get(ext, 'application/octet-stream')

    import io
    _get_r2_client().upload_fileobj(
        io.BytesIO(file_bytes),
        _bucket(),
        stored_name,
        ExtraArgs={
            'ContentType':        content_type,
            'ContentDisposition': f'inline; filename="{original_name}"',
        }
    )

    return stored_name, file_size


def delete_upload_file(stored_name: str, _folder=None) -> None:
    """
    Delete a file from Cloudflare R2.

    Args:
        stored_name: the R2 object key (uuid-based filename)
        _folder:     ignored (kept for API compatibility)
    """
    if not stored_name:
        return
    try:
        _get_r2_client().delete_object(Bucket=_bucket(), Key=stored_name)
    except Exception as e:
        # Log but don't raise — a missing file shouldn't crash a delete route
        print(f'[R2] Warning: could not delete {stored_name}: {e}')


def get_file_public_url(stored_name: str) -> str:
    """Return the public URL for a stored file."""
    base = _public_url_base()
    if not base:
        raise RuntimeError('R2_PUBLIC_URL not set in environment.')
    return f'{base}/{stored_name}'


def get_file_icon(file_type: str) -> str:
    """Font Awesome class for a given file extension."""
    icons = {
        'pdf':  'fa-file-pdf',
        'doc':  'fa-file-word',  'docx': 'fa-file-word',
        'ppt':  'fa-file-powerpoint', 'pptx': 'fa-file-powerpoint',
        'xls':  'fa-file-excel', 'xlsx': 'fa-file-excel',
        'txt':  'fa-file-alt',
        'jpg':  'fa-file-image', 'jpeg': 'fa-file-image',
        'png':  'fa-file-image', 'gif':  'fa-file-image',
    }
    return icons.get((file_type or '').lower(), 'fa-file')