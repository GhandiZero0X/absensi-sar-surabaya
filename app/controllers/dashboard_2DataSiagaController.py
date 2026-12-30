from datetime import date, datetime, timedelta
from io import BytesIO
import uuid
from flask import render_template, request, jsonify, send_file, session
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from app import db
from app.models.organisasi import Pegawai, UnitKerja
from app.models.master_absensi import JamKerjaShift, MasterTunjangan
from app.models.siaga import (
    MasterFungsionalSiaga,
    JadwalSiaga,
    TimSiaga,
    TimSiagaAnggota,
    OtorisasiSiaga,
)
from app.utils.security import get_current_actor, safe_error_response, sanitize_excel_cell
from app.services.datetime_service import jakarta_now, jakarta_today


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
        tgl_str = request.args.get('tgl', jakarta_now().strftime('%Y-%m-%d'))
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
    except Exception as e:
        return safe_error_response('Gagal memuat data kehadiran siaga.', 500, exc=e, extra={'data': []})


def api_absensi_kehadiran_update():
    try:
        data = request.get_json(silent=True) or {}
        guid_log = str(data.get('guid_log', '')).strip()
        is_hadir_param = data.get('is_hadir')
        shift1 = bool(data.get('shift1', False))
        shift2 = bool(data.get('shift2', False))

        if not guid_log or not guid_log.isdigit():
            return jsonify({'success': False, 'error': 'ID Jadwal tidak valid'}), 400

        jadwal = JadwalSiaga.query.get(int(guid_log))
        if not jadwal:
            return jsonify({'success': False, 'error': 'Data tidak ditemukan'}), 404

        kode = (jadwal.kode_shift or '').strip().upper()
        if is_hadir_param is not None:
            hadir = bool(is_hadir_param)
            if hadir:
                if kode == '2':
                    shift1, shift2 = False, True
                elif kode == 'LONG':
                    shift1, shift2 = True, True
                else:
                    shift1, shift2 = True, False
            else:
                shift1, shift2 = False, False
            jadwal.status_code = 3 if hadir else -1
        else:
            jadwal.status_code = 3 if (shift1 or shift2) else -1

        jadwal.hadir_shift_1 = shift1
        jadwal.hadir_shift_2 = shift2
        jadwal.tgl_closing = jadwal.tgl_siaga
        jadwal.updated_by = get_current_actor()
        db.session.commit()
        return jsonify({'success': True, 'message': 'Update kehadiran berhasil'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal mengupdate kehadiran.', 500, exc=e)


def _siaga_units_and_shifts():
    units = UnitKerja.query.filter_by(is_aktif=True).order_by(
        UnitKerja.urut_report.asc(), UnitKerja.nama_unit.asc()
    ).all()
    shifts = JamKerjaShift.query.filter_by(jenis_jadwal='piket_siaga', is_aktif=True).order_by(
        JamKerjaShift.kode_shift.asc()
    ).all()
    return units, shifts


def data_siaga_cetak_daftar_lembur_siaga():
    units, shifts = _siaga_units_and_shifts()
    return render_template('pages/dashboard_2/Data_Siaga_Cetak_Daftar_Lembur_Siaga.html', unit_kerja_list=units, shift_list=shifts)


def data_siaga_cetak_rekap_siaga():
    units, shifts = _siaga_units_and_shifts()
    return render_template('pages/dashboard_2/Data_Siaga_Cetak_Rekap_Siaga.html', unit_kerja_list=units, shift_list=shifts)


def data_siaga_cetak_uang_siaga():
    units, shifts = _siaga_units_and_shifts()
    return render_template('pages/dashboard_2/Data_Siaga_Cetak_Uang_Siaga.html', unit_kerja_list=units, shift_list=shifts)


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
    except Exception as e:
        return safe_error_response('Gagal memuat jadwal ulang.', 500, exc=e)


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
        jadwal.updated_by = get_current_actor()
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
        jadwal.updated_by = get_current_actor()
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
        jadwal.updated_by = get_current_actor()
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
        jadwal.updated_by = get_current_actor()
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
            existing.updated_by = get_current_actor()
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
                    updated_by=get_current_actor(),
                )
            )
        db.session.commit()
        return jsonify({'success': True, 'message': f'Personil {nip} berhasil ditambahkan ke jadwal'})
    except Exception:
        db.session.rollback()
        return jsonify({'success': False, 'error': 'Gagal menambah personil'})


def api_rejadwal_siaga_reset():
    """Reset jadwal ulang pada tanggal/unit/shift tertentu (hapus pengganti & pulihkan jadwal aktif)."""
    try:
        data = request.get_json(silent=True) or {}
        unit_id = str(data.get('unit_kerja_id', '')).strip()
        tgl_str = str(data.get('tgl', '')).strip()
        shift = str(data.get('shift', '')).strip()

        if not unit_id.isdigit() or not tgl_str or not shift:
            return jsonify({'success': False, 'error': 'Unit Kerja, Tanggal, dan Shift wajib diisi.'}), 400

        tgl_date = datetime.strptime(tgl_str, '%Y-%m-%d').date()
        rows = JadwalSiaga.query.filter_by(
            unit_kerja_id=int(unit_id),
            tgl_siaga=tgl_date,
            kode_shift=shift,
        ).all()
        if not rows:
            return jsonify({'success': False, 'error': 'Jadwal tidak ditemukan.'}), 404

        actor = get_current_actor()
        for r in rows:
            r.pegawai_pengganti_id = None
            r.alasan_perubahan = None
            if r.status_code == 0:
                r.status_code = 2
            r.updated_by = actor
        db.session.commit()
        return jsonify({'success': True, 'message': f'{len(rows)} baris jadwal berhasil direset.'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal mereset jadwal ulang.', 500, exc=e)


def data_siaga_membuat_jadwal_piket_siaga():
    units, shifts = _siaga_units_and_shifts()
    return render_template(
        'pages/dashboard_2/Data_Siaga_Membuat_Jadwal_Piket_Siaga.html',
        unit_kerja_list=units,
        shift_list=shifts,
    )


def api_buat_jadwal_siaga_generate():
    """Generate jadwal piket siaga bulanan dari Master Tim Siaga secara bergilir."""
    try:
        data = request.get_json(silent=True) or {}
        periode = str(data.get('periode', '')).strip()
        unit_id_raw = str(data.get('unit_kerja_id', '')).strip()
        shift = str(data.get('shift', '')).strip()

        if len(periode) < 7 or not unit_id_raw.isdigit():
            return jsonify({'success': False, 'error': 'Periode (YYYY-MM) dan Unit Kerja wajib diisi.'}), 400

        tahun, bulan = int(periode[:4]), int(periode[5:7])
        unit_id = int(unit_id_raw)
        tgl_awal = date(tahun, bulan, 1)
        tgl_akhir = (date(tahun + 1, 1, 1) if bulan == 12 else date(tahun, bulan + 1, 1)) - timedelta(days=1)

        tim_q = TimSiaga.query.filter_by(unit_kerja_id=unit_id, is_aktif=True)
        if shift:
            tim_q = tim_q.filter_by(kode_shift=shift)
        tims = tim_q.filter_by(tahun_periode=tahun, bulan_periode=bulan).order_by(TimSiaga.no_urut_tim.asc()).all()
        if not tims:
            # Fallback ke tim aktif terakhir pada unit tersebut
            tims = tim_q.order_by(TimSiaga.tahun_periode.desc(), TimSiaga.bulan_periode.desc(), TimSiaga.no_urut_tim.asc()).all()
        if not tims:
            return jsonify({'success': False, 'error': 'Belum ada Master Tim Siaga untuk unit/shift tersebut.'}), 404

        actor = get_current_actor()
        created = 0
        cur = tgl_awal
        day_idx = 0
        while cur <= tgl_akhir:
            tim = tims[day_idx % len(tims)]
            anggota_list = TimSiagaAnggota.query.filter_by(tim_siaga_id=tim.id, is_aktif=True).all()
            for ag in anggota_list:
                exists = JadwalSiaga.query.filter_by(
                    pegawai_id=ag.pegawai_id,
                    tgl_siaga=cur,
                    kode_shift=tim.kode_shift,
                ).first()
                if not exists:
                    db.session.add(JadwalSiaga(
                        tim_siaga_id=tim.id,
                        unit_kerja_id=unit_id,
                        pegawai_id=ag.pegawai_id,
                        tgl_siaga=cur,
                        kode_shift=tim.kode_shift,
                        fungsional=ag.fungsional,
                        status_code=2,
                        perihal=f'Jadwal Piket TIM Siaga {cur.strftime("%b-%Y")}',
                        updated_by=actor,
                    ))
                    created += 1
            cur += timedelta(days=1)
            day_idx += 1

        # Pastikan pengajuan otorisasi Level 1 & Level 2 tersedia untuk periode ini
        if not OtorisasiSiaga.query.filter_by(unit_kerja_id=unit_id, bulan=bulan, tahun=tahun, level_oto=1).first():
            guid_oto = str(uuid.uuid4())
            unit = UnitKerja.query.get(unit_id)
            perihal = f'Jadwal Piket Siaga {unit.nama_unit if unit else unit_id} ({tahun}-{bulan:02d})'
            now_dt = jakarta_now()
            db.session.add(OtorisasiSiaga(
                guid_oto=guid_oto, unit_kerja_id=unit_id, trx='Jadwal Piket Siaga',
                bulan=bulan, tahun=tahun, level_oto=1, status_act=-1,
                approver_nip=actor, jabatan_approver='Kepala Seksi Operasi',
                perihal=perihal, keterangan='-', tgl_pengajuan=now_dt,
            ))
            db.session.add(OtorisasiSiaga(
                guid_oto=guid_oto, unit_kerja_id=unit_id, trx='Jadwal Piket Siaga',
                bulan=bulan, tahun=tahun, level_oto=2, status_act=-2,
                approver_nip=actor, jabatan_approver='Kepala Kantor',
                perihal=perihal, keterangan='-', tgl_pengajuan=now_dt,
            ))

        db.session.commit()
        return jsonify({'success': True, 'message': f'{created} jadwal piket berhasil digenerate untuk periode {periode}.', 'created': created})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal menggenerate jadwal piket siaga.', 500, exc=e)


def _export_siaga_excel(title, headers, rows_data, filename):
    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]
    ws.append(headers)
    fill = PatternFill(start_color='EB6831', end_color='EB6831', fill_type='solid')
    font = Font(color='FFFFFF', bold=True)
    for cell in ws[1]:
        cell.fill = fill
        cell.font = font
        cell.alignment = Alignment(horizontal='center')
    for row in rows_data:
        ws.append([sanitize_excel_cell(v) for v in row])
    for col_cells in ws.columns:
        max_len = max((len(str(c.value)) for c in col_cells if c.value is not None), default=10)
        ws.column_dimensions[col_cells[0].column_letter].width = min(max_len + 4, 45)
    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(
        buf,
        as_attachment=True,
        download_name=filename,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


def _query_jadwal_by_periode(periode, unit_id_raw, shift=''):
    tahun, bulan = int(periode[:4]), int(periode[5:7])
    tgl_awal = date(tahun, bulan, 1)
    tgl_akhir = (date(tahun + 1, 1, 1) if bulan == 12 else date(tahun, bulan + 1, 1)) - timedelta(days=1)
    q = (
        db.session.query(JadwalSiaga, Pegawai, UnitKerja)
        .join(Pegawai, JadwalSiaga.pegawai_id == Pegawai.id)
        .join(UnitKerja, JadwalSiaga.unit_kerja_id == UnitKerja.id)
        .filter(JadwalSiaga.tgl_siaga.between(tgl_awal, tgl_akhir), JadwalSiaga.status_code != 0)
    )
    if unit_id_raw and str(unit_id_raw).isdigit():
        q = q.filter(JadwalSiaga.unit_kerja_id == int(unit_id_raw))
    if shift:
        q = q.filter(JadwalSiaga.kode_shift == shift)
    return q.order_by(JadwalSiaga.tgl_siaga.asc(), Pegawai.nama.asc()).all(), tgl_awal, tgl_akhir


def api_cetak_rekap_siaga_export():
    try:
        periode = (request.args.get('periode') or jakarta_today().strftime('%Y-%m')).strip()
        unit_id = request.args.get('unit_kerja_id', '').strip()
        shift = request.args.get('shift', '').strip()
        rows, _, _ = _query_jadwal_by_periode(periode, unit_id, shift)
        data = [
            [
                i, r.tgl_siaga.strftime('%d-%m-%Y'), p.nip, p.nama, u.nama_unit,
                r.kode_shift, r.fungsional,
                'Hadir' if r.status_code == 3 else ('Tidak Hadir' if r.status_code == -1 else 'Terjadwal'),
            ]
            for i, (r, p, u) in enumerate(rows, 1)
        ]
        return _export_siaga_excel(
            'Rekap Siaga',
            ['No', 'Tanggal', 'NIP', 'Nama', 'Unit Kerja', 'Shift', 'Fungsional', 'Status'],
            data,
            f'Rekap_Siaga_{periode}.xlsx',
        )
    except Exception as e:
        return safe_error_response('Gagal export Rekap Siaga.', 500, exc=e)


def api_cetak_lembur_siaga_export():
    try:
        periode = (request.args.get('periode') or jakarta_today().strftime('%Y-%m')).strip()
        unit_id = request.args.get('unit_kerja_id', '').strip()
        shift = request.args.get('shift', '').strip()
        rows, _, _ = _query_jadwal_by_periode(periode, unit_id, shift)
        by_peg = {}
        for r, p, u in rows:
            entry = by_peg.setdefault(p.nip, {'nip': p.nip, 'nama': p.nama, 'unit': u.nama_unit, 'hari': 0, 'hadir': 0})
            entry['hari'] += 1
            if r.status_code == 3:
                entry['hadir'] += 1
        data = [
            [i, v['nip'], v['nama'], v['unit'], v['hari'], v['hadir'], v['hadir'] * 12]
            for i, v in enumerate(sorted(by_peg.values(), key=lambda x: x['nama']), 1)
        ]
        return _export_siaga_excel(
            'Daftar Lembur Siaga',
            ['No', 'NIP', 'Nama', 'Unit Kerja', 'Total Jadwal', 'Total Hadir', 'Estimasi Jam Siaga'],
            data,
            f'Daftar_Lembur_Siaga_{periode}.xlsx',
        )
    except Exception as e:
        return safe_error_response('Gagal export Daftar Lembur Siaga.', 500, exc=e)


def api_cetak_uang_siaga_export():
    try:
        periode = (request.args.get('periode') or jakarta_today().strftime('%Y-%m')).strip()
        unit_id = request.args.get('unit_kerja_id', '').strip()
        shift = request.args.get('shift', '').strip()
        rows, _, tgl_akhir = _query_jadwal_by_periode(periode, unit_id, shift)
        tarif_row = (
            MasterTunjangan.query.filter(
                MasterTunjangan.jenis_tunjangan == 'U.Siaga',
                MasterTunjangan.tgl_mulai <= tgl_akhir,
            )
            .order_by(MasterTunjangan.tgl_mulai.desc())
            .first()
        )
        tarif = float(tarif_row.nominal) if tarif_row else 0.0
        by_peg = {}
        for r, p, u in rows:
            entry = by_peg.setdefault(p.nip, {'nip': p.nip, 'nama': p.nama, 'unit': u.nama_unit, 'hadir': 0})
            if r.status_code == 3:
                entry['hadir'] += 1
        data = [
            [i, v['nip'], v['nama'], v['unit'], v['hadir'], tarif, round(v['hadir'] * tarif, 2)]
            for i, v in enumerate(sorted(by_peg.values(), key=lambda x: x['nama']), 1)
        ]
        return _export_siaga_excel(
            'Uang Siaga',
            ['No', 'NIP', 'Nama', 'Unit Kerja', 'Hari Hadir', 'Nominal / Hari', 'Total Uang Siaga'],
            data,
            f'Uang_Siaga_{periode}.xlsx',
        )
    except Exception as e:
        return safe_error_response('Gagal export Uang Siaga.', 500, exc=e)
