from datetime import datetime
from flask import render_template, request, jsonify, session
from app import db
from app.models.organisasi import Pegawai, UnitKerja
from app.models.master_absensi import JamKerjaShift
from app.models.siaga import MasterFungsionalSiaga, JadwalSiaga


def data_siaga_absensi_kehadiran():
    unit_kerja_list = UnitKerja.query.filter_by(is_aktif=True).order_by(UnitKerja.nama_unit.asc()).all()
    shift_list = (
        JamKerjaShift.query.filter_by(jenis_jadwal='piket_siaga', is_aktif=True)
        .order_by(JamKerjaShift.kode_shift.asc())
        .all()
    )
    return render_template(
        'pages/dashboard_2/Data_Siaga_Absensi_Kehadiran.html',
        unit_kerja_list=unit_kerja_list,
        shift_list=shift_list,
    )


def api_absensi_kehadiran_get():
    try:
        tgl_str = request.args.get('tgl', datetime.now().strftime('%Y-%m-%d'))
        unit_kerja_id = request.args.get('unit_kerja_id', '')
        shift = request.args.get('shift', '')

        try:
            tgl_date = datetime.strptime(tgl_str, '%Y-%m-%d').date()
        except ValueError:
            return jsonify({'error': 'Format tanggal tidak valid', 'data': []})

        query = (
            db.session.query(JadwalSiaga, Pegawai, UnitKerja)
            .join(Pegawai, JadwalSiaga.pegawai_id == Pegawai.id)
            .join(UnitKerja, JadwalSiaga.unit_kerja_id == UnitKerja.id)
            .filter(JadwalSiaga.tgl_siaga == tgl_date, JadwalSiaga.status_code != 0)
        )
        if shift:
            query = query.filter(JadwalSiaga.kode_shift == shift)
        if unit_kerja_id and str(unit_kerja_id).isdigit():
            query = query.filter(JadwalSiaga.unit_kerja_id == int(unit_kerja_id))

        results = query.order_by(JadwalSiaga.tgl_siaga, JadwalSiaga.kode_shift).all()

        data = []
        for i, (jadwal, peg, unit) in enumerate(results, 1):
            pengganti_flag = 1 if jadwal.pegawai_pengganti_id else 0
            data.append({
                'no': i,
                'nip': peg.nip,
                'nama': peg.nama if peg else '-',
                'activity_date': jadwal.tgl_siaga.strftime('%d-%m-%Y') if jadwal.tgl_siaga else '',
                'fungsional': jadwal.fungsional or '',
                'fungsional_ket': jadwal.fungsional or '',
                'unit_kerja': unit.nama_unit if unit else '',
                'guid_log': str(jadwal.id),
                'status_id': jadwal.status_code,
                'status': 'Hadir' if jadwal.status_code == 3 else ('Tidak Hadir' if jadwal.status_code == -1 else 'Belum'),
                'bg_status': '',
                'shift': jadwal.kode_shift or '',
                'shift_1': 1 if jadwal.hadir_shift_1 else 0,
                'shift_2': 1 if jadwal.hadir_shift_2 else 0,
                'pengganti': pengganti_flag,
                'status_trx': jadwal.alasan_perubahan or '-',
                'update_by': jadwal.updated_by or '',
                'update_date': jadwal.updated_at.strftime('%d/%m/%Y %H:%M') if jadwal.updated_at else '',
            })

        return jsonify({'success': True, 'data': data, 'total': len(data)})
    except Exception:
        import traceback
        traceback.print_exc()
        return jsonify({'error': 'Gagal memuat data kehadiran siaga', 'data': []})


def api_absensi_kehadiran_update():
    try:
        data = request.get_json(silent=True) or {}
        guid_log = str(data.get('guid_log', '')).strip()
        shift1 = bool(data.get('shift1', False))
        shift2 = bool(data.get('shift2', False))

        if not guid_log or not guid_log.isdigit():
            return jsonify({'error': 'ID Jadwal tidak valid'})

        jadwal = JadwalSiaga.query.get(int(guid_log))
        if not jadwal:
            return jsonify({'error': 'Data tidak ditemukan'})

        jadwal.status_code = 3 if (shift1 or shift2) else -1
        jadwal.hadir_shift_1 = shift1
        jadwal.hadir_shift_2 = shift2
        jadwal.tgl_closing = jadwal.tgl_siaga
        jadwal.updated_by = session.get('nip', 'admin')
        db.session.commit()
        return jsonify({'success': True, 'message': 'Update kehadiran berhasil'})
    except Exception:
        db.session.rollback()
        import traceback
        traceback.print_exc()
        return jsonify({'error': 'Gagal mengupdate kehadiran'})


def data_siaga_cetak_daftar_lembur_siaga():
    return render_template('pages/dashboard_2/Data_Siaga_Cetak_Daftar_Lembur_Siaga.html')


def data_siaga_cetak_rekap_siaga():
    return render_template('pages/dashboard_2/Data_Siaga_Cetak_Rekap_Siaga.html')


def data_siaga_cetak_uang_siaga():
    return render_template('pages/dashboard_2/Data_Siaga_Cetak_Uang_Siaga.html')


def data_siaga_jadwal_ulang():
    return render_template('pages/dashboard_2/Data_Siaga_Jadwal_Ulang.html')


def api_rejadwal_siaga_get_jadwal():
    try:
        unit_kerja_id = request.args.get('unit_kerja_id', '')
        tgl = request.args.get('tgl', '')
        shift = request.args.get('shift', '')

        if not unit_kerja_id or not tgl or not shift or not str(unit_kerja_id).isdigit():
            return jsonify({'success': False, 'error': 'Unit, Tanggal, dan Shift harus diisi'})

        tgl_date = datetime.strptime(tgl, '%Y-%m-%d').date()

        base_rows = (
            db.session.query(JadwalSiaga, Pegawai, UnitKerja)
            .join(Pegawai, JadwalSiaga.pegawai_id == Pegawai.id)
            .join(UnitKerja, JadwalSiaga.unit_kerja_id == UnitKerja.id)
            .filter(
                JadwalSiaga.tgl_siaga == tgl_date,
                JadwalSiaga.unit_kerja_id == int(unit_kerja_id),
                JadwalSiaga.kode_shift == shift,
            )
            .all()
        )
        if not base_rows:
            return jsonify({'success': False, 'error': 'Jadwal tidak ditemukan'})

        jadwal_data = []
        rollback_data = []
        for idx, (jadwal, peg, unit) in enumerate(base_rows, 1):
            if jadwal.status_code == 0 and (jadwal.alasan_perubahan or '') == 'Delete Rejadwal':
                rollback_data.append({
                    'no': len(rollback_data) + 1,
                    'id_backup': jadwal.id,
                    'guid_log_backup': str(jadwal.id),
                    'guid_log': str(jadwal.tim_siaga_id or jadwal.id),
                    'nip': peg.nip,
                    'nama': peg.nama,
                    'fungsional': jadwal.fungsional,
                    'shift': jadwal.kode_shift,
                    'act_date': jadwal.tgl_siaga.strftime('%Y.%m.%d'),
                })
            else:
                status_text = 'Hadir' if jadwal.status_code == 3 else ('Pending' if jadwal.status_code == 2 else 'Batal')
                jadwal_data.append({
                    'no': idx,
                    'guid_log': str(jadwal.id),
                    'nip': peg.nip,
                    'nama': peg.nama,
                    'fungsional': jadwal.fungsional,
                    'status_id': jadwal.status_code,
                    'status': status_text,
                    'bg_status': '',
                    'unit_kerja': unit.nama_unit,
                    'shift': jadwal.kode_shift,
                    'act_date': jadwal.tgl_siaga.strftime('%Y.%m.%d'),
                    'status_trx': jadwal.alasan_perubahan or '-',
                    'pengganti': '1' if jadwal.pegawai_pengganti_id else '0',
                })

        tim_id = base_rows[0][0].tim_siaga_id or base_rows[0][0].id
        return jsonify({
            'success': True,
            'guid_log': str(tim_id),
            'jadwal': jadwal_data,
            'rollback': rollback_data,
        })
    except Exception:
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': 'Gagal memuat jadwal ulang'})


def _find_jadwal_by_payload(data):
    guid_log = str(data.get('guid_log', '')).strip()
    nip = str(data.get('nip', '')).strip()
    act_date = str(data.get('act_date', '')).strip()
    shift = str(data.get('shift', '')).strip()

    if guid_log.isdigit():
        jadwal = JadwalSiaga.query.get(int(guid_log))
        if jadwal:
            return jadwal

    if nip and act_date:
        tgl_obj = datetime.strptime(act_date.replace('.', '-'), '%Y-%m-%d').date()
        peg = Pegawai.query.filter_by(nip=nip).first()
        if peg:
            q = JadwalSiaga.query.filter_by(pegawai_id=peg.id, tgl_siaga=tgl_obj)
            if shift:
                q = q.filter_by(kode_shift=shift)
            return q.first()
    return None


def api_rejadwal_siaga_delete_personil():
    try:
        data = request.get_json(silent=True) or {}
        jadwal = _find_jadwal_by_payload(data)
        if not jadwal:
            return jsonify({'success': False, 'error': 'Data tidak ditemukan'})

        jadwal.status_code = 0
        jadwal.alasan_perubahan = 'Delete Rejadwal'
        jadwal.updated_by = session.get('nip', 'admin')
        db.session.commit()
        return jsonify({'success': True, 'message': f"Personil {data.get('nip', '')} berhasil dihapus"})
    except Exception:
        db.session.rollback()
        return jsonify({'success': False, 'error': 'Gagal menghapus personil'})


def api_rejadwal_siaga_cancel_request():
    try:
        data = request.get_json(silent=True) or {}
        jadwal = _find_jadwal_by_payload(data)
        if not jadwal:
            return jsonify({'success': False, 'error': 'Data tidak ditemukan'})

        jadwal.status_code = 2
        jadwal.alasan_perubahan = '-'
        jadwal.updated_by = session.get('nip', 'admin')
        db.session.commit()
        return jsonify({'success': True, 'message': 'Request berhasil dicancel'})
    except Exception:
        db.session.rollback()
        return jsonify({'success': False, 'error': 'Gagal cancel request'})


def api_rejadwal_siaga_batal_piket():
    try:
        data = request.get_json(silent=True) or {}
        jadwal = _find_jadwal_by_payload(data)
        if not jadwal:
            return jsonify({'success': False, 'error': 'Data tidak ditemukan'})

        jadwal.status_code = 0
        jadwal.updated_by = session.get('nip', 'admin')
        db.session.commit()
        return jsonify({'success': True, 'message': 'Piket berhasil dibatalkan'})
    except Exception:
        db.session.rollback()
        return jsonify({'success': False, 'error': 'Gagal membatalkan piket'})


def api_rejadwal_siaga_ubah_status():
    return api_rejadwal_siaga_cancel_request()


def api_rejadwal_siaga_rollback():
    try:
        data = request.get_json(silent=True) or {}
        backup_id = str(data.get('guid_log_backup') or data.get('id_backup') or '').strip()
        if not backup_id or not backup_id.isdigit():
            return jsonify({'success': False, 'error': 'Data tidak lengkap'})

        jadwal = JadwalSiaga.query.get(int(backup_id))
        if not jadwal:
            return jsonify({'success': False, 'error': 'Data backup tidak ditemukan'})

        jadwal.status_code = 2
        jadwal.alasan_perubahan = None
        jadwal.updated_by = session.get('nip', 'admin')
        db.session.commit()
        return jsonify({'success': True, 'message': 'Rollback berhasil'})
    except Exception:
        db.session.rollback()
        return jsonify({'success': False, 'error': 'Gagal melakukan rollback'})


def api_rejadwal_siaga_get_fungsional():
    try:
        rows = MasterFungsionalSiaga.query.order_by(MasterFungsionalSiaga.urut_fungsional.asc()).all()
        return jsonify({'success': True, 'data': [r.kode_fungsional for r in rows]})
    except Exception:
        return jsonify({'success': False, 'data': []})


def api_rejadwal_siaga_get_shift():
    try:
        rows = (
            JamKerjaShift.query.filter_by(jenis_jadwal='piket_siaga', is_aktif=True)
            .order_by(JamKerjaShift.kode_shift.asc())
            .all()
        )
        return jsonify({'success': True, 'data': [{'id': s.kode_shift, 'nama': s.nama_shift} for s in rows]})
    except Exception:
        return jsonify({'success': False, 'data': []})


def api_rejadwal_siaga_add_personil():
    try:
        data = request.get_json(silent=True) or {}
        nip = str(data.get('nip', '')).strip()
        fungsional = str(data.get('fungsional', 'Rescuer')).strip() or 'Rescuer'
        unit_kerja_id = data.get('unit_kerja_id', '')
        tgl = str(data.get('tgl', '')).strip()
        shift = str(data.get('shift', '1')).strip() or '1'

        if not nip or not tgl:
            return jsonify({'success': False, 'error': 'Data tidak lengkap'})

        tgl_date = datetime.strptime(tgl, '%Y-%m-%d').date()
        pegawai = Pegawai.query.filter_by(nip=nip).first()
        if not pegawai:
            return jsonify({'success': False, 'error': 'Pegawai tidak ditemukan'})

        final_unit_id = int(unit_kerja_id) if str(unit_kerja_id).isdigit() else pegawai.unit_kerja_id
        existing = JadwalSiaga.query.filter_by(
            pegawai_id=pegawai.id,
            tgl_siaga=tgl_date,
            kode_shift=shift,
        ).first()
        if existing and existing.status_code != 0:
            return jsonify({'success': False, 'error': f'Personil {nip} sudah ada di jadwal ini'})

        if existing:
            existing.status_code = 2
            existing.fungsional = fungsional
            existing.unit_kerja_id = final_unit_id
            existing.alasan_perubahan = None
            existing.updated_by = session.get('nip', 'admin')
        else:
            db.session.add(
                JadwalSiaga(
                    unit_kerja_id=final_unit_id,
                    pegawai_id=pegawai.id,
                    tgl_siaga=tgl_date,
                    kode_shift=shift,
                    fungsional=fungsional,
                    status_code=2,
                    perihal=f'Jadwal Piket TIM Siaga {tgl_date.strftime("%b-%Y")}',
                    updated_by=session.get('nip', 'admin'),
                )
            )
        db.session.commit()
        return jsonify({'success': True, 'message': f'Personil {nip} berhasil ditambahkan ke jadwal'})
    except Exception:
        db.session.rollback()
        return jsonify({'success': False, 'error': 'Gagal menambah personil'})


def data_siaga_membuat_jadwal_piket_siaga():
    return render_template('pages/dashboard_2/Data_Siaga_Membuat_Jadwal_Piket_Siaga.html')
