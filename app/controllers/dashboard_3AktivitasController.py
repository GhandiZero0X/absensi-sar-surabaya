# controllers/dashboard_3AktivitasController.py
import os
import uuid
from datetime import date, datetime
from flask import current_app, jsonify, render_template, request
from app import db
from app.controllers.dashboard_3HomeController import get_active_pegawai
from app.models.absensi import Absensi, KetidakhadiranDinas
from app.models.kinerja import BukuHarian, MasterButirKegiatan, SkpPegawai
from app.models.siaga import JadwalSiaga
from app.utils.security import get_current_actor, safe_error_response, validate_document_upload
from app.services.datetime_service import jakarta_now, jakarta_today


def _buku_harian_form_context(unsur):
    peg, atasan = get_active_pegawai()
    skp_list = SkpPegawai.query.filter_by(pegawai_id=peg.id).order_by(SkpPegawai.tahun.desc()).all() if peg else []
    butir_q = MasterButirKegiatan.query.filter_by(unsur=unsur)
    if peg and peg.jabatan_id:
        jab_butirs = butir_q.filter_by(jabatan_id=peg.jabatan_id).order_by(MasterButirKegiatan.kode_item.asc()).all()
        butir_list = jab_butirs if jab_butirs else butir_q.order_by(MasterButirKegiatan.kode_item.asc()).limit(100).all()
    else:
        butir_list = butir_q.order_by(MasterButirKegiatan.kode_item.asc()).limit(100).all()
    return {'pegawai': peg, 'atasan': atasan, 'skp_list': skp_list, 'butir_list': butir_list, 'unsur': unsur}


def aktifitasku_dashboard():
    peg, atasan = get_active_pegawai()
    return render_template('pages/dashboard_3/Aktifitasku_Dashboard.html', pegawai=peg, atasan=atasan)


def aktifitasku_buku_harian():
    peg, atasan = get_active_pegawai()
    return render_template('pages/dashboard_3/Aktifitasku_Buku_Harian.html', pegawai=peg, atasan=atasan)


def aktifitasku_buku_harian_baru_utama():
    return render_template('pages/dashboard_3/Aktifitasku_Buku_Harian_Baru_Utama.html', **_buku_harian_form_context('Utama'))


def aktifitasku_buku_harian_baru_tambahan():
    return render_template('pages/dashboard_3/Aktifitasku_Buku_Harian_Baru_Tambahan.html', **_buku_harian_form_context('Tambahan'))


def aktifitasku_buku_harian_baru_penunjang():
    return render_template('pages/dashboard_3/Aktifitasku_Buku_Harian_Baru_Penunjang.html', **_buku_harian_form_context('Penunjang'))


def aktifitasku_dupak():
    peg, atasan = get_active_pegawai()
    return render_template('pages/dashboard_3/Aktifitasku_Dupak.html', pegawai=peg, atasan=atasan)


def aktifitasku_skp():
    peg, atasan = get_active_pegawai()
    return render_template('pages/dashboard_3/Aktifitasku_SKP.html', pegawai=peg, atasan=atasan)


def aktifitasku_jadwal_piket():
    peg, atasan = get_active_pegawai()
    return render_template('pages/dashboard_3/Aktifitasku_Jadwal_Piket.html', pegawai=peg, atasan=atasan)


def aktifitasku_dinas_luar():
    peg, atasan = get_active_pegawai()
    return render_template('pages/dashboard_3/Aktifitasku_Dinas_Luar.html', pegawai=peg, atasan=atasan)


def aktifitasku_update_pendukung():
    peg, atasan = get_active_pegawai()
    return render_template('pages/dashboard_3/Aktifitasku_Update_Pendukung.html', pegawai=peg, atasan=atasan)


def api_aktifitasku_summary():
    try:
        peg, _ = get_active_pegawai()
        if not peg:
            return jsonify({'success': True, 'data': {'utama': 0, 'tambahan': 0, 'penunjang': 0, 'total_ak': 0, 'skp': 0, 'piket': 0, 'dinas_luar': 0}})
        bh_rows = BukuHarian.query.filter_by(pegawai_id=peg.id).all()
        return jsonify({
            'success': True,
            'data': {
                'utama': sum(1 for b in bh_rows if b.unsur == 'Utama'),
                'tambahan': sum(1 for b in bh_rows if b.unsur == 'Tambahan'),
                'penunjang': sum(1 for b in bh_rows if b.unsur == 'Penunjang'),
                'total_ak': round(sum(float(b.angka_kredit or 0) for b in bh_rows if b.status_approval == 'approved'), 4),
                'skp': SkpPegawai.query.filter_by(pegawai_id=peg.id).count(),
                'piket': JadwalSiaga.query.filter(JadwalSiaga.pegawai_id == peg.id, JadwalSiaga.status_code != 0).count(),
                'dinas_luar': KetidakhadiranDinas.query.filter_by(pegawai_id=peg.id, kategori='DinasLuar').count(),
            },
        })
    except Exception as e:
        return safe_error_response('Gagal memuat ringkasan aktifitasku.', 500, exc=e)


def api_buku_harian_list():
    try:
        peg, _ = get_active_pegawai()
        if not peg:
            return jsonify({'success': True, 'data': []})
        unsur = request.args.get('unsur', '').strip()
        q = BukuHarian.query.filter_by(pegawai_id=peg.id)
        if unsur in ('Utama', 'Tambahan', 'Penunjang'):
            q = q.filter_by(unsur=unsur)
        rows = q.order_by(BukuHarian.tgl_kegiatan.desc(), BukuHarian.id.desc()).limit(200).all()
        return jsonify({
            'success': True,
            'data': [
                {
                    'id': r.id,
                    'tgl_kegiatan': r.tgl_kegiatan.isoformat() if r.tgl_kegiatan else '',
                    'unsur': r.unsur,
                    'deskripsi': r.deskripsi,
                    'qty': float(r.qty or 0),
                    'satuan_qty': r.satuan_qty or '-',
                    'angka_kredit': float(r.angka_kredit or 0),
                    'status_approval': r.status_approval,
                    'catatan_atasan': r.catatan_atasan or '-',
                    'lampiran_path': r.lampiran_path or '',
                }
                for r in rows
            ],
        })
    except Exception as e:
        return safe_error_response('Gagal memuat buku harian.', 500, exc=e, extra={'data': []})


def api_buku_harian_save():
    try:
        peg, _ = get_active_pegawai()
        if not peg:
            return jsonify({'success': False, 'error': 'Akun ini tidak terhubung dengan data pegawai.'}), 404

        if request.content_type and 'multipart/form-data' in request.content_type:
            src = request.form
            file = request.files.get('file')
        else:
            src = request.get_json(silent=True) or {}
            file = None

        unsur = (src.get('unsur') or 'Utama').strip()
        if unsur not in ('Utama', 'Tambahan', 'Penunjang'):
            return jsonify({'success': False, 'error': 'Unsur harus Utama, Tambahan, atau Penunjang.'}), 400
        tgl_raw = (src.get('tgl_kegiatan') or jakarta_today().isoformat()).strip()
        deskripsi = (src.get('deskripsi') or '').strip()
        if not deskripsi:
            return jsonify({'success': False, 'error': 'Deskripsi kegiatan wajib diisi.'}), 400

        lampiran_path = None
        if file and file.filename:
            ok, ext, err = validate_document_upload(file)
            if not ok:
                return jsonify({'success': False, 'error': err}), 400
            unique_name = f'{uuid.uuid4().hex}.{ext}'
            upload_dir = os.path.join(current_app.static_folder, 'dokumen_file')
            os.makedirs(upload_dir, exist_ok=True)
            file.save(os.path.join(upload_dir, unique_name))
            lampiran_path = f'dokumen_file/{unique_name}'

        row = BukuHarian(
            pegawai_id=peg.id,
            skp_id=int(src['skp_id']) if str(src.get('skp_id') or '').isdigit() else None,
            butir_kegiatan_id=int(src['butir_kegiatan_id']) if str(src.get('butir_kegiatan_id') or '').isdigit() else None,
            tgl_kegiatan=datetime.strptime(tgl_raw, '%Y-%m-%d').date(),
            unsur=unsur,
            deskripsi=deskripsi,
            qty=float(src.get('qty') or 1),
            satuan_qty=(src.get('satuan_qty') or 'Kegiatan').strip(),
            angka_kredit=float(src.get('angka_kredit') or 0),
            lampiran_path=lampiran_path,
            status_approval='pending',
        )
        db.session.add(row)
        db.session.commit()
        return jsonify({'success': True, 'message': 'Catatan buku harian berhasil disimpan.', 'id': row.id})
    except ValueError:
        return jsonify({'success': False, 'error': 'Format angka/tanggal tidak valid.'}), 400
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal menyimpan buku harian.', 500, exc=e)


def api_buku_harian_delete():
    try:
        peg, _ = get_active_pegawai()
        data = request.get_json(silent=True) or {}
        rec_id = data.get('id')
        if not peg or not str(rec_id or '').isdigit():
            return jsonify({'success': False, 'error': 'Parameter tidak valid.'}), 400
        row = BukuHarian.query.filter_by(id=int(rec_id), pegawai_id=peg.id).first()
        if not row:
            return jsonify({'success': False, 'error': 'Data tidak ditemukan.'}), 404
        if row.status_approval == 'approved':
            return jsonify({'success': False, 'error': 'Kegiatan yang sudah disetujui tidak dapat dihapus.'}), 400
        db.session.delete(row)
        db.session.commit()
        return jsonify({'success': True, 'message': 'Kegiatan berhasil dihapus.'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal menghapus buku harian.', 500, exc=e)


def api_dupak_list():
    try:
        peg, _ = get_active_pegawai()
        if not peg:
            return jsonify({'success': True, 'data': [], 'total_ak': 0})
        tahun = request.args.get('tahun', type=int) or jakarta_today().year
        rows = (
            BukuHarian.query.filter(
                BukuHarian.pegawai_id == peg.id,
                BukuHarian.status_approval == 'approved',
                db.func.year(BukuHarian.tgl_kegiatan) == tahun,
            )
            .order_by(BukuHarian.unsur.asc(), BukuHarian.tgl_kegiatan.desc())
            .all()
        )
        data = [
            {
                'no': i,
                'tanggal': r.tgl_kegiatan.isoformat() if r.tgl_kegiatan else '',
                'unsur': r.unsur,
                'deskripsi': r.deskripsi,
                'qty': float(r.qty or 0),
                'satuan': r.satuan_qty or '-',
                'angka_kredit': float(r.angka_kredit or 0),
            }
            for i, r in enumerate(rows, 1)
        ]
        total_ak = round(sum(item['angka_kredit'] for item in data), 4)
        return jsonify({'success': True, 'tahun': tahun, 'total_ak': total_ak, 'data': data})
    except Exception as e:
        return safe_error_response('Gagal memuat rekap DUPAK.', 500, exc=e, extra={'data': []})


def api_jadwal_piket_saya():
    try:
        peg, _ = get_active_pegawai()
        if not peg:
            return jsonify({'success': True, 'data': []})
        periode = (request.args.get('periode') or '').strip()
        q = JadwalSiaga.query.filter(JadwalSiaga.pegawai_id == peg.id, JadwalSiaga.status_code != 0)
        if len(periode) >= 7:
            q = q.filter(db.func.year(JadwalSiaga.tgl_siaga) == int(periode[:4]), db.func.month(JadwalSiaga.tgl_siaga) == int(periode[5:7]))
        rows = q.order_by(JadwalSiaga.tgl_siaga.desc()).limit(100).all()
        return jsonify({
            'success': True,
            'data': [
                {
                    'no': i,
                    'tanggal': r.tgl_siaga.isoformat() if r.tgl_siaga else '',
                    'unit_kerja': r.unit_kerja.nama_unit if r.unit_kerja else '-',
                    'shift': r.kode_shift,
                    'fungsional': r.fungsional,
                    'status': 'Hadir' if r.status_code == 3 else ('Tidak Hadir' if r.status_code == -1 else 'Terjadwal'),
                }
                for i, r in enumerate(rows, 1)
            ],
        })
    except Exception as e:
        return safe_error_response('Gagal memuat jadwal piket.', 500, exc=e, extra={'data': []})


def api_dinas_luar_saya():
    try:
        peg, _ = get_active_pegawai()
        if not peg:
            return jsonify({'success': True, 'data': []})
        rows = (
            KetidakhadiranDinas.query.filter_by(pegawai_id=peg.id, kategori='DinasLuar')
            .order_by(KetidakhadiranDinas.tgl_awal.desc())
            .limit(100)
            .all()
        )
        return jsonify({
            'success': True,
            'data': [
                {
                    'no': i,
                    'no_surat': r.no_surat or '-',
                    'sub_jenis': r.sub_jenis or 'UMUM',
                    'tgl_awal': r.tgl_awal.isoformat() if r.tgl_awal else '',
                    'tgl_akhir': r.tgl_akhir.isoformat() if r.tgl_akhir else '',
                    'penempatan': r.penempatan or '-',
                    'keterangan': r.keterangan or '-',
                }
                for i, r in enumerate(rows, 1)
            ],
        })
    except Exception as e:
        return safe_error_response('Gagal memuat riwayat dinas luar.', 500, exc=e, extra={'data': []})


def api_pendukung_saya_list():
    try:
        peg, _ = get_active_pegawai()
        if not peg:
            return jsonify({'success': True, 'data': []})
        rows = (
            Absensi.query.filter(
                Absensi.pegawai_id == peg.id,
                db.or_(Absensi.total_tlm_menit > 0, Absensi.total_psw_menit < 0, Absensi.transaksi_in.in_(['Sakit', 'Alpa', 'Ijin'])),
            )
            .order_by(Absensi.tgl_kerja.desc())
            .limit(100)
            .all()
        )
        return jsonify({
            'success': True,
            'data': [
                {
                    'id': a.id,
                    'tgl_kerja': a.tgl_kerja.isoformat() if a.tgl_kerja else '',
                    'transaksi': a.transaksi_in or '-',
                    'tingkat_tlm': a.tingkat_tlm or '-',
                    'tingkat_psw': a.tingkat_psw or '-',
                    'keterangan': a.ket_in or '',
                    'pendukung_in': bool(a.pendukung_in),
                }
                for a in rows
            ],
        })
    except Exception as e:
        return safe_error_response('Gagal memuat daftar pendukung.', 500, exc=e, extra={'data': []})


def api_pendukung_saya_save():
    try:
        peg, _ = get_active_pegawai()
        if not peg:
            return jsonify({'success': False, 'error': 'Akun tidak terhubung ke pegawai.'}), 404
        abs_id = request.form.get('absensi_id') if (request.content_type and 'multipart/form-data' in request.content_type) else (request.get_json(silent=True) or {}).get('absensi_id')
        keterangan = (request.form.get('keterangan') if (request.content_type and 'multipart/form-data' in request.content_type) else (request.get_json(silent=True) or {}).get('keterangan') or '').strip()

        if not str(abs_id or '').isdigit():
            return jsonify({'success': False, 'error': 'ID Absensi tidak valid.'}), 400
        ab = Absensi.query.filter_by(id=int(abs_id), pegawai_id=peg.id).first()
        if not ab:
            return jsonify({'success': False, 'error': 'Data absensi tidak ditemukan.'}), 404

        file = request.files.get('file') if (request.content_type and 'multipart/form-data' in request.content_type) else None
        saved_note = keterangan
        if file and file.filename:
            ok, ext, err = validate_document_upload(file)
            if not ok:
                return jsonify({'success': False, 'error': err}), 400
            unique_name = f'{uuid.uuid4().hex}.{ext}'
            upload_dir = os.path.join(current_app.static_folder, 'dokumen_file')
            os.makedirs(upload_dir, exist_ok=True)
            file.save(os.path.join(upload_dir, unique_name))
            saved_note = f'{keterangan} [Lampiran: dokumen_file/{unique_name}]'.strip()

        ab.ket_in = (saved_note or ab.ket_in or 'Bukti pendukung diajukan')[:500]
        ab.updated_in_by = get_current_actor()
        ab.updated_in_at = jakarta_now()
        db.session.commit()
        return jsonify({'success': True, 'message': 'Bukti pendukung berhasil dikirim.'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal mengirim bukti pendukung.', 500, exc=e)
