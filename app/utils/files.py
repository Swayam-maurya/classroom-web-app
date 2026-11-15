import os
import uuid
import boto3
import re
from botocore.config import Config
from werkzeug.utils import secure_filename

# ── Allowed file types (NOW WITH AUDIO) ──────────────────────────────────────
ALLOWED_EXTENSIONS = {'pdf', 'doc', 'docx', 'ppt', 'pptx',
                      'txt', 'xls', 'xlsx', 'jpg', 'jpeg', 'png', 'gif', 'webp',
                      'webm', 'mp3', 'wav', 'm4a', 'ogg', 'pkt'}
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
    """Upload a file to Cloudflare R2."""
    original_name = file_obj.filename
    ext = get_file_type(original_name)
    stored_name = f"{uuid.uuid4().hex}.{ext}"

    # Read file into memory to get size and upload
    file_obj.seek(0)
    file_bytes = file_obj.read()
    file_size  = len(file_bytes)

    # Added Audio MIME types here!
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
        'webm': 'audio/webm',
        'mp3':  'audio/mpeg',
        'wav':  'audio/wav',
        'm4a':  'audio/mp4',
        'ogg':  'audio/ogg'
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
    """Delete a file from Cloudflare R2."""
    if not stored_name:
        return
    try:
        _get_r2_client().delete_object(Bucket=_bucket(), Key=stored_name)
    except Exception as e:
        print(f'[R2] Warning: could not delete {stored_name}: {e}')


def get_file_public_url(stored_name: str) -> str:
    """Return the public URL for a stored file."""
    base = _public_url_base()
    if not base:
        raise RuntimeError('R2_PUBLIC_URL not set in environment.')
    return f'{base}/{stored_name}'

def get_file_download_url(stored_name: str, original_name: str, expires_in: int = 300) -> str:
    """Return a temporary presigned R2 URL that forces browser download (attachment)."""
    clean_name = re.sub(r'["\\\r\n;]', '', original_name or '').strip() or stored_name
    return _get_r2_client().generate_presigned_url(
        ClientMethod='get_object',
        Params={
            'Bucket': _bucket(),
            'Key': stored_name,
            'ResponseContentDisposition': f'attachment; filename="{clean_name}"',
        },
        ExpiresIn=expires_in,
    )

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
        'webm': 'fa-file-audio', 'mp3':  'fa-file-audio', 'wav': 'fa-file-audio'
    }
    return icons.get((file_type or '').lower(), 'fa-file')