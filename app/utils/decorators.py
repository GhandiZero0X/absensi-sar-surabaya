# app/utils/decorators.py
from functools import wraps
from flask import abort, jsonify, redirect, request, session, url_for


def _is_api_request():
    """Tentukan apakah request harus menerima respons JSON (bukan redirect HTML)."""
    if request.path.startswith('/api/'):
        return True
    if request.is_json:
        return True
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return True
    if request.method in ('POST', 'PUT', 'PATCH', 'DELETE'):
        return True
    best = request.accept_mimetypes.best_match(['application/json', 'text/html'])
    return (
        best == 'application/json'
        and request.accept_mimetypes[best] > request.accept_mimetypes['text/html']
    )


def _unauthenticated_response():
    if _is_api_request():
        return jsonify({
            'success': False,
            'error': 'Autentikasi diperlukan. Silakan login terlebih dahulu.',
            'message': 'Autentikasi diperlukan. Silakan login terlebih dahulu.',
        }), 401
    return redirect(url_for('main.index'))


def _forbidden_response(message='Anda tidak memiliki hak akses untuk fitur ini.'):
    if _is_api_request():
        return jsonify({
            'success': False,
            'error': message,
            'message': message,
        }), 403
    abort(403, description=message)


def login_required(view_func):
    """
    Decorator untuk melindungi route admin/dashboard dan API.
    Mengembalikan HTTP 401 JSON untuk request API/AJAX, atau redirect ke home untuk halaman HTML.
    """
    @wraps(view_func)
    def wrapped_view(*args, **kwargs):
        if not session.get('logged_in'):
            return _unauthenticated_response()
        return view_func(*args, **kwargs)
    return wrapped_view


def role_required(*allowed_roles, max_level=None):
    """
    Decorator RBAC berbasis roles dan init_level pada session.
    Role 'superadmin' selalu diizinkan.
    """
    allowed_set = {str(r).strip().lower() for r in allowed_roles if r}

    def decorator(view_func):
        @wraps(view_func)
        def wrapped_view(*args, **kwargs):
            if not session.get('logged_in'):
                return _unauthenticated_response()

            user_roles = {str(r).strip().lower() for r in (session.get('roles') or [])}
            init_level = session.get('init_level', session.get('role_level', 99))

            if 'superadmin' in user_roles:
                return view_func(*args, **kwargs)

            if allowed_set and (user_roles & allowed_set):
                return view_func(*args, **kwargs)

            if max_level is not None and init_level is not None and init_level <= max_level:
                return view_func(*args, **kwargs)

            return _forbidden_response()
        return wrapped_view
    return decorator


def permission_required(modul, allowed_roles=None):
    """
    Decorator RBAC berbasis hak_akses modul pada session (dari UserRole).
    Role 'superadmin' dan akses modul 'ALL' selalu diizinkan.
    """
    target_modul = str(modul).strip().upper()
    role_filter = {str(r).strip().lower() for r in (allowed_roles or []) if r}

    def decorator(view_func):
        @wraps(view_func)
        def wrapped_view(*args, **kwargs):
            if not session.get('logged_in'):
                return _unauthenticated_response()

            user_roles = {str(r).strip().lower() for r in (session.get('roles') or [])}
            if 'superadmin' in user_roles:
                return view_func(*args, **kwargs)

            hak_akses = session.get('hak_akses') or []
            for entry in hak_akses:
                entry_modul = str(entry.get('modul', '')).strip().upper()
                entry_role = str(entry.get('role', '')).strip().lower()
                if entry_modul in ('ALL', target_modul):
                    if not role_filter or entry_role in role_filter:
                        return view_func(*args, **kwargs)

            return _forbidden_response(
                f'Anda tidak memiliki hak akses untuk modul {target_modul}.'
            )
        return wrapped_view
    return decorator
