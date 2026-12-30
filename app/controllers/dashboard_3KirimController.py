# controllers/dashboard_3KirimController.py
import os
import uuid
from flask import current_app, jsonify, render_template, request, session, url_for
from app import db
from app.controllers.dashboard_3HomeController import get_active_pegawai
from app.models.konten import KritikSaran, MediaInformasi
from app.utils.security import get_current_actor, safe_error_response, validate_image_upload


def kirim_kritik_saran():
    peg, _ = get_active_pegawai()
    return render_template('pages/dashboard_3/Kirim_Kritik_Saran.html', pegawai=peg)


def kirim_forum_media_informasi():
    peg, _ = get_active_pegawai()
    return render_template('pages/dashboard_3/Kirim_Forum_Media_Informasi.html', pegawai=peg)


def api_kritik_saran_list():
    try:
        rows = KritikSaran.query.order_by(KritikSaran.created_at.desc()).limit(50).all()
        return jsonify({
            'success': True,
            'data': [
                {
                    'id': r.id,
                    'nama_pengirim': r.nama_pengirim,
                    'email': r.email or '-',
                    'instansi': r.instansi or 'Basarnas Surabaya',
                    'isi_saran': r.isi_saran,
                    'tanggal': r.created_at.strftime('%Y-%m-%d %H:%M') if r.created_at else '-',
                }
                for r in rows
            ],
        })
    except Exception as e:
        return safe_error_response('Gagal memuat kritik dan saran.', 500, exc=e, extra={'data': []})


def api_kritik_saran_save():
    try:
        peg, _ = get_active_pegawai()
        data = request.get_json(silent=True) or {}
        isi = (data.get('isi_saran') or '').strip()
        if not isi:
            return jsonify({'success': False, 'error': 'Isi kritik/saran wajib diisi.'}), 400

        row = KritikSaran(
            pegawai_id=peg.id if peg else None,
            nama_pengirim=(data.get('nama_pengirim') or (peg.nama if peg else session.get('nama', 'Pegawai'))).strip(),
            email=(data.get('email') or (peg.email if peg else '')).strip() or None,
            instansi=(data.get('instansi') or (peg.unit_kerja.nama_unit if peg and peg.unit_kerja else 'Basarnas Surabaya')).strip(),
            isi_saran=isi,
        )
        db.session.add(row)
        db.session.commit()
        return jsonify({'success': True, 'message': 'Kritik & saran berhasil dikirim.', 'id': row.id})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal mengirim kritik dan saran.', 500, exc=e)


def api_forum_media_list():
    try:
        rows = (
            MediaInformasi.query.filter_by(tipe='forum', is_aktif=True)
            .order_by(MediaInformasi.created_at.desc())
            .limit(50)
            .all()
        )
        return jsonify({
            'success': True,
            'data': [
                {
                    'id': r.id,
                    'judul': r.judul_file or '-',
                    'deskripsi': r.deskripsi,
                    'pic': r.pic or '-',
                    'gambar_url': url_for('static', filename=r.alamat) if (r.alamat and r.alamat != '-') else None,
                    'tanggal': r.created_at.strftime('%Y-%m-%d %H:%M') if r.created_at else '-',
                }
                for r in rows
            ],
        })
    except Exception as e:
        return safe_error_response('Gagal memuat forum media informasi.', 500, exc=e, extra={'data': []})


def api_forum_media_save():
    try:
        if request.content_type and 'multipart/form-data' in request.content_type:
            judul = (request.form.get('judul') or '').strip()
            deskripsi = (request.form.get('deskripsi') or '').strip()
            file = request.files.get('file')
        else:
            data = request.get_json(silent=True) or {}
            judul = (data.get('judul') or '').strip()
            deskripsi = (data.get('deskripsi') or '').strip()
            file = None

        if not deskripsi:
            return jsonify({'success': False, 'error': 'Deskripsi postingan forum wajib diisi.'}), 400

        alamat = '-'
        if file and file.filename:
            ok, ext, err = validate_image_upload(file, {'jpg', 'jpeg', 'png', 'webp'})
            if not ok:
                return jsonify({'success': False, 'error': err}), 400
            unique_name = f'{uuid.uuid4().hex}.{ext}'
            upload_dir = os.path.join(current_app.static_folder, 'dokumen_file', 'forum')
            os.makedirs(upload_dir, exist_ok=True)
            file.save(os.path.join(upload_dir, unique_name))
            alamat = f'dokumen_file/forum/{unique_name}'

        row = MediaInformasi(
            tipe='forum',
            judul_file=judul or 'Forum Media Informasi',
            deskripsi=deskripsi,
            pic=session.get('nama', 'Pegawai'),
            alamat=alamat,
            is_aktif=True,
            created_by=get_current_actor(),
        )
        db.session.add(row)
        db.session.commit()
        return jsonify({'success': True, 'message': 'Postingan forum berhasil dikirim.', 'id': row.id})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal mengirim postingan forum.', 500, exc=e)
