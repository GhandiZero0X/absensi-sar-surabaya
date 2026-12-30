import os
import threading
import time
from flask import current_app, jsonify, session


def get_current_actor(fallback=None):
    """Ambil NIP aktor dari session aktif (tidak mempercayai payload klien)."""
    return session.get('nip') or fallback


def sanitize_excel_cell(value):
    """Cegah Excel Formula Injection (CSV/DDE injection) pada nilai sel string."""
    if isinstance(value, str) and value and value[0] in ('=', '+', '-', '@', '\t', '\r'):
        return "'" + value
    return value


def safe_error_response(message='Terjadi kesalahan pada server.', status_code=500, exc=None, key='error', extra=None):
    """Catat detail error di server log dan kembalikan pesan aman ke klien."""
    if exc is not None:
        current_app.logger.exception('%s', message, exc_info=exc)
    payload = {'success': False, key: message}
    if key != 'message':
        payload['message'] = message
    if extra:
        payload.update(extra)
    return jsonify(payload), status_code


def _extract_extension(filename):
    if not filename or '.' not in filename:
        return ''
    return filename.rsplit('.', 1)[1].strip().lower()


def validate_image_upload(file_storage, allowed_extensions=None):
    """
    Validasi ekstensi, nama file non-ASCII, MIME header, dan magic bytes gambar.
    Mengembalikan tuple (is_valid, ext, error_message).
    """
    allowed = allowed_extensions or {'jpg', 'jpeg', 'png', 'webp'}
    raw_name = (getattr(file_storage, 'filename', '') or '').strip()
    if not raw_name:
        return False, '', 'File belum dipilih.'

    ext = _extract_extension(raw_name)
    if ext not in allowed:
        return False, '', 'File harus berformat jpg, jpeg, png, atau webp.'

    mimetype = (getattr(file_storage, 'mimetype', '') or '').lower()
    allowed_mimes = {
        'image/jpeg',
        'image/jpg',
        'image/pjpeg',
        'image/png',
        'image/webp',
        'application/octet-stream',
    }
    if mimetype and mimetype not in allowed_mimes:
        return False, '', 'Tipe MIME file tidak valid.'

    stream = file_storage.stream
    pos = stream.tell()
    header = stream.read(16)
    stream.seek(pos)

    if len(header) < 12:
        return False, '', 'File gambar tidak valid atau rusak.'

    detected_ext = None
    if header.startswith(b'\xff\xd8\xff'):
        detected_ext = 'jpg'
    elif header.startswith(b'\x89PNG\r\n\x1a\n'):
        detected_ext = 'png'
    elif header[:4] == b'RIFF' and header[8:12] == b'WEBP':
        detected_ext = 'webp'

    if detected_ext is None:
        return False, '', 'Isi file bukan gambar JPEG, PNG, atau WEBP yang valid.'

    if ext in ('jpg', 'jpeg') and detected_ext != 'jpg':
        return False, '', 'Isi file tidak sesuai dengan ekstensi JPEG.'
    if ext == 'png' and detected_ext != 'png':
        return False, '', 'Isi file tidak sesuai dengan ekstensi PNG.'
    if ext == 'webp' and detected_ext != 'webp':
        return False, '', 'Isi file tidak sesuai dengan ekstensi WEBP.'

    return True, detected_ext, None


def validate_document_upload(file_storage):
    """
    Validasi file lampiran dinas luar (PDF, JPG, JPEG, PNG, WEBP) via ekstensi & magic bytes.
    Mengembalikan tuple (is_valid, ext, error_message).
    """
    raw_name = (getattr(file_storage, 'filename', '') or '').strip()
    if not raw_name:
        return False, '', 'File belum dipilih.'

    ext = _extract_extension(raw_name)
    if ext == 'pdf':
        stream = file_storage.stream
        pos = stream.tell()
        header = stream.read(8)
        stream.seek(pos)
        if not header.startswith(b'%PDF-'):
            return False, '', 'Isi file bukan dokumen PDF yang valid.'
        return True, 'pdf', None

    return validate_image_upload(file_storage, {'jpg', 'jpeg', 'png', 'webp'})


class _LoginRateLimiter:
    """Pembatasan percobaan login sederhana berbasis IP & NIP (thread-safe)."""

    def __init__(self, max_attempts=5, window_seconds=900):
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._attempts = {}
        self._lock = threading.Lock()

    def _prune(self, key, now):
        cutoff = now - self.window_seconds
        entries = [ts for ts in self._attempts.get(key, []) if ts > cutoff]
        if entries:
            self._attempts[key] = entries
        else:
            self._attempts.pop(key, None)
        return entries

    def is_limited(self, keys):
        now = time.monotonic()
        with self._lock:
            for key in keys:
                if len(self._prune(key, now)) >= self.max_attempts:
                    return True
        return False

    def record_failure(self, keys):
        now = time.monotonic()
        with self._lock:
            for key in keys:
                entries = self._prune(key, now)
                entries.append(now)
                self._attempts[key] = entries

    def clear(self, keys):
        with self._lock:
            for key in keys:
                self._attempts.pop(key, None)

    def reset_all(self):
        with self._lock:
            self._attempts.clear()


login_rate_limiter = _LoginRateLimiter(
    max_attempts=int(os.getenv('LOGIN_MAX_ATTEMPTS', '5')),
    window_seconds=int(os.getenv('LOGIN_LOCKOUT_SECONDS', '900')),
)
