from flask import request, jsonify, session
from flask_wtf.csrf import generate_csrf
from werkzeug.security import check_password_hash, generate_password_hash
from app import db
from app.models.auth import User
from app.services.datetime_service import utc_now
from app.utils.security import login_rate_limiter

# Dummy hash untuk menyamakan waktu proses saat NIP tidak ditemukan (mitigasi timing enumeration)
_DUMMY_PASSWORD_HASH = generate_password_hash('__dummy_timing_guard__')


def _build_rate_limit_keys(nip):
    ip = request.remote_addr or 'unknown'
    keys = [f'ip:{ip}']
    if nip:
        keys.append(f'ip_nip:{ip}:{nip.lower()}')
    return keys


def login():
    data = request.get_json(silent=True) or {}
    nip = str(data.get('nip') or '').strip()
    password = str(data.get('password') or '').strip()
    remember = bool(data.get('remember', False))

    if not nip or not password:
        return jsonify({'success': False, 'message': 'NIP/Username dan Password wajib diisi.'}), 400

    limit_keys = _build_rate_limit_keys(nip)
    if login_rate_limiter.is_limited(limit_keys):
        return jsonify({
            'success': False,
            'message': 'Terlalu banyak percobaan login gagal. Silakan coba lagi beberapa saat lagi.',
        }), 429

    # Batas gagal di session juga (lapisan tambahan per browser session)
    sess_attempts = int(session.get('login_failed_attempts', 0))
    if sess_attempts >= login_rate_limiter.max_attempts:
        return jsonify({
            'success': False,
            'message': 'Terlalu banyak percobaan login gagal. Silakan coba lagi beberapa saat lagi.',
        }), 429

    user = User.query.filter_by(username=nip).first()
    password_hash = user.password_hash if user else _DUMMY_PASSWORD_HASH
    password_ok = check_password_hash(password_hash, password)

    if not user or not password_ok:
        login_rate_limiter.record_failure(limit_keys)
        session['login_failed_attempts'] = sess_attempts + 1
        return jsonify({'success': False, 'message': 'NIP atau password salah.'}), 401

    pegawai = user.pegawai
    if not user.is_active or (pegawai and (pegawai.is_keluar or not pegawai.status_aktif_pegawai)):
        login_rate_limiter.record_failure(limit_keys)
        session['login_failed_attempts'] = sess_attempts + 1
        return jsonify({'success': False, 'message': 'Akun pegawai sudah non-aktif.'}), 403

    login_rate_limiter.clear(limit_keys)

    roles_list = [ur.role.kode_role for ur in user.user_roles if ur.role]
    init_level = min(
        (ur.role.level for ur in user.user_roles if ur.role),
        default=10,
    )
    primary_role = None
    if user.user_roles:
        sorted_ur = sorted(
            [ur for ur in user.user_roles if ur.role],
            key=lambda ur: ur.role.level,
        )
        if sorted_ur:
            primary_role = sorted_ur[0].role.kode_role

    hak_akses = [
        {
            'modul': ur.modul,
            'role': ur.role.kode_role,
            'level': ur.role.level,
            'unit_kerja_id': ur.unit_kerja_id,
        }
        for ur in user.user_roles
        if ur.role
    ]

    jabatan_label = (
        pegawai.jabatan_ref.nama_jabatan
        if pegawai and pegawai.jabatan_ref
        else ('Superadmin' if not pegawai else '-')
    )

    session.clear()
    session.permanent = remember
    session['logged_in'] = True
    session['user_id'] = user.id
    session['nip'] = pegawai.nip if pegawai else user.username
    session['nama'] = pegawai.nama if pegawai else 'Administrator Sistem'
    session['jabatan'] = jabatan_label
    session['unit_kerja_id'] = pegawai.unit_kerja_id if pegawai else None
    session['unit_kerja'] = (
        pegawai.unit_kerja.nama_unit
        if pegawai and pegawai.unit_kerja
        else 'Kantor Pencarian dan Pertolongan Surabaya'
    )
    session['roles'] = roles_list
    session['role'] = primary_role or 'pegawai'
    session['role_level'] = init_level
    session['init_level'] = init_level
    session['hak_akses'] = hak_akses
    new_csrf_token = generate_csrf()

    user.last_login_at = utc_now()
    db.session.commit()

    return jsonify({
        'success': True,
        'message': 'Login berhasil.',
        'csrf_token': new_csrf_token,
        'data': {
            'nip': session['nip'],
            'nama': session['nama'],
            'jabatan': session['jabatan'],
            'unit_kerja_id': session['unit_kerja_id'],
            'role': session['role'],
            'init_level': session['init_level'],
            'roles': session['roles'],
            'hak_akses': session['hak_akses'],
        },
    })


def logout():
    session.clear()
    return jsonify({'success': True, 'message': 'Logout berhasil.'})
