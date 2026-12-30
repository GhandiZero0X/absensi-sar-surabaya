# controllers/dashboard_3PengajuanController.py
import os
import uuid
from datetime import date, datetime
from flask import current_app, jsonify, render_template, request
from werkzeug.utils import secure_filename
from app import db
from app.controllers.dashboard_3HomeController import get_active_pegawai
from app.models.absensi import KetidakhadiranDinas
from app.models.kinerja import MasterButirKegiatan, SkpPegawai
from app.utils.security import get_current_actor, safe_error_response, validate_document_upload
from app.services.datetime_service import jakarta_today


def pengajuan_skp():
    peg, atasan = get_active_pegawai()
    butir_list = []
    if peg and peg.jabatan_id:
        butir_list = MasterButirKegiatan.query.filter_by(jabatan_id=peg.jabatan_id).order_by(MasterButirKegiatan.kode_item.asc()).all()
    if not butir_list:
        butir_list = MasterButirKegiatan.query.order_by(MasterButirKegiatan.kode_item.asc()).limit(100).all()
    return render_template('pages/dashboard_3/Pengajuan_SKP.html', pegawai=peg, atasan=atasan, butir_list=butir_list)


def pengajuan_absensi():
    peg, atasan = get_active_pegawai()
    return render_template('pages/dashboard_3/Pengajuan_Absensi.html', pegawai=peg, atasan=atasan)


def api_kinerja_pengajuan_absensi_list():
    try:
        peg, _ = get_active_pegawai()
        if not peg:
            return jsonify({'success': True, 'data': []})
        rows = (
            KetidakhadiranDinas.query.filter_by(pegawai_id=peg.id)
            .order_by(KetidakhadiranDinas.tgl_awal.desc(), KetidakhadiranDinas.id.desc())
            .limit(100)
            .all()
        )
        return jsonify({
            'success': True,
            'data': [
                {
                    'id': r.id,
                    'kategori': r.kategori,
                    'sub_jenis': r.sub_jenis or '-',
                    'tgl_awal': r.tgl_awal.isoformat() if r.tgl_awal else '',
                    'tgl_akhir': r.tgl_akhir.isoformat() if r.tgl_akhir else '',
                    'keterangan': r.keterangan or '-',
                    'no_surat': r.no_surat or '-',
                    'lampiran_path': r.lampiran_path or '',
                    'status': 'Terverifikasi' if r.pendukung_valid else 'Menunggu Verifikasi',
                }
                for r in rows
            ],
        })
    except Exception as e:
        return safe_error_response('Gagal memuat riwayat pengajuan absensi.', 500, exc=e, extra={'data': []})


def api_kinerja_pengajuan_absensi_save():
    try:
        peg, _ = get_active_pegawai()
        if not peg:
            return jsonify({'success': False, 'error': 'Akun ini tidak terhubung dengan data pegawai.'}), 404

        if request.content_type and 'multipart/form-data' in request.content_type:
            kategori = (request.form.get('kategori') or '').strip()
            tgl_awal_raw = (request.form.get('tgl_awal') or '').strip()
            tgl_akhir_raw = (request.form.get('tgl_akhir') or '').strip()
            keterangan = (request.form.get('keterangan') or '').strip()
            no_surat = (request.form.get('no_surat') or '').strip()
            file = request.files.get('file')
        else:
            data = request.get_json(silent=True) or {}
            kategori = (data.get('kategori') or '').strip()
            tgl_awal_raw = (data.get('tgl_awal') or '').strip()
            tgl_akhir_raw = (data.get('tgl_akhir') or '').strip()
            keterangan = (data.get('keterangan') or '').strip()
            no_surat = (data.get('no_surat') or '').strip()
            file = None

        if kategori not in ('Sakit', 'Cuti', 'Ijin', 'DinasLuar', 'WFH'):
            return jsonify({'success': False, 'error': 'Kategori harus Sakit, Cuti, Ijin, DinasLuar, atau WFH.'}), 400
        if not tgl_awal_raw:
            return jsonify({'success': False, 'error': 'Tanggal awal wajib diisi.'}), 400

        tgl_awal = datetime.strptime(tgl_awal_raw, '%Y-%m-%d').date()
        tgl_akhir = datetime.strptime(tgl_akhir_raw, '%Y-%m-%d').date() if tgl_akhir_raw else tgl_awal
        if tgl_akhir < tgl_awal:
            return jsonify({'success': False, 'error': 'Tanggal akhir tidak boleh sebelum tanggal awal.'}), 400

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

        row = KetidakhadiranDinas(
            pegawai_id=peg.id,
            kategori=kategori,
            sub_jenis=kategori.upper(),
            tgl_awal=tgl_awal,
            tgl_akhir=tgl_akhir,
            keterangan=keterangan or f'Pengajuan {kategori}',
            no_surat=no_surat or None,
            lampiran_path=lampiran_path,
            pendukung_valid=False,
            updated_by=get_current_actor(),
        )
        db.session.add(row)
        db.session.commit()
        return jsonify({'success': True, 'message': 'Pengajuan absensi berhasil dikirim.', 'id': row.id})
    except ValueError:
        return jsonify({'success': False, 'error': 'Format tanggal harus YYYY-MM-DD.'}), 400
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal menyimpan pengajuan absensi.', 500, exc=e)


def api_kinerja_skp_list():
    try:
        peg, _ = get_active_pegawai()
        if not peg:
            return jsonify({'success': True, 'data': []})
        tahun = request.args.get('tahun', type=int)
        q = SkpPegawai.query.filter_by(pegawai_id=peg.id)
        if tahun:
            q = q.filter_by(tahun=tahun)
        rows = q.order_by(SkpPegawai.tahun.desc(), SkpPegawai.id.desc()).all()
        return jsonify({
            'success': True,
            'data': [
                {
                    'id': r.id,
                    'tahun': r.tahun,
                    'tgl_mulai': r.tgl_mulai.isoformat() if r.tgl_mulai else '',
                    'deskripsi': r.deskripsi,
                    'target_ak': float(r.target_ak or 0),
                    'target_qty': float(r.target_qty or 0),
                    'satuan_qty': r.satuan_qty or '-',
                    'target_mutu': float(r.target_mutu or 0),
                    'status': r.status,
                    'penilai': r.penilai.nama if r.penilai else '-',
                }
                for r in rows
            ],
        })
    except Exception as e:
        return safe_error_response('Gagal memuat data SKP.', 500, exc=e, extra={'data': []})


def api_kinerja_skp_save():
    try:
        peg, atasan = get_active_pegawai()
        if not peg:
            return jsonify({'success': False, 'error': 'Akun ini tidak terhubung dengan data pegawai.'}), 404

        data = request.get_json(silent=True) or {}
        tahun = int(data.get('tahun') or jakarta_today().year)
        tgl_mulai_raw = (data.get('tgl_mulai') or f'{tahun}-01-01').strip()
        deskripsi = (data.get('deskripsi') or '').strip()
        butir_id = data.get('butir_kegiatan_id')
        target_ak = float(data.get('target_ak') or 0)
        target_qty = float(data.get('target_qty') or 1)
        satuan_qty = (data.get('satuan_qty') or 'Kegiatan').strip()
        target_mutu = float(data.get('target_mutu') or 100)
        status = (data.get('status') or 'submitted').strip().lower()
        if status not in ('draft', 'submitted'):
            status = 'submitted'

        if not deskripsi:
            return jsonify({'success': False, 'error': 'Deskripsi target SKP wajib diisi.'}), 400

        row = SkpPegawai(
            pegawai_id=peg.id,
            penilai_id=atasan.id if atasan else None,
            butir_kegiatan_id=int(butir_id) if str(butir_id or '').isdigit() else None,
            tahun=tahun,
            tgl_mulai=datetime.strptime(tgl_mulai_raw, '%Y-%m-%d').date(),
            deskripsi=deskripsi,
            target_ak=target_ak,
            target_qty=target_qty,
            satuan_qty=satuan_qty,
            target_mutu=target_mutu,
            status=status,
        )
        db.session.add(row)
        db.session.commit()
        return jsonify({'success': True, 'message': 'Target SKP berhasil disimpan.', 'id': row.id})
    except ValueError:
        return jsonify({'success': False, 'error': 'Format angka/tanggal tidak valid.'}), 400
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal menyimpan SKP.', 500, exc=e)


def api_kinerja_skp_delete():
    try:
        peg, _ = get_active_pegawai()
        data = request.get_json(silent=True) or {}
        rec_id = data.get('id')
        if not peg or not rec_id or not str(rec_id).isdigit():
            return jsonify({'success': False, 'error': 'Parameter tidak valid.'}), 400
        row = SkpPegawai.query.filter_by(id=int(rec_id), pegawai_id=peg.id).first()
        if not row:
            return jsonify({'success': False, 'error': 'Data SKP tidak ditemukan.'}), 404
        if row.status == 'approved':
            return jsonify({'success': False, 'error': 'SKP yang sudah disetujui tidak dapat dihapus.'}), 400
        db.session.delete(row)
        db.session.commit()
        return jsonify({'success': True, 'message': 'Target SKP berhasil dihapus.'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal menghapus SKP.', 500, exc=e)
