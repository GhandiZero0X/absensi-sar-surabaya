"""Controller Data Absensi Dashboard 1 (HTTP adapter ke app.services.absensi_service)."""

from datetime import datetime, timedelta
from flask import jsonify, render_template, request, session

from app import db
from app.models.absensi import Absensi, Lembur, LogFingerMentah
from app.models.konten import AppSetting
from app.models.organisasi import Pegawai, UnitKerja
from app.services.absensi_service import (
    compute_normalisasi_rows,
    compute_tunjangan_kinerja_rows,
    export_normalisasi_to_absensi,
    fetch_finger_logs_for_normalisasi,
    generate_acak_jam_list,
    get_eligible_pegawai_by_unit,
    koreksi_absensi_non_finger,
    query_log_finger,
    query_trace_absensi,
)
from app.services.datetime_service import jakarta_today, safe_date
from app.services.kepegawaian_service import get_active_unit_kerja_list
from app.utils.security import get_current_actor, safe_error_response


def _actor():
    return get_current_actor()


# ==============================================================================
# ABSENSI NON FINGER
# ==============================================================================

def data_absensi_non_finger():
    return render_template('pages/dashboard_1/Data Absensi Non Finger.html')


def api_search_pegawai_non_finger():
    keyword = request.args.get('keyword', '').strip()
    if len(keyword) < 2:
        return jsonify({'data': []})

    pegawai_list = (
        Pegawai.query.filter(
            Pegawai.is_keluar.is_(False),
            db.or_(Pegawai.nama.ilike(f'%{keyword}%'), Pegawai.nip.ilike(f'%{keyword}%')),
        )
        .order_by(Pegawai.nama.asc())
        .limit(15)
        .all()
    )
    return jsonify({'data': [{'nip': p.nip, 'nama': p.nama} for p in pegawai_list]})


def api_absensi_non_finger_search():
    try:
        nip = request.args.get('finger_id', '').strip()
        tgl = request.args.get('tgl', '').strip()
        if not nip or not tgl:
            return jsonify({'error': 'NIP dan Tanggal harus diisi', 'data': None})

        tgl_date = safe_date(tgl)
        if not tgl_date:
            return jsonify({'error': 'Format tanggal tidak valid', 'data': None})

        row = (
            db.session.query(Absensi, Pegawai)
            .join(Pegawai, Absensi.pegawai_id == Pegawai.id)
            .filter(Pegawai.nip == nip, Absensi.tgl_kerja == tgl_date)
            .first()
        )
        if not row:
            peg = Pegawai.query.filter_by(nip=nip).first()
            if peg:
                return jsonify({
                    'success': True,
                    'data': {
                        'finger_id': peg.nip,
                        'nip': peg.nip,
                        'nama': peg.nama,
                        'tgl_kerja': tgl_date.strftime('%Y-%m-%d'),
                        'jam_in': '', 'jam_out': '',
                        'jam_baku_in': '07:30', 'jam_baku_out': '16:00',
                        'ket_in': '', 'ket_out': '',
                        'awal_tlm': 0, 'total_tlm': 0, 'total_psw': 0,
                        'tingkat_tlm': '', 'tingkat_psw': '',
                        'persen_pot_tlm': 0, 'persen_pot_psw': 0,
                        'is_in_valid': False, 'is_out_valid': False,
                        'transaksi_in': '', 'transaksi_out': '',
                        'pendukung_in': 'N', 'pendukung_out': 'N',
                    },
                })
            return jsonify({'error': 'Pegawai tidak ditemukan', 'data': None})

        a, p = row
        return jsonify({
            'success': True,
            'data': {
                'finger_id': p.nip,
                'nip': p.nip,
                'nama': p.nama,
                'tgl_kerja': a.tgl_kerja.strftime('%Y-%m-%d') if a.tgl_kerja else '',
                'jam_in': a.jam_masuk.strftime('%H:%M') if a.jam_masuk and a.jam_masuk.year > 1900 else '',
                'jam_out': a.jam_pulang.strftime('%H:%M') if a.jam_pulang and a.jam_pulang.year > 1900 else '',
                'jam_baku_in': a.jam_baku_masuk.strftime('%H:%M') if a.jam_baku_masuk and a.jam_baku_masuk.year > 1900 else '',
                'jam_baku_out': a.jam_baku_pulang.strftime('%H:%M') if a.jam_baku_pulang and a.jam_baku_pulang.year > 1900 else '',
                'ket_in': a.ket_in or '',
                'ket_out': a.ket_out or '',
                'awal_tlm': a.awal_tlm_menit or 0,
                'total_tlm': a.total_tlm_menit or 0,
                'total_psw': a.total_psw_menit or 0,
                'tingkat_tlm': a.tingkat_tlm or '',
                'tingkat_psw': a.tingkat_psw or '',
                'persen_pot_tlm': float(a.persen_pot_tlm or 0),
                'persen_pot_psw': float(a.persen_pot_psw or 0),
                'is_in_valid': bool(a.is_in_valid),
                'is_out_valid': bool(a.is_out_valid),
                'transaksi_in': a.transaksi_in or '',
                'transaksi_out': a.transaksi_out or '',
                'pendukung_in': 'Y' if a.pendukung_in else 'N',
                'pendukung_out': 'Y' if a.pendukung_out else 'N',
            },
        })
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e, extra={'data': None})


def api_absensi_non_finger_koreksi():
    try:
        data = request.get_json() or {}
        tgl = data.get('tgl', '').strip()
        jam_in = data.get('jam_in', '').strip()
        jam_out = data.get('jam_out', '').strip()
        if not tgl or not jam_in or not jam_out:
            return jsonify({'error': 'Data tidak lengkap'})

        result, err = koreksi_absensi_non_finger(tgl, jam_in, jam_out)
        if err:
            return jsonify({'error': err})
        return jsonify({'success': True, 'data': result})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_absensi_non_finger_save():
    try:
        data = request.get_json() or {}
        nip = (data.get('finger_id') or data.get('nip') or '').strip()
        tgl = (data.get('tgl') or '').strip()
        jam_in = (data.get('jam_in') or '').strip()
        jam_out = (data.get('jam_out') or '').strip()
        shift = str(data.get('shift', '1'))
        ket_in = (data.get('ket_in') or '').strip()
        ket_out = (data.get('ket_out') or '').strip()
        mode = int(data.get('mode', 0))

        if not nip or not tgl:
            return jsonify({'error': 'NIP dan Tanggal harus diisi'})

        peg = Pegawai.query.filter_by(nip=nip).first()
        if not peg:
            return jsonify({'error': 'Pegawai tidak ditemukan'})

        tgl_date = safe_date(tgl)
        tgl_cek_out = tgl_date + timedelta(days=1) if shift == '2' else tgl_date
        finger_code = peg.finger_id or peg.nip[:20]

        LogFingerMentah.query.filter(
            LogFingerMentah.pegawai_id == peg.id,
            LogFingerMentah.sumber == 'MANUAL_NON_FINGER',
            db.func.date(LogFingerMentah.waktu) == tgl_date,
        ).delete()

        if mode in (0, 1) and jam_in:
            dt_in = datetime.strptime(f"{tgl_date.strftime('%Y-%m-%d')} {jam_in}", '%Y-%m-%d %H:%M')
            db.session.add(LogFingerMentah(
                pegawai_id=peg.id, finger_id=finger_code, waktu=dt_in,
                status_scan='IN', mesin_ip='999', sumber='MANUAL_NON_FINGER',
                keterangan=ket_in or 'MANUAL NON-FINGER IN', created_by=_actor(),
            ))

        if mode in (0, 2) and jam_out:
            dt_out = datetime.strptime(f"{tgl_cek_out.strftime('%Y-%m-%d')} {jam_out}", '%Y-%m-%d %H:%M')
            db.session.add(LogFingerMentah(
                pegawai_id=peg.id, finger_id=finger_code, waktu=dt_out,
                status_scan='OUT', mesin_ip='999', sumber='MANUAL_NON_FINGER',
                keterangan=ket_out or 'MANUAL NON-FINGER OUT', created_by=_actor(),
            ))

        db.session.commit()
        return jsonify({'success': True, 'message': 'Data berhasil disimpan'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_absensi_non_finger_delete():
    try:
        data = request.get_json() or {}
        nip = (data.get('finger_id') or data.get('nip') or '').strip()
        tgl = (data.get('tgl') or '').strip()
        if not nip or not tgl:
            return jsonify({'error': 'Data tidak lengkap'})

        peg = Pegawai.query.filter_by(nip=nip).first()
        tgl_date = safe_date(tgl)
        if not peg or not tgl_date:
            return jsonify({'error': 'Data tidak ditemukan'})

        result = LogFingerMentah.query.filter(
            LogFingerMentah.pegawai_id == peg.id,
            LogFingerMentah.sumber == 'MANUAL_NON_FINGER',
            db.func.date(LogFingerMentah.waktu) == tgl_date,
        ).delete()
        db.session.commit()
        return jsonify({'success': True, 'message': f'{result} data berhasil dihapus'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


# ==============================================================================
# NORMALISASI FINGER
# ==============================================================================

def data_absensi_normalisasi_finger():
    return render_template('pages/dashboard_1/Data Absensi Normalisasi Absensi Finger.html')


def api_normalisasi_get_fields():
    return jsonify({
        'success': True,
        'data': [
            {'field_id': 'NIP', 'field_name': 'NIP'},
            {'field_id': 'Nama', 'field_name': 'Nama'},
            {'field_id': 'UnitKerjaName', 'field_name': 'Unit Kerja'},
        ],
    })


def api_normalisasi_import_finger():
    try:
        tgl_awal_str = request.args.get('tgl_awal', '').strip()
        tgl_akhir_str = request.args.get('tgl_akhir', '').strip()
        f1 = request.args.get('filter_field1', '').strip()
        v1 = request.args.get('filter_value1', '').strip()
        f2 = request.args.get('filter_field2', '').strip()
        v2 = request.args.get('filter_value2', '').strip()

        if not tgl_awal_str or not tgl_akhir_str:
            return jsonify({'error': 'Tanggal periode kosong', 'data': []}), 400

        data = fetch_finger_logs_for_normalisasi(tgl_awal_str, tgl_akhir_str, f1, v1, f2, v2)
        session['normalisasi_params'] = {
            'tgl_awal': tgl_awal_str, 'tgl_akhir': tgl_akhir_str,
            'f1': f1, 'v1': v1, 'f2': f2, 'v2': v2,
        }
        if not data:
            return jsonify({'success': True, 'data': [], 'message': 'Data Log Finger Print Kosong'})
        return jsonify({'success': True, 'data': data, 'total': len(data)})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e, extra={'data': []})


def api_normalisasi_process():
    try:
        data = request.get_json(silent=True) or {}
        saved_params = session.get('normalisasi_params') or {}
        default_tdk_check = data.get('default_tdk_check', 180)
        tgl_awal_str = (data.get('tgl_awal') or saved_params.get('tgl_awal') or '').strip()
        tgl_akhir_str = (data.get('tgl_akhir') or saved_params.get('tgl_akhir') or '').strip()
        f1 = (data.get('filter_field1') or saved_params.get('f1') or '').strip()
        v1 = (data.get('filter_value1') or saved_params.get('v1') or '').strip()
        f2 = (data.get('filter_field2') or saved_params.get('f2') or '').strip()
        v2 = (data.get('filter_value2') or saved_params.get('v2') or '').strip()

        if not default_tdk_check:
            return jsonify({'error': 'Nilai default TLM/PSW tdk check in/out kosong'}), 400
        if not tgl_awal_str or not tgl_akhir_str:
            return jsonify({'error': 'Tanggal periode kosong'}), 400

        result = compute_normalisasi_rows(tgl_awal_str, tgl_akhir_str, default_tdk_check, f1, v1, f2, v2)
        if not result:
            return jsonify({'error': 'Data Log Finger Print Kosong, silakan Impor dulu di tab View From Finger'}), 404

        session['normalisasi_params'] = {
            'tgl_awal': tgl_awal_str, 'tgl_akhir': tgl_akhir_str,
            'default_tdk_check': float(default_tdk_check),
            'f1': f1, 'v1': v1, 'f2': f2, 'v2': v2,
        }
        return jsonify({'success': True, 'data': result, 'total': len(result)})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_normalisasi_export():
    try:
        data = request.get_json(silent=True) or {}
        saved_params = session.get('normalisasi_params') or {}
        tgl_awal_str = (data.get('tgl_awal') or saved_params.get('tgl_awal') or '').strip()
        tgl_akhir_str = (data.get('tgl_akhir') or saved_params.get('tgl_akhir') or '').strip()
        default_tdk_check = data.get('default_tdk_check', saved_params.get('default_tdk_check', 180))
        f1 = (data.get('filter_field1') or saved_params.get('f1') or '').strip()
        v1 = (data.get('filter_value1') or saved_params.get('v1') or '').strip()
        f2 = (data.get('filter_field2') or saved_params.get('f2') or '').strip()
        v2 = (data.get('filter_value2') or saved_params.get('v2') or '').strip()

        if not tgl_awal_str or not tgl_akhir_str:
            return jsonify({'error': 'Tidak ada parameter periode normalisasi. Jalankan Normalisasi dulu.'}), 400

        rows = compute_normalisasi_rows(tgl_awal_str, tgl_akhir_str, default_tdk_check, f1, v1, f2, v2)
        if not rows:
            return jsonify({'error': 'Tidak ada data hasil normalisasi. Jalankan Normalisasi dulu.'}), 400

        saved = export_normalisasi_to_absensi(rows, _actor())
        db.session.commit()
        return jsonify({'success': True, 'message': f'{saved} data absensi berhasil di-export'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_normalisasi_absensi_view():
    try:
        tgl_awal_str = request.args.get('tgl_awal', '')
        tgl_akhir_str = request.args.get('tgl_akhir', '')
        if not tgl_awal_str or not tgl_akhir_str:
            return jsonify({'error': 'Tanggal periode kosong', 'data': []})

        tgl_awal = safe_date(tgl_awal_str)
        tgl_akhir = safe_date(tgl_akhir_str)

        results = (
            db.session.query(Absensi, Pegawai)
            .join(Pegawai, Absensi.pegawai_id == Pegawai.id)
            .filter(Absensi.tgl_kerja.between(tgl_awal, tgl_akhir))
            .order_by(Pegawai.finger_id.asc(), Absensi.tgl_kerja.asc())
            .all()
        )
        data = [
            {
                'no': i,
                'nama': peg.nama,
                'finger_id': peg.finger_id or peg.nip,
                'tgl_kerja': a.tgl_kerja.strftime('%d %b %Y') if a.tgl_kerja else '',
                'hari': a.tgl_kerja.strftime('%A') if a.tgl_kerja else '',
                'jam_baku_in': a.jam_baku_masuk.strftime('%H:%M') if a.jam_baku_masuk else '',
                'jam_baku_out': a.jam_baku_pulang.strftime('%H:%M') if a.jam_baku_pulang else '',
                'jam_in': a.jam_masuk.strftime('%H:%M') if a.jam_masuk else '',
                'jam_out': a.jam_pulang.strftime('%H:%M') if a.jam_pulang else '',
                'awal_tlm': a.awal_tlm_menit,
                'total_tlm': a.total_tlm_menit,
                'tingkat_tlm': a.tingkat_tlm or '',
                'persen_pot_tlm': float(a.persen_pot_tlm or 0),
                'total_psw': a.total_psw_menit,
                'tingkat_psw': a.tingkat_psw or '',
                'persen_pot_psw': float(a.persen_pot_psw or 0),
                'transaksi_in': a.transaksi_in or '',
                'transaksi_out': a.transaksi_out or '',
            }
            for i, (a, peg) in enumerate(results, 1)
        ]
        return jsonify({'success': True, 'data': data, 'total': len(data)})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e, extra={'data': []})


def api_closing_get():
    try:
        row = db.session.get(AppSetting, 'closing_absensi_date')
        data = None
        if row:
            data = {
                'tgl_closing': row.setting_value,
                'PUBLISH_DATE_START': row.setting_value,
                'UPDATE_BY': row.updated_by,
                'UPDATE_DATE': row.updated_at.strftime('%Y-%m-%d %H:%M:%S') if row.updated_at else '',
            }
        return jsonify({'success': True, 'data': data})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_closing_save():
    try:
        data = request.get_json(silent=True) or {}
        tgl_str = (data.get('tgl_closing') or '').strip()
        updated_by = _actor()
        if not tgl_str:
            return jsonify({'success': False, 'error': 'Tanggal Closing Kosong'}), 400

        _ = datetime.strptime(tgl_str, '%Y-%m-%d').date()
        row = db.session.get(AppSetting, 'closing_absensi_date')
        if row:
            row.setting_value = tgl_str
            row.updated_by = updated_by
            msg = 'Update Sukses'
        else:
            row = AppSetting(setting_key='closing_absensi_date', setting_value=tgl_str, updated_by=updated_by)
            db.session.add(row)
            msg = 'Insert Sukses'

        db.session.commit()
        return jsonify({'success': True, 'message': msg})
    except ValueError:
        db.session.rollback()
        return jsonify({'success': False, 'error': 'Format tanggal closing tidak valid (YYYY-MM-DD).'}), 400
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal menyimpan tanggal closing absensi.', 500, exc=e)


# ==============================================================================
# INJECT ABSENSI & LEMBUR MANUAL
# ==============================================================================

def data_absensi_pegawai_manual():
    return render_template(
        'pages/dashboard_1/Data Absensi Pegawai Absensi Manual.html',
        unit_kerja_list=get_active_unit_kerja_list(),
    )


def api_inject_absensi_get_pegawai():
    unit_kerja_id = request.args.get('unit_kerja_id', '')
    tgl = request.args.get('tgl', '')
    if not unit_kerja_id or not tgl:
        return jsonify({'error': 'Unit Kerja dan Tanggal harus diisi', 'data': []})
    try:
        peg_list = get_eligible_pegawai_by_unit(int(unit_kerja_id), safe_date(tgl))
        return jsonify({
            'success': True,
            'data': [
                {'nip': p.nip, 'nama': p.nama, 'gol': p.golongan_ref.kode_gol if p.golongan_ref else ''}
                for p in peg_list
            ],
        })
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e, extra={'data': []})


def api_inject_absensi_acak_jam():
    try:
        data = request.get_json() or {}
        tgl = data.get('tgl', '')
        pegawai_list = data.get('pegawai', [])
        if not tgl or not pegawai_list:
            return jsonify({'error': 'Data tidak lengkap'})
        result = generate_acak_jam_list(tgl, pegawai_list, data.get('acak_in', True), data.get('acak_out', True), '16:00')
        return jsonify({'success': True, 'data': result})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_inject_absensi_save():
    try:
        data = request.get_json() or {}
        tgl = data.get('tgl', '').strip()
        no_surat = data.get('no_surat', '').strip()
        keterangan = data.get('keterangan', '').strip()
        pegawai_list = data.get('pegawai', [])
        if not tgl or not pegawai_list:
            return jsonify({'error': 'Tanggal dan pegawai harus diisi'})

        tgl_date = safe_date(tgl)
        saved_count = 0
        for peg_data in pegawai_list:
            nip = (peg_data.get('nip') or '').strip()
            jam_in = (peg_data.get('jam_in') or '').strip()
            jam_out = (peg_data.get('jam_out') or '').strip()
            if not nip or (not jam_in and not jam_out):
                continue

            peg = Pegawai.query.filter_by(nip=nip).first()
            if not peg:
                continue

            q_del = LogFingerMentah.query.filter(
                LogFingerMentah.pegawai_id == peg.id,
                LogFingerMentah.sumber == 'INJECT',
                db.func.date(LogFingerMentah.waktu) == tgl_date,
            )
            if no_surat:
                q_del = q_del.filter(LogFingerMentah.ref_dokumen == no_surat)
            q_del.delete()

            finger_code = peg.finger_id or peg.nip[:20]
            if jam_in:
                db.session.add(LogFingerMentah(
                    pegawai_id=peg.id, finger_id=finger_code,
                    waktu=datetime.strptime(f"{tgl} {jam_in}", '%Y-%m-%d %H:%M'),
                    status_scan='IN', mesin_ip='999', sumber='INJECT',
                    keterangan=peg_data.get('ket_in', keterangan) or 'INJECT MANUAL',
                    ref_dokumen=no_surat or '', created_by=_actor(),
                ))
            if jam_out:
                db.session.add(LogFingerMentah(
                    pegawai_id=peg.id, finger_id=finger_code,
                    waktu=datetime.strptime(f"{tgl} {jam_out}", '%Y-%m-%d %H:%M'),
                    status_scan='OUT', mesin_ip='999', sumber='INJECT',
                    keterangan=peg_data.get('ket_out', keterangan) or 'INJECT MANUAL',
                    ref_dokumen=no_surat or '', created_by=_actor(),
                ))
            saved_count += 1

        db.session.commit()
        return jsonify({'success': True, 'message': f'{saved_count} data berhasil disimpan', 'saved': saved_count})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def data_absensi_pegawai_lembur_manual():
    return render_template(
        'pages/dashboard_1/Data Absensi Pegawai Lembur Manual.html',
        unit_kerja_list=get_active_unit_kerja_list(),
    )


def api_inject_lembur_get_pegawai():
    return api_inject_absensi_get_pegawai()


def api_inject_lembur_acak_jam():
    try:
        data = request.get_json() or {}
        tgl = data.get('tgl', '')
        pegawai_list = data.get('pegawai', [])
        if not tgl or not pegawai_list:
            return jsonify({'error': 'Data tidak lengkap'})
        result = generate_acak_jam_list(tgl, pegawai_list, data.get('acak_in', True), data.get('acak_out', True), '10:30')
        return jsonify({'success': True, 'data': result})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_inject_lembur_save():
    try:
        data = request.get_json() or {}
        tgl = (data.get('tgl') or '').strip()
        no_surat = (data.get('no_surat') or '').strip()
        keterangan = (data.get('keterangan') or '').strip()
        pegawai_list = data.get('pegawai', [])
        if not tgl or not pegawai_list:
            return jsonify({'error': 'Tanggal dan pegawai harus diisi'})

        tgl_date = safe_date(tgl)
        saved_count = 0
        for item in pegawai_list:
            nip = (item.get('nip') or '').strip()
            jam_in = (item.get('jam_in') or '').strip()
            jam_out = (item.get('jam_out') or '').strip()
            if not nip or (not jam_in and not jam_out):
                continue

            peg = Pegawai.query.filter_by(nip=nip).first()
            if not peg:
                continue

            lembur = Lembur.query.filter_by(pegawai_id=peg.id, tgl_kerja=tgl_date).first()
            if not lembur:
                lembur = Lembur(pegawai_id=peg.id, tgl_kerja=tgl_date)
                db.session.add(lembur)

            if jam_in:
                lembur.jam_in = datetime.strptime(f"{tgl} {jam_in}", '%Y-%m-%d %H:%M')
            if jam_out:
                lembur.jam_out = datetime.strptime(f"{tgl} {jam_out}", '%Y-%m-%d %H:%M')
            if item.get('jam_baku_in'):
                lembur.jam_baku_in = datetime.strptime(f"{tgl} {item['jam_baku_in']}", '%Y-%m-%d %H:%M')
            if item.get('jam_baku_out'):
                lembur.jam_baku_out = datetime.strptime(f"{tgl} {item['jam_baku_out']}", '%Y-%m-%d %H:%M')
            lembur.keterangan = item.get('ket_out', keterangan)
            lembur.no_surat = no_surat
            lembur.updated_by = _actor()
            saved_count += 1

        db.session.commit()
        return jsonify({'success': True, 'message': f'{saved_count} data lembur berhasil disimpan', 'saved': saved_count})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


# ==============================================================================
# TRACE TUNJANGAN & TRACE ABSENSI
# ==============================================================================

def data_absensi_trace_tunjangan():
    return render_template(
        'pages/dashboard_1/Data Absensi Trace Tunjangan.html',
        unit_kerja_list=get_active_unit_kerja_list(),
    )


def api_trace_tunjangan():
    try:
        tgl_awal_str = request.args.get('tgl_awal', '')
        tgl_akhir_str = request.args.get('tgl_akhir', '')
        unit_kerja_ids = [int(x) for x in request.args.getlist('unit_kerja[]') if str(x).isdigit()]

        if not tgl_awal_str or not tgl_akhir_str:
            return jsonify({'error': 'Tanggal periode kosong', 'data': []})

        tgl_awal_date = safe_date(tgl_awal_str)
        tgl_akhir_date = safe_date(tgl_akhir_str)
        today = jakarta_today()
        if today < tgl_awal_date:
            return jsonify({'error': 'Tgl server lebih kecil dari tgl awal periode', 'data': []})
        if today < tgl_akhir_date:
            tgl_akhir_date = today

        data = compute_tunjangan_kinerja_rows(tgl_awal_date, tgl_akhir_date, unit_kerja_ids=unit_kerja_ids)
        if not data:
            return jsonify({'error': 'Data pegawai tidak ditemukan', 'data': []})

        return jsonify({'success': True, 'data': data, 'total': len(data)})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e, extra={'data': []})


def data_absensi_trace():
    return render_template('pages/dashboard_1/Data Absensi Trace.html')


def api_trace_absensi():
    try:
        tgl_awal = safe_date(request.args.get('tgl_awal', ''))
        tgl_akhir = safe_date(request.args.get('tgl_akhir', ''))
        if not tgl_awal or not tgl_akhir:
            return jsonify({'error': 'Tanggal periode kosong', 'data': []})

        data = query_trace_absensi(
            tgl_awal, tgl_akhir,
            request.args.get('filter_field1', '').strip(),
            request.args.get('filter_value1', '').strip(),
            request.args.get('filter_field2', '').strip(),
            request.args.get('filter_value2', '').strip(),
        )
        return jsonify({'success': True, 'data': data, 'total': len(data)})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e, extra={'data': []})


# ==============================================================================
# CARI ABSENSI (NON FINGER, NORMALISASI, MANUAL, LEMBUR MANUAL)
# ==============================================================================

def cari_absensi_non_finger():
    return render_template('pages/dashboard_1/Cari Absensi Non Finger.html')


def api_cari_absensi_non_finger():
    try:
        data = query_log_finger(request.args, sumber_filter=['MANUAL_NON_FINGER'])
        return jsonify({'success': True, 'data': data, 'total': len(data)})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e, extra={'data': []})


def cari_absensi_normalisasi_finger():
    return render_template('pages/dashboard_1/Cari Absensi Normalisasi Absensi Finger.html')


def api_cari_absensi_normalisasi_finger():
    try:
        data = query_log_finger(request.args, sumber_filter=['MESIN', 'IMPORT_FP'])
        return jsonify({'success': True, 'data': data, 'total': len(data)})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e, extra={'data': []})


def cari_absensi_pegawai_manual():
    return render_template('pages/dashboard_1/Cari Absensi Pegawai Absen Manual.html')


def api_cari_absensi_manual():
    try:
        data = query_log_finger(request.args, sumber_filter=['INJECT'])
        return jsonify({'success': True, 'data': data, 'total': len(data)})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e, extra={'data': []})


def api_cari_absensi_manual_delete():
    try:
        data = request.get_json() or {}
        rec_id = data.get('id')
        if rec_id:
            row = db.session.get(LogFingerMentah, int(rec_id))
            if row:
                db.session.delete(row)
                db.session.commit()
                return jsonify({'success': True, 'message': 'Data berhasil dihapus'})
            return jsonify({'error': 'Data tidak ditemukan'})

        finger_id = data.get('finger_id', '').strip()
        waktu_raw = data.get('waktu_raw', '').strip()
        if not finger_id or not waktu_raw:
            return jsonify({'error': 'Parameter tidak lengkap'})

        waktu_dt = datetime.strptime(waktu_raw, '%Y-%m-%d %H:%M:%S')
        row = LogFingerMentah.query.filter_by(finger_id=finger_id, waktu=waktu_dt).first()
        if not row:
            return jsonify({'error': 'Data tidak ditemukan'})
        db.session.delete(row)
        db.session.commit()
        return jsonify({'success': True, 'message': 'Data berhasil dihapus'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_cari_absensi_manual_update():
    try:
        data = request.get_json() or {}
        rec_id = data.get('id')
        row = db.session.get(LogFingerMentah, int(rec_id)) if rec_id else None
        if not row:
            finger_id = data.get('finger_id', '').strip()
            waktu_raw = data.get('waktu_raw', '').strip()
            if finger_id and waktu_raw:
                row = LogFingerMentah.query.filter_by(
                    finger_id=finger_id,
                    waktu=datetime.strptime(waktu_raw, '%Y-%m-%d %H:%M:%S'),
                ).first()
        if not row:
            return jsonify({'error': 'Data tidak ditemukan'})

        new_waktu = data.get('new_waktu', '').strip()
        if new_waktu:
            fmt = '%Y-%m-%d %H:%M:%S' if len(new_waktu) > 16 else '%Y-%m-%d %H:%M'
            row.waktu = datetime.strptime(new_waktu, fmt)
        if data.get('new_status'):
            row.status_scan = str(data['new_status']).upper()
        if 'new_transaksi' in data and data['new_transaksi']:
            row.keterangan = data['new_transaksi']
        if 'new_ref_inject' in data:
            row.ref_dokumen = data['new_ref_inject']

        db.session.commit()
        return jsonify({'success': True, 'message': 'Data berhasil diupdate'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def cari_absensi_pegawai_lembur_manual():
    return render_template('pages/dashboard_1/Cari Absensi Pegawai Lembur Manual.html')


def api_cari_lembur_manual():
    try:
        tgl_awal = safe_date(request.args.get('tgl_awal', ''))
        tgl_akhir = safe_date(request.args.get('tgl_akhir', ''))
        f1 = request.args.get('filter_field1', '').strip()
        v1 = request.args.get('filter_value1', '').strip()
        f2 = request.args.get('filter_field2', '').strip()
        v2 = request.args.get('filter_value2', '').strip()

        query = (
            db.session.query(Lembur, Pegawai, UnitKerja)
            .join(Pegawai, Lembur.pegawai_id == Pegawai.id)
            .outerjoin(UnitKerja, Pegawai.unit_kerja_id == UnitKerja.id)
        )
        if tgl_awal and tgl_akhir:
            query = query.filter(Lembur.tgl_kerja.between(tgl_awal, tgl_akhir))

        fmap = {
            'NIP': Pegawai.nip, 'Nama': Pegawai.nama, 'UnitKerjaName': UnitKerja.nama_unit,
            'Keterangan': Lembur.keterangan, 'NoSurat': Lembur.no_surat, 'UpdateBy': Lembur.updated_by,
        }
        for fld, val in ((f1, v1), (f2, v2)):
            if fld and val and fld in fmap:
                query = query.filter(fmap[fld].ilike(f'%{val}%'))

        results = query.order_by(Lembur.tgl_kerja.desc()).limit(500).all()
        data = [
            {
                'no': i,
                'id': l.id,
                'nip': peg.nip,
                'nama': peg.nama,
                'tgl_kerja': l.tgl_kerja.strftime('%d %b %Y') if l.tgl_kerja else '',
                'tgl_kerja_raw': l.tgl_kerja.strftime('%Y-%m-%d') if l.tgl_kerja else '',
                'jam_in': l.jam_in.strftime('%H:%M') if l.jam_in else '',
                'jam_out': l.jam_out.strftime('%H:%M') if l.jam_out else '',
                'jam_baku_in': l.jam_baku_in.strftime('%H:%M') if l.jam_baku_in else '',
                'jam_baku_out': l.jam_baku_out.strftime('%H:%M') if l.jam_baku_out else '',
                'keterangan': l.keterangan or '',
                'no_surat': l.no_surat or '',
                'unit_kerja': unit.nama_unit if unit else '-',
                'update_by': l.updated_by or '',
                'update_date': l.updated_at.strftime('%d/%m/%Y %H:%M') if l.updated_at else '',
            }
            for i, (l, peg, unit) in enumerate(results, 1)
        ]
        return jsonify({'success': True, 'data': data, 'total': len(data)})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e, extra={'data': []})


def api_cari_lembur_manual_delete():
    try:
        data = request.get_json() or {}
        rec_id = data.get('id')
        lembur = db.session.get(Lembur, int(rec_id)) if rec_id else None
        if not lembur:
            return jsonify({'error': 'Data tidak ditemukan'})
        db.session.delete(lembur)
        db.session.commit()
        return jsonify({'success': True, 'message': 'Data lembur berhasil dihapus'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_cari_lembur_manual_update():
    try:
        data = request.get_json() or {}
        rec_id = data.get('id')
        lembur = db.session.get(Lembur, int(rec_id)) if rec_id else None
        if not lembur:
            return jsonify({'error': 'Data tidak ditemukan'})

        tgl = lembur.tgl_kerja.strftime('%Y-%m-%d') if lembur.tgl_kerja else jakarta_today().strftime('%Y-%m-%d')
        if data.get('jam_in'):
            lembur.jam_in = datetime.strptime(f"{tgl} {data['jam_in']}", '%Y-%m-%d %H:%M')
        if data.get('jam_out'):
            lembur.jam_out = datetime.strptime(f"{tgl} {data['jam_out']}", '%Y-%m-%d %H:%M')
        if 'keterangan' in data:
            lembur.keterangan = data['keterangan']
        if 'no_surat' in data:
            lembur.no_surat = data['no_surat']
        lembur.updated_by = _actor()
        db.session.commit()
        return jsonify({'success': True, 'message': 'Data lembur berhasil diupdate'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)
