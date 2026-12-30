from datetime import datetime, timezone
from flask import request, jsonify, session
from werkzeug.security import check_password_hash
from app import db
from app.models.auth import User
from app.models.organisasi import Pegawai


def login():
    data = request.get_json(silent=True) or {}
    nip = str(data.get('nip') or '').strip()
    password = str(data.get('password') or '').strip()
    remember = bool(data.get('remember', False))

    if not nip or not password:
        return jsonify({'success': False, 'message': 'NIP/Username dan Password wajib diisi.'}), 400

    user = User.query.filter_by(username=nip).first()
    if not user or not user.is_active:
        return jsonify({'success': False, 'message': 'Username atau password salah.'}), 401

    if not check_password_hash(user.password_hash, password):
        return jsonify({'success': False, 'message': 'Username atau password salah.'}), 401

    pegawai = user.pegawai
    if pegawai and pegawai.is_keluar:
        return jsonify({'success': False, 'message': 'Akun pegawai sudah non-aktif.'}), 403

    session.permanent = remember
    session['logged_in'] = True
    session['user_id'] = user.id
    session['nip'] = pegawai.nip if pegawai else user.username
    session['nama'] = pegawai.nama if pegawai else 'Administrator Sistem'
    session['jabatan'] = (
        pegawai.jabatan_ref.nama_jabatan
        if pegawai and pegawai.jabatan_ref
        else ('Superadmin' if not pegawai else '-')
    )
    session['roles'] = [ur.role.kode_role for ur in user.user_roles if ur.role]
    session['role_level'] = min(
        (ur.role.level for ur in user.user_roles if ur.role),
        default=10,
    )

    user.last_login_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.session.commit()

    return jsonify({
        'success': True,
        'message': 'Login berhasil.',
        'data': {
            'nip': session['nip'],
            'nama': session['nama'],
            'jabatan': session['jabatan'],
            'roles': session['roles'],
        },
    })


def logout():
    session.clear()
    return jsonify({'success': True, 'message': 'Logout berhasil.'})
