# controllers/dashboard_3ProfileController.py
import os
import uuid
from datetime import datetime
from flask import current_app, jsonify, render_template, request, url_for
from werkzeug.utils import secure_filename
from app import db
from app.controllers.dashboard_3HomeController import get_active_pegawai
from app.models.absensi import KetidakhadiranDinas
from app.models.kinerja import BukuHarian, SkpPegawai
from app.models.organisasi import RiwayatKepegawaian
from app.utils.security import get_current_actor, safe_error_response, validate_image_upload


def profile():
    """Render halaman Profil Pegawai dari database berdasarkan session['nip']."""
    peg, atasan = get_active_pegawai()
    riwayat_mutasi, riwayat_jabatan, riwayat_pangkat = [], [], []
    skp_list, dinas_list, prestasi_list = [], [], []
    if peg:
        riw = RiwayatKepegawaian.query.filter_by(pegawai_id=peg.id).order_by(RiwayatKepegawaian.tgl_berlaku.desc()).all()
        riwayat_mutasi = [r for r in riw if r.jenis_riwayat == 'mutasi_unit']
        riwayat_jabatan = [r for r in riw if r.jenis_riwayat == 'promosi_jabatan']
        riwayat_pangkat = [r for r in riw if r.jenis_riwayat == 'kenaikan_pangkat']
        skp_list = SkpPegawai.query.filter_by(pegawai_id=peg.id).order_by(SkpPegawai.tahun.desc()).limit(20).all()
        dinas_list = (
            KetidakhadiranDinas.query.filter_by(pegawai_id=peg.id, kategori='DinasLuar')
            .order_by(KetidakhadiranDinas.tgl_awal.desc())
            .limit(20)
            .all()
        )
        prestasi_list = (
            BukuHarian.query.filter_by(pegawai_id=peg.id, status_approval='approved')
            .order_by(BukuHarian.tgl_kegiatan.desc())
            .limit(20)
            .all()
        )

    return render_template(
        'pages/dashboard_3/Profile.html',
        pegawai=peg,
        atasan=atasan,
        riwayat_mutasi=riwayat_mutasi,
        riwayat_jabatan=riwayat_jabatan,
        riwayat_pangkat=riwayat_pangkat,
        skp_list=skp_list,
        dinas_list=dinas_list,
        prestasi_list=prestasi_list,
    )


def api_kinerja_profile_update():
    """Update biodata pribadi pegawai yang sedang login."""
    try:
        peg, _ = get_active_pegawai()
        if not peg:
            return jsonify({'success': False, 'error': 'Akun ini tidak terhubung dengan data pegawai.'}), 404

        data = request.get_json(silent=True) or {}
        for field in ('no_telp', 'email', 'alamat', 'kelurahan', 'kecamatan', 'kota', 'tempat_lahir', 'agama', 'status_perkawinan', 'no_ktp', 'no_npwp', 'hobi'):
            if field in data:
                setattr(peg, field, (str(data.get(field) or '')).strip() or None)

        tgl_lahir_raw = (data.get('tgl_lahir') or '').strip()
        if tgl_lahir_raw:
            try:
                peg.tgl_lahir = datetime.strptime(tgl_lahir_raw, '%Y-%m-%d').date()
            except ValueError:
                return jsonify({'success': False, 'error': 'Format tanggal lahir harus YYYY-MM-DD.'}), 400

        peg.updated_by = get_current_actor()
        db.session.commit()
        return jsonify({'success': True, 'message': 'Biodata profil berhasil diperbarui.', 'data': peg.to_dict()})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memperbarui profil.', 500, exc=e)


def api_kinerja_profile_upload_foto():
    """Upload foto profil pribadi dengan validasi magic bytes gambar."""
    peg, _ = get_active_pegawai()
    if not peg:
        return jsonify({'success': False, 'error': 'Akun ini tidak terhubung dengan data pegawai.'}), 404
    if 'file' not in request.files:
        return jsonify({'success': False, 'error': 'File foto wajib dipilih.'}), 400

    file = request.files['file']
    ok, ext, err = validate_image_upload(file, {'jpg', 'jpeg', 'png', 'webp'})
    if not ok:
        return jsonify({'success': False, 'error': err}), 400

    unique_name = f'{uuid.uuid4().hex}.{ext}'
    upload_dir = os.path.join(current_app.static_folder, 'dokumen_file', 'foto_user')
    os.makedirs(upload_dir, exist_ok=True)
    target = os.path.join(upload_dir, unique_name)
    try:
        file.save(target)
    except Exception as e:
        return safe_error_response('Gagal menyimpan foto profil.', 500, exc=e)

    rel_path = f'dokumen_file/foto_user/{unique_name}'
    peg.foto_path = rel_path
    peg.updated_by = get_current_actor()
    db.session.commit()
    return jsonify({
        'success': True,
        'message': 'Foto profil berhasil diperbarui.',
        'data': {
            'filename': secure_filename(file.filename or '') or unique_name,
            'foto_url': url_for('static', filename=rel_path),
        },
    })
