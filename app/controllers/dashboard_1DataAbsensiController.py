from collections import defaultdict
from datetime import datetime, timedelta
from flask import render_template, request, jsonify, session
from sqlalchemy.orm import joinedload

from app import db
from app.models.absensi import Absensi, KetidakhadiranDinas, Lembur, LogFingerMentah
from app.models.konten import AppSetting
from app.models.master_absensi import AturanPotongan, JamKerjaShift, Kalender
from app.models.organisasi import Jabatan, MasterGolongan, MasterTunkinClass, Pegawai, UnitKerja
from app.utils.security import get_current_actor, safe_error_response


def _actor():
    return get_current_actor()


def _safe_date(value):
    if not value:
        return None
    if hasattr(value, 'year'):
        return value.date() if isinstance(value, datetime) else value
    for fmt in ('%Y-%m-%d', '%d-%m-%Y', '%d %b %Y'):
        try:
            return datetime.strptime(str(value).strip(), fmt).date()
        except ValueError:
            continue
    return None


def _time_to_dt(tgl_date, val, fallback_hhmm='07:30'):
    if val is None:
        hh, mm = map(int, fallback_hhmm.split(':'))
        return datetime.combine(tgl_date, datetime.min.time().replace(hour=hh, minute=mm))
    if isinstance(val, datetime):
        return datetime.combine(tgl_date, val.time())
    if hasattr(val, 'hour'):
        return datetime.combine(tgl_date, val)
    s = str(val).strip()[:5]
    hh, mm = map(int, s.split(':'))
    return datetime.combine(tgl_date, datetime.min.time().replace(hour=hh, minute=mm))


def _hitung_potongan(total_tlm, total_psw, tgl_dt, potongan_list):
    """Evaluasi aturan TLM & PSW dari database tanpa berhenti sebelum kedua kategori diperiksa."""
    tk_tlm, pot_tlm, tk_psw, pot_psw = '', 0.0, '', 0.0
    t_date = tgl_dt.date() if isinstance(tgl_dt, datetime) else tgl_dt
    psw_abs = abs(total_psw) if total_psw < 0 else 0

    for pot in potongan_list:
        if pot.tgl_mulai and pot.tgl_mulai > t_date:
            continue
        kat = (pot.kategori or '').strip().upper()
        if not tk_tlm and kat == 'TLM' and total_tlm > 0 and pot.range_awal <= total_tlm <= pot.range_akhir:
            tk_tlm, pot_tlm = pot.tingkat or '', float(pot.persen_pot or 0)
        elif not tk_psw and kat == 'PSW' and psw_abs > 0 and (
            pot.range_awal <= psw_abs <= pot.range_akhir
            or pot.range_awal <= total_psw <= pot.range_akhir
        ):
            tk_psw, pot_psw = pot.tingkat or '', float(pot.persen_pot or 0)

    if not tk_tlm and total_tlm > 0:
        if total_tlm <= 30:
            tk_tlm, pot_tlm = 'TLM-1', 0.5
        elif total_tlm <= 60:
            tk_tlm, pot_tlm = 'TLM-2', 1.0
        elif total_tlm <= 90:
            tk_tlm, pot_tlm = 'TLM-3', 1.25
        else:
            tk_tlm, pot_tlm = 'TLM-4', 1.5

    if not tk_psw and total_psw < 0:
        if total_psw >= -30:
            tk_psw, pot_psw = 'PSW-1', 0.5
        elif total_psw >= -60:
            tk_psw, pot_psw = 'PSW-2', 1.0
        elif total_psw >= -90:
            tk_psw, pot_psw = 'PSW-3', 1.25
        else:
            tk_psw, pot_psw = 'PSW-4', 1.5

    return tk_tlm, pot_tlm, tk_psw, pot_psw


def _resolve_shift(tgl_dt, kode_shift=None):
    t_date = tgl_dt.date() if isinstance(tgl_dt, datetime) else tgl_dt
    query = JamKerjaShift.query.filter(
        JamKerjaShift.is_aktif.is_(True),
        JamKerjaShift.tgl_mulai_berlaku <= t_date,
    )
    if kode_shift:
        found = query.filter(JamKerjaShift.kode_shift == str(kode_shift)).order_by(
            JamKerjaShift.tgl_mulai_berlaku.desc()
        ).first()
        if found:
            return found
    default_codes = ('REG_JM', 'JUMAT') if t_date.weekday() == 4 else ('REG_SD', 'REG')
    found = query.filter(JamKerjaShift.kode_shift.in_(default_codes)).order_by(
        JamKerjaShift.tgl_mulai_berlaku.desc()
    ).first()
    return found or query.filter(JamKerjaShift.jenis_jadwal == 'reguler').order_by(
        JamKerjaShift.tgl_mulai_berlaku.desc()
    ).first() or query.order_by(JamKerjaShift.tgl_mulai_berlaku.desc()).first()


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

        tgl_date = _safe_date(tgl)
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
    """API: Koreksi/Simulasi perhitungan TLM & PSW."""
    try:
        data = request.get_json() or {}
        tgl = data.get('tgl', '').strip()
        jam_in = data.get('jam_in', '').strip()
        jam_out = data.get('jam_out', '').strip()
        if not tgl or not jam_in or not jam_out:
            return jsonify({'error': 'Data tidak lengkap'})

        tgl_date = _safe_date(tgl)
        jam_kerja = _resolve_shift(tgl_date)
        if not jam_kerja:
            return jsonify({'error': 'Jam kerja tidak ditemukan'})

        baku_in_dt = _time_to_dt(tgl_date, jam_kerja.jam_masuk, '07:30')
        baku_out_dt = _time_to_dt(tgl_date, jam_kerja.jam_pulang, '16:00')
        tgl_in = datetime.strptime(f"{tgl} {jam_in}", '%Y-%m-%d %H:%M')
        tgl_out = datetime.strptime(f"{tgl} {jam_out}", '%Y-%m-%d %H:%M')

        awal_tlm = (tgl_in - baku_in_dt).total_seconds() / 60.0
        total_psw = (tgl_out - baku_out_dt).total_seconds() / 60.0
        if 0 < awal_tlm <= 30 and jam_kerja.penggantian_tlm1:
            total_tlm = awal_tlm - max(total_psw, 0)
        else:
            total_tlm = awal_tlm

        kal = db.session.get(Kalender, tgl_date)
        is_libur = kal.is_libur if kal else (tgl_date.weekday() >= 5)

        tingkat_tlm, pot_tlm, tingkat_psw, pot_psw = ('', 0.0, '', 0.0)
        if not is_libur:
            pots = AturanPotongan.query.filter(
                AturanPotongan.kategori.in_(['TLM', 'PSW']),
                AturanPotongan.tgl_mulai <= tgl_date,
            ).all()
            tingkat_tlm, pot_tlm, tingkat_psw, pot_psw = _hitung_potongan(total_tlm, total_psw, tgl_date, pots)

        return jsonify({
            'success': True,
            'data': {
                'jam_baku_in': baku_in_dt.strftime('%H:%M'),
                'jam_baku_out': baku_out_dt.strftime('%H:%M'),
                'awal_tlm': round(awal_tlm, 2),
                'total_tlm': round(total_tlm, 2),
                'total_psw': round(total_psw, 2),
                'tingkat_tlm': tingkat_tlm,
                'tingkat_psw': tingkat_psw,
                'persen_pot_tlm': pot_tlm,
                'persen_pot_psw': pot_psw,
                'is_in_valid': True,
                'is_out_valid': True,
                'is_libur': is_libur,
            },
        })
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_absensi_non_finger_save():
    """API: Simpan absensi non finger (single record)."""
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

        tgl_date = _safe_date(tgl)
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
                pegawai_id=peg.id,
                finger_id=finger_code,
                waktu=dt_in,
                status_scan='IN',
                mesin_ip='999',
                sumber='MANUAL_NON_FINGER',
                keterangan=ket_in or 'MANUAL NON-FINGER IN',
                created_by=_actor(),
            ))

        if mode in (0, 2) and jam_out:
            dt_out = datetime.strptime(f"{tgl_cek_out.strftime('%Y-%m-%d')} {jam_out}", '%Y-%m-%d %H:%M')
            db.session.add(LogFingerMentah(
                pegawai_id=peg.id,
                finger_id=finger_code,
                waktu=dt_out,
                status_scan='OUT',
                mesin_ip='999',
                sumber='MANUAL_NON_FINGER',
                keterangan=ket_out or 'MANUAL NON-FINGER OUT',
                created_by=_actor(),
            ))

        db.session.commit()
        return jsonify({'success': True, 'message': 'Data berhasil disimpan'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_absensi_non_finger_delete():
    """API: Delete absensi non finger."""
    try:
        data = request.get_json() or {}
        nip = (data.get('finger_id') or data.get('nip') or '').strip()
        tgl = (data.get('tgl') or '').strip()
        if not nip or not tgl:
            return jsonify({'error': 'Data tidak lengkap'})

        peg = Pegawai.query.filter_by(nip=nip).first()
        tgl_date = _safe_date(tgl)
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
    fields = [
        {'field_id': 'NIP', 'field_name': 'NIP'},
        {'field_id': 'Nama', 'field_name': 'Nama'},
        {'field_id': 'UnitKerjaName', 'field_name': 'Unit Kerja'},
    ]
    return jsonify({'success': True, 'data': fields})


def _fetch_finger_logs_for_normalisasi(tgl_awal_str, tgl_akhir_str, f1='', v1='', f2='', v2=''):
    tgl_awal = datetime.strptime(tgl_awal_str, '%Y-%m-%d')
    tgl_akhir = datetime.strptime(tgl_akhir_str, '%Y-%m-%d') + timedelta(days=1)

    query = (
        db.session.query(LogFingerMentah, Pegawai, UnitKerja, MasterGolongan)
        .join(Pegawai, LogFingerMentah.pegawai_id == Pegawai.id)
        .outerjoin(UnitKerja, Pegawai.unit_kerja_id == UnitKerja.id)
        .outerjoin(MasterGolongan, Pegawai.golongan_id == MasterGolongan.id)
        .filter(LogFingerMentah.waktu >= tgl_awal, LogFingerMentah.waktu < tgl_akhir)
    )

    fmap = {'NIP': Pegawai.nip, 'Nama': Pegawai.nama, 'UnitKerjaName': UnitKerja.nama_unit}
    for fld, val in ((f1, v1), (f2, v2)):
        if fld and val and fld in fmap:
            query = query.filter(fmap[fld].ilike(f'%{val}%'))

    results = query.order_by(LogFingerMentah.finger_id.asc(), LogFingerMentah.waktu.asc()).all()
    data = []
    for i, (tr, peg, unit, gol) in enumerate(results, 1):
        gol_pangkat = f"{gol.kode_gol} - {gol.pangkat}" if gol else '-'
        data.append({
            'no': i,
            'pegawai_id': peg.id,
            'nip': peg.nip,
            'nama': peg.nama,
            'gol': gol_pangkat,
            'unit_kerja': unit.nama_unit if unit else '',
            'waktu': tr.waktu.strftime('%Y-%m-%d %H:%M:%S') if tr.waktu else '',
            'status': tr.status_scan or '',
            'transaksi': tr.sumber or '',
            'finger_id': tr.finger_id or peg.finger_id or '',
        })
    return data


def _compute_normalisasi_rows(tgl_awal_str, tgl_akhir_str, default_tdk_check, f1='', v1='', f2='', v2=''):
    xdefault = float(default_tdk_check) + 1
    tgl_awal = _safe_date(tgl_awal_str)
    tgl_akhir = _safe_date(tgl_akhir_str)
    import_rows = _fetch_finger_logs_for_normalisasi(tgl_awal_str, tgl_akhir_str, f1, v1, f2, v2)
    if not import_rows:
        return []

    grouped = defaultdict(list)
    for r in import_rows:
        grouped[(r['finger_id'], r['waktu'][:10])].append(r)

    kalender_rows = Kalender.query.filter(Kalender.tgl_kerja.between(tgl_awal, tgl_akhir)).all()
    kalender_map = {k.tgl_kerja.strftime('%Y-%m-%d'): k.is_libur for k in kalender_rows}

    jam_kerja_list = (
        JamKerjaShift.query.filter(
            JamKerjaShift.tgl_mulai_berlaku <= tgl_akhir,
            JamKerjaShift.jenis_jadwal == 'reguler',
        )
        .order_by(JamKerjaShift.tgl_mulai_berlaku.desc())
        .all()
    )
    if not jam_kerja_list:
        jam_kerja_list = (
            JamKerjaShift.query.filter(JamKerjaShift.tgl_mulai_berlaku <= tgl_akhir)
            .order_by(JamKerjaShift.tgl_mulai_berlaku.desc())
            .all()
        )
    potongan_list = AturanPotongan.query.filter(
        AturanPotongan.kategori.in_(['TLM', 'PSW']),
        AturanPotongan.tgl_mulai <= tgl_akhir,
    ).all()

    result = []
    for (finger_id, tgl_str), logs in grouped.items():
        tgl_dt = datetime.strptime(tgl_str, '%Y-%m-%d')
        is_libur = kalender_map.get(tgl_str, False)
        if tgl_str not in kalender_map and tgl_dt.weekday() >= 5:
            is_libur = True

        codes_needed = ('REG_JM', 'JUMAT') if tgl_dt.weekday() == 4 else ('REG_SD', 'REG')
        jk = next((j for j in jam_kerja_list if j.kode_shift in codes_needed and j.tgl_mulai_berlaku <= tgl_dt.date()), None)
        jk = jk or (jam_kerja_list[0] if jam_kerja_list else None)
        if not jk:
            continue

        baku_in = _time_to_dt(tgl_dt.date(), jk.jam_masuk, '07:30')
        baku_out = _time_to_dt(tgl_dt.date(), jk.jam_pulang, '16:00')

        logs_in = [l for l in logs if l['status'] in ('IN', '0')]
        logs_out = [l for l in logs if l['status'] in ('OUT', '1')]

        row = {
            'pegawai_id': logs[0]['pegawai_id'],
            'finger_id': finger_id,
            'nip': logs[0]['nip'],
            'nama': logs[0]['nama'],
            'tgl_kerja': tgl_str,
            'hari': tgl_dt.strftime('%A'),
            'jam_baku_in': baku_in.strftime('%H:%M'),
            'jam_baku_out': baku_out.strftime('%H:%M'),
            'is_libur': 'LIBUR' if is_libur else 'TDKLIBUR',
            'shift_id': jk.id,
            'shift': jk.kode_shift,
        }

        if logs_in:
            jam_in_dt = datetime.strptime(logs_in[0]['waktu'], '%Y-%m-%d %H:%M:%S')
            awal_tlm = (jam_in_dt - baku_in).total_seconds() / 60.0
            row['jam_in'] = jam_in_dt.strftime('%H:%M:%S')
            row['is_valid_in'] = True
        else:
            awal_tlm = xdefault
            row['jam_in'] = '00:00:00'
            row['is_valid_in'] = False

        if logs_out:
            jam_out_dt = datetime.strptime(logs_out[-1]['waktu'], '%Y-%m-%d %H:%M:%S')
            total_psw = (jam_out_dt - baku_out).total_seconds() / 60.0
            row['jam_out'] = jam_out_dt.strftime('%H:%M:%S')
            row['is_valid_out'] = True
        else:
            total_psw = -1 * xdefault
            row['jam_out'] = '00:00:00'
            row['is_valid_out'] = False

        if not is_libur and 0 < awal_tlm <= 30 and jk.penggantian_tlm1:
            total_tlm = max(0.0, awal_tlm - max(total_psw, 0.0))
        else:
            total_tlm = awal_tlm

        tk_tlm, pot_tlm, tk_psw, pot_psw = (
            ('', 0.0, '', 0.0) if is_libur else _hitung_potongan(total_tlm, total_psw, tgl_dt, potongan_list)
        )
        row.update({
            'awal_tlm': round(awal_tlm, 2),
            'total_tlm': round(total_tlm, 2),
            'tingkat_tlm': tk_tlm,
            'persen_pot_tlm': pot_tlm,
            'total_psw': round(total_psw, 2),
            'tingkat_psw': tk_psw,
            'persen_pot_psw': pot_psw,
        })
        result.append(row)

    result.sort(key=lambda r: (str(r['finger_id']), r['tgl_kerja']))
    for i, r in enumerate(result, 1):
        r['no'] = i
    return result


def api_normalisasi_import_finger():
    """TAB 1 - View From Finger (stateless per-user session filter, bebas race condition)."""
    try:
        tgl_awal_str = request.args.get('tgl_awal', '').strip()
        tgl_akhir_str = request.args.get('tgl_akhir', '').strip()
        f1 = request.args.get('filter_field1', '').strip()
        v1 = request.args.get('filter_value1', '').strip()
        f2 = request.args.get('filter_field2', '').strip()
        v2 = request.args.get('filter_value2', '').strip()

        if not tgl_awal_str or not tgl_akhir_str:
            return jsonify({'error': 'Tanggal periode kosong', 'data': []}), 400

        data = _fetch_finger_logs_for_normalisasi(tgl_awal_str, tgl_akhir_str, f1, v1, f2, v2)
        session['normalisasi_params'] = {
            'tgl_awal': tgl_awal_str,
            'tgl_akhir': tgl_akhir_str,
            'f1': f1, 'v1': v1, 'f2': f2, 'v2': v2,
        }
        if not data:
            return jsonify({'success': True, 'data': [], 'message': 'Data Log Finger Print Kosong'})
        return jsonify({'success': True, 'data': data, 'total': len(data)})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e, extra={'data': []})


def api_normalisasi_process():
    """TAB 2 - Normalisasi (menghitung langsung dari database berdasarkan filter user di session/payload)."""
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

        result = _compute_normalisasi_rows(tgl_awal_str, tgl_akhir_str, default_tdk_check, f1, v1, f2, v2)
        if not result:
            return jsonify({'error': 'Data Log Finger Print Kosong, silakan Impor dulu di tab View From Finger'}), 404

        session['normalisasi_params'] = {
            'tgl_awal': tgl_awal_str,
            'tgl_akhir': tgl_akhir_str,
            'default_tdk_check': float(default_tdk_check),
            'f1': f1, 'v1': v1, 'f2': f2, 'v2': v2,
        }
        return jsonify({'success': True, 'data': result, 'total': len(result)})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_normalisasi_export():
    """TAB 2 - Export hasil normalisasi ke tabel absensi (stateless per-user)."""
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

        rows = _compute_normalisasi_rows(tgl_awal_str, tgl_akhir_str, default_tdk_check, f1, v1, f2, v2)
        if not rows:
            return jsonify({'error': 'Tidak ada data hasil normalisasi. Jalankan Normalisasi dulu.'}), 400

        saved = 0
        for r in rows:
            tgl_kerja = _safe_date(r['tgl_kerja'])
            peg = Pegawai.query.filter_by(nip=r['nip']).first()
            if not peg:
                continue

            jam_in = datetime.strptime(f"{r['tgl_kerja']} {r['jam_in']}", '%Y-%m-%d %H:%M:%S')
            jam_out = datetime.strptime(f"{r['tgl_kerja']} {r['jam_out']}", '%Y-%m-%d %H:%M:%S')
            baku_in = datetime.strptime(f"{r['tgl_kerja']} {r['jam_baku_in']}", '%Y-%m-%d %H:%M')
            baku_out = datetime.strptime(f"{r['tgl_kerja']} {r['jam_baku_out']}", '%Y-%m-%d %H:%M')

            existing = Absensi.query.filter_by(pegawai_id=peg.id, tgl_kerja=tgl_kerja).first()
            if not existing:
                existing = Absensi(pegawai_id=peg.id, tgl_kerja=tgl_kerja)
                db.session.add(existing)

            existing.shift_id = r.get('shift_id')
            existing.jam_masuk = jam_in if r['is_valid_in'] else None
            existing.jam_pulang = jam_out if r['is_valid_out'] else None
            existing.jam_baku_masuk = baku_in
            existing.jam_baku_pulang = baku_out
            existing.transaksi_in = 'LogFP'
            existing.transaksi_out = 'LogFP'
            existing.tingkat_tlm = r['tingkat_tlm'] or None
            existing.awal_tlm_menit = int(round(r['awal_tlm']))
            existing.total_tlm_menit = int(round(r['total_tlm']))
            existing.persen_pot_tlm = r['persen_pot_tlm']
            existing.tingkat_psw = r['tingkat_psw'] or None
            existing.total_psw_menit = int(round(r['total_psw']))
            existing.persen_pot_psw = r['persen_pot_psw']
            existing.is_in_valid = bool(r['is_valid_in'])
            existing.is_out_valid = bool(r['is_valid_out'])
            existing.updated_in_by = _actor()
            existing.updated_in_at = datetime.now()
            existing.updated_out_by = _actor()
            existing.updated_out_at = datetime.now()
            saved += 1

        db.session.commit()
        return jsonify({'success': True, 'message': f'{saved} data absensi berhasil di-export'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_normalisasi_absensi_view():
    """TAB 3 - View Data Absensi (Hasil Export)."""
    try:
        tgl_awal_str = request.args.get('tgl_awal', '')
        tgl_akhir_str = request.args.get('tgl_akhir', '')
        if not tgl_awal_str or not tgl_akhir_str:
            return jsonify({'error': 'Tanggal periode kosong', 'data': []})

        tgl_awal = _safe_date(tgl_awal_str)
        tgl_akhir = _safe_date(tgl_akhir_str)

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
    """TAB 4 - ambil tanggal closing absensi saat ini."""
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
    """TAB 4 - simpan / update tanggal closing absensi."""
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

def _get_eligible_pegawai_by_unit(unit_kerja_id: int, tgl_date):
    subq_peg_ids = (
        db.session.query(KetidakhadiranDinas.pegawai_id)
        .filter(
            KetidakhadiranDinas.kategori.in_(['Sakit', 'Cuti']),
            KetidakhadiranDinas.tgl_awal <= tgl_date,
            KetidakhadiranDinas.tgl_akhir >= tgl_date,
        )
    )
    return (
        Pegawai.query.options(joinedload(Pegawai.golongan_ref))
        .filter(
            Pegawai.unit_kerja_id == unit_kerja_id,
            Pegawai.is_keluar.is_(False),
            ~Pegawai.id.in_(subq_peg_ids),
        )
        .order_by(Pegawai.nama.asc())
        .all()
    )


def _generate_acak_jam_list(tgl_str, pegawai_list, acak_in=True, acak_out=True, default_out='16:00'):
    tgl_date = _safe_date(tgl_str)
    jam_kerja = _resolve_shift(tgl_date)
    baku_in_str = jam_kerja.jam_masuk.strftime('%H:%M') if jam_kerja and jam_kerja.jam_masuk else '07:30'
    baku_out_str = jam_kerja.jam_pulang.strftime('%H:%M') if jam_kerja and jam_kerja.jam_pulang else default_out

    in_h, in_m = map(int, baku_in_str.split(':'))
    out_h, out_m = map(int, baku_out_str.split(':'))

    result = []
    for i, peg in enumerate(pegawai_list):
        nama = peg.get('nama', '')
        no = i + 1
        konstanta, batas_max = 9, 61
        tambahan = (no + konstanta + ((len(nama) + no) * no)) % batas_max
        jam_pulang_tambah = tambahan + len(nama) if tambahan < 7 else tambahan - (no % 7)

        tot_in = max(in_h * 60 + in_m - tambahan, 0)
        tot_out = out_h * 60 + out_m + jam_pulang_tambah

        result.append({
            'nip': peg.get('nip', ''),
            'nama': nama,
            'jam_in': f"{tot_in // 60:02d}:{tot_in % 60:02d}" if acak_in else '',
            'jam_out': f"{tot_out // 60:02d}:{tot_out % 60:02d}" if acak_out else '',
            'jam_baku_in': baku_in_str,
            'jam_baku_out': baku_out_str,
        })
    return result


def data_absensi_pegawai_manual():
    unit_kerja_list = UnitKerja.query.filter_by(is_aktif=True).order_by(
        UnitKerja.urut_report.asc(), UnitKerja.nama_unit.asc()
    ).all()
    return render_template('pages/dashboard_1/Data Absensi Pegawai Absensi Manual.html', unit_kerja_list=unit_kerja_list)


def api_inject_absensi_get_pegawai():
    unit_kerja_id = request.args.get('unit_kerja_id', '')
    tgl = request.args.get('tgl', '')
    if not unit_kerja_id or not tgl:
        return jsonify({'error': 'Unit Kerja dan Tanggal harus diisi', 'data': []})
    try:
        peg_list = _get_eligible_pegawai_by_unit(int(unit_kerja_id), _safe_date(tgl))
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
        result = _generate_acak_jam_list(tgl, pegawai_list, data.get('acak_in', True), data.get('acak_out', True), '16:00')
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

        tgl_date = _safe_date(tgl)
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
    unit_kerja_list = UnitKerja.query.filter_by(is_aktif=True).order_by(
        UnitKerja.urut_report.asc(), UnitKerja.nama_unit.asc()
    ).all()
    return render_template('pages/dashboard_1/Data Absensi Pegawai Lembur Manual.html', unit_kerja_list=unit_kerja_list)


def api_inject_lembur_get_pegawai():
    return api_inject_absensi_get_pegawai()


def api_inject_lembur_acak_jam():
    try:
        data = request.get_json() or {}
        tgl = data.get('tgl', '')
        pegawai_list = data.get('pegawai', [])
        if not tgl or not pegawai_list:
            return jsonify({'error': 'Data tidak lengkap'})
        result = _generate_acak_jam_list(tgl, pegawai_list, data.get('acak_in', True), data.get('acak_out', True), '10:30')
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

        tgl_date = _safe_date(tgl)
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
    unit_kerja_list = UnitKerja.query.filter_by(is_aktif=True).order_by(
        UnitKerja.urut_report.asc(), UnitKerja.nama_unit.asc()
    ).all()
    return render_template('pages/dashboard_1/Data Absensi Trace Tunjangan.html', unit_kerja_list=unit_kerja_list)


def api_trace_tunjangan():
    """API Trace Tunjangan."""
    try:
        tgl_awal_str = request.args.get('tgl_awal', '')
        tgl_akhir_str = request.args.get('tgl_akhir', '')
        unit_kerja_ids = [int(x) for x in request.args.getlist('unit_kerja[]') if str(x).isdigit()]

        if not tgl_awal_str or not tgl_akhir_str:
            return jsonify({'error': 'Tanggal periode kosong', 'data': []})

        tgl_awal_date = _safe_date(tgl_awal_str)
        tgl_akhir_date = _safe_date(tgl_akhir_str)
        today = datetime.now().date()
        if today < tgl_awal_date:
            return jsonify({'error': 'Tgl server lebih kecil dari tgl awal periode', 'data': []})
        if today < tgl_akhir_date:
            tgl_akhir_date = today

        kalender_rows = Kalender.query.filter(Kalender.tgl_kerja.between(tgl_awal_date, tgl_akhir_date)).all()
        kal_map = {k.tgl_kerja: k.is_libur for k in kalender_rows}

        abs_q = (
            db.session.query(Absensi, Pegawai)
            .join(Pegawai, Absensi.pegawai_id == Pegawai.id)
            .outerjoin(Kalender, Absensi.tgl_kerja == Kalender.tgl_kerja)
            .filter(Absensi.tgl_kerja.between(tgl_awal_date, tgl_akhir_date))
            .filter(db.or_(Kalender.is_libur.is_(False), Kalender.is_libur.is_(None)))
        )
        if unit_kerja_ids:
            abs_q = abs_q.filter(Pegawai.unit_kerja_id.in_(unit_kerja_ids))

        absensi_dict = defaultdict(dict)
        for a, p in abs_q.all():
            absensi_dict[p.id][a.tgl_kerja] = a

        peg_q = (
            db.session.query(Pegawai, UnitKerja, Jabatan)
            .join(UnitKerja, Pegawai.unit_kerja_id == UnitKerja.id)
            .outerjoin(Jabatan, Pegawai.jabatan_id == Jabatan.id)
            .filter(
                db.or_(Pegawai.tgl_masuk.is_(None), Pegawai.tgl_masuk <= tgl_akhir_date),
                db.or_(
                    Pegawai.is_keluar.is_(False),
                    db.and_(Pegawai.is_keluar.is_(True), Pegawai.tgl_keluar >= tgl_awal_date),
                ),
            )
        )
        if unit_kerja_ids:
            peg_q = peg_q.filter(Pegawai.unit_kerja_id.in_(unit_kerja_ids))

        pegawai_rows = peg_q.order_by(
            Jabatan.urut_jabatan.asc(), Pegawai.class_level.desc(), Pegawai.nip.asc()
        ).all()
        if not pegawai_rows:
            return jsonify({'error': 'Data pegawai tidak ditemukan', 'data': []})

        potongan_list = AturanPotongan.query.filter(AturanPotongan.tgl_mulai <= tgl_akhir_date).all()
        dl_q = (
            KetidakhadiranDinas.query.filter(
                KetidakhadiranDinas.kategori == 'DinasLuar',
                KetidakhadiranDinas.status_uang_makan.is_(True),
                KetidakhadiranDinas.tgl_awal <= tgl_akhir_date,
                KetidakhadiranDinas.tgl_akhir >= tgl_awal_date,
            )
            .all()
        )
        dl_dict = defaultdict(list)
        for dl in dl_q:
            dl_dict[dl.pegawai_id].append(dl)

        class_tunjangan = {}
        for c in (
            MasterTunkinClass.query.filter(MasterTunkinClass.tgl_mulai <= tgl_akhir_date)
            .order_by(MasterTunkinClass.tgl_mulai.desc())
            .all()
        ):
            if c.class_level not in class_tunjangan:
                class_tunjangan[c.class_level] = float(c.nominal_tunjangan or 0)

        pot_ta = next((float(p.persen_pot or 0) for p in potongan_list if p.kategori == 'HUKUMAN' and p.tingkat == 'TA'), 3.0)
        pot_dl_4bln = next((float(p.persen_pot or 0) for p in potongan_list if p.kategori == 'DINASLUAR'), 0.0)

        data = []
        for no, (peg, unit, jabatan) in enumerate(pegawai_rows, 1):
            tunjangan = class_tunjangan.get(peg.class_level, 0.0)
            persen_pot = 0.0
            d = peg.tgl_masuk if peg.tgl_masuk and peg.tgl_masuk > tgl_awal_date else tgl_awal_date
            abs_by_date = absensi_dict.get(peg.id, {})
            dl_list = dl_dict.get(peg.id, [])

            while d <= tgl_akhir_date:
                is_libur = kal_map.get(d, d.weekday() >= 5)
                if not is_libur:
                    a = abs_by_date.get(d)
                    if a:
                        trx = (a.transaksi_in or '').strip().lower()
                        if trx in ('alpa', 'sakit', 'ijin'):
                            persen_pot += float(a.persen_pot_tlm or 0)
                        elif trx != 'dinasluar':
                            persen_pot += float(a.persen_pot_tlm or 0) + float(a.persen_pot_psw or 0)
                    else:
                        persen_pot += pot_ta

                    for dl in dl_list:
                        if dl.tgl_awal and dl.tgl_awal + timedelta(days=120) <= d <= (dl.tgl_akhir or d):
                            persen_pot += pot_dl_4bln

                d += timedelta(days=1)

            nilai_pot = tunjangan * (persen_pot / 100.0) if persen_pot > 0 else 0.0
            jumlah_dibayar = tunjangan - nilai_pot
            data.append({
                'no': no,
                'nip': peg.nip,
                'nama': peg.nama,
                'status_peg': peg.status_kepegawaian,
                'jabatan': jabatan.nama_jabatan if jabatan else '-',
                'tmt_jabatan': peg.tmt_jabatan.strftime('%d/%m/%Y') if peg.tmt_jabatan else '-',
                'class_id': peg.class_level or '',
                'tunjangan': tunjangan,
                'persen_pot': round(persen_pot, 2),
                'nilai_pot': round(nilai_pot, 2),
                'jumlah_dibayar': round(jumlah_dibayar, 2),
            })

        return jsonify({'success': True, 'data': data, 'total': len(data)})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e, extra={'data': []})


def data_absensi_trace():
    return render_template('pages/dashboard_1/Data Absensi Trace.html')


def api_trace_absensi():
    try:
        tgl_awal = _safe_date(request.args.get('tgl_awal', ''))
        tgl_akhir = _safe_date(request.args.get('tgl_akhir', ''))
        f1 = request.args.get('filter_field1', '').strip()
        v1 = request.args.get('filter_value1', '').strip()
        f2 = request.args.get('filter_field2', '').strip()
        v2 = request.args.get('filter_value2', '').strip()

        if not tgl_awal or not tgl_akhir:
            return jsonify({'error': 'Tanggal periode kosong', 'data': []})

        query = (
            db.session.query(Absensi, Pegawai, UnitKerja)
            .join(Pegawai, Absensi.pegawai_id == Pegawai.id)
            .join(UnitKerja, Pegawai.unit_kerja_id == UnitKerja.id)
            .filter(Absensi.tgl_kerja.between(tgl_awal, tgl_akhir))
        )
        fmap = {
            'FingerID': Pegawai.finger_id,
            'NIP': Pegawai.nip,
            'Nama': Pegawai.nama,
            'UnitKerjaName': UnitKerja.nama_unit,
            'TransaksiIn': Absensi.transaksi_in,
            'TransaksiOut': Absensi.transaksi_out,
            'TingkatTLM': Absensi.tingkat_tlm,
            'TingkatPSW': Absensi.tingkat_psw,
        }
        for fld, val in ((f1, v1), (f2, v2)):
            if fld and val and fld in fmap:
                query = query.filter(fmap[fld].ilike(f'%{val}%'))

        results = query.order_by(Pegawai.nip.asc(), Absensi.tgl_kerja.asc()).all()
        data = []
        for i, (ab, peg, unit) in enumerate(results, 1):
            trx_in = (ab.transaksi_in or '').strip()
            if trx_in.upper() == 'MANUAL':
                trx_in = 'LogFP'
            show_jam = trx_in.upper() == 'LOGFP' or (not ab.status_uang_makan)

            nama_upd_in = ab.updated_in_by or ''
            if nama_upd_in and ab.updated_in_at:
                nama_upd_in += f" {ab.updated_in_at.strftime('%d/%m/%Y %H:%M')}"
            nama_upd_out = ab.updated_out_by or ''
            if nama_upd_out and ab.updated_out_at:
                nama_upd_out += f" {ab.updated_out_at.strftime('%d/%m/%Y %H:%M')}"

            data.append({
                'no': i,
                'nip': peg.nip,
                'nama': peg.nama,
                'finger_id': peg.finger_id or '',
                'tgl_kerja': ab.tgl_kerja.strftime('%d %b %Y') if ab.tgl_kerja else '',
                'hari': ab.tgl_kerja.strftime('%A') if ab.tgl_kerja else '',
                'jam_baku_in': ab.jam_baku_masuk.strftime('%H:%M') if show_jam and ab.jam_baku_masuk else '',
                'jam_baku_out': ab.jam_baku_pulang.strftime('%H:%M') if show_jam and ab.jam_baku_pulang else '',
                'jam_in': ab.jam_masuk.strftime('%H:%M') if show_jam and ab.jam_masuk else '',
                'jam_out': ab.jam_pulang.strftime('%H:%M') if show_jam and ab.jam_pulang else '',
                'awal_tlm': ab.awal_tlm_menit if show_jam else '',
                'total_tlm': ab.total_tlm_menit if show_jam else '',
                'persen_pot_tlm': float(ab.persen_pot_tlm or 0) if show_jam else '',
                'persen_pot_psw': float(ab.persen_pot_psw or 0) if show_jam else '',
                'tingkat_tlm': (ab.tingkat_tlm or '') if show_jam else '',
                'total_psw': ab.total_psw_menit if show_jam else '',
                'tingkat_psw': (ab.tingkat_psw or '') if show_jam else '',
                'transaksi_in': trx_in,
                'transaksi_out': ab.transaksi_out or '',
                'is_valid_in': bool(ab.is_in_valid),
                'is_valid_out': bool(ab.is_out_valid),
                'is_valid_tgl': bool(ab.is_in_valid and ab.is_out_valid),
                'nama_update_in': nama_upd_in,
                'nama_update_out': nama_upd_out,
                'unit_kerja': unit.nama_unit if unit else '',
            })

        return jsonify({'success': True, 'data': data, 'total': len(data)})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e, extra={'data': []})


# ==============================================================================
# CARI ABSENSI (NON FINGER, NORMALISASI, MANUAL, LEMBUR MANUAL)
# ==============================================================================

def _query_log_finger(sumber_filter=None):
    tgl_awal_str = request.args.get('tgl_awal', '')
    tgl_akhir_str = request.args.get('tgl_akhir', '')
    f1 = request.args.get('filter_field1', '').strip()
    v1 = request.args.get('filter_value1', '').strip()
    f2 = request.args.get('filter_field2', '').strip()
    v2 = request.args.get('filter_value2', '').strip()

    query = (
        db.session.query(LogFingerMentah, Pegawai, UnitKerja)
        .outerjoin(Pegawai, LogFingerMentah.pegawai_id == Pegawai.id)
        .outerjoin(UnitKerja, Pegawai.unit_kerja_id == UnitKerja.id)
        .filter(LogFingerMentah.status_scan.in_(['IN', 'OUT']))
    )
    if sumber_filter:
        query = query.filter(LogFingerMentah.sumber.in_(sumber_filter))

    if tgl_awal_str and tgl_akhir_str:
        tgl_awal = datetime.strptime(tgl_awal_str, '%Y-%m-%d')
        tgl_akhir = datetime.strptime(tgl_akhir_str, '%Y-%m-%d') + timedelta(days=1)
        query = query.filter(LogFingerMentah.waktu >= tgl_awal, LogFingerMentah.waktu < tgl_akhir)

    fmap = {
        'NIP': Pegawai.nip,
        'Nama': Pegawai.nama,
        'UnitKerjaName': UnitKerja.nama_unit,
        'Status': LogFingerMentah.status_scan,
        'FingerID': LogFingerMentah.finger_id,
        'Transaksi': LogFingerMentah.sumber,
        'UpdateBy': LogFingerMentah.created_by,
    }
    for fld, val in ((f1, v1), (f2, v2)):
        if fld and val and fld in fmap:
            query = query.filter(fmap[fld].ilike(f'%{val}%'))

    results = query.order_by(LogFingerMentah.waktu.desc()).limit(500).all()
    data = []
    for i, (tr, peg, unit) in enumerate(results, 1):
        data.append({
            'no': i,
            'id': tr.id,
            'nama': peg.nama if peg else '-',
            'nip': peg.nip if peg else (tr.finger_id or '-'),
            'finger_id': tr.finger_id or '',
            'tanggal': tr.waktu.strftime('%d %b %Y') if tr.waktu else '',
            'jam': tr.waktu.strftime('%H:%M:%S') if tr.waktu else '',
            'waktu_raw': tr.waktu.strftime('%Y-%m-%d %H:%M:%S') if tr.waktu else '',
            'status': tr.status_scan or '',
            'transaksi': tr.sumber or tr.keterangan or '',
            'mesin': tr.mesin_ip or '',
            'unit_kerja': unit.nama_unit if unit else '-',
            'update_by': tr.created_by or '',
            'update_date': tr.updated_at.strftime('%d/%m/%Y %H:%M') if tr.updated_at else '',
            'ket_inject': peg.nip if peg else '',
            'ref_inject': tr.ref_dokumen or '',
        })
    return data


def cari_absensi_non_finger():
    return render_template('pages/dashboard_1/Cari Absensi Non Finger.html')


def api_cari_absensi_non_finger():
    try:
        data = _query_log_finger(['MANUAL_NON_FINGER'])
        return jsonify({'success': True, 'data': data, 'total': len(data)})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e, extra={'data': []})


def cari_absensi_normalisasi_finger():
    return render_template('pages/dashboard_1/Cari Absensi Normalisasi Absensi Finger.html')


def api_cari_absensi_normalisasi_finger():
    try:
        data = _query_log_finger(None)
        return jsonify({'success': True, 'data': data, 'total': len(data)})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e, extra={'data': []})


def cari_absensi_pegawai_manual():
    return render_template('pages/dashboard_1/Cari Absensi Pegawai Absen Manual.html')


def api_cari_absensi_manual():
    try:
        data = _query_log_finger(['INJECT', 'MANUAL_NON_FINGER'])
        return jsonify({'success': True, 'data': data, 'total': len(data)})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e, extra={'data': []})


def api_cari_absensi_manual_delete():
    try:
        data = request.get_json() or {}
        log_id = data.get('id')
        finger_id = data.get('finger_id', '')
        waktu = data.get('waktu', '')

        if log_id and str(log_id).isdigit():
            row = db.session.get(LogFingerMentah, int(log_id))
            deleted = 0
            if row:
                db.session.delete(row)
                deleted = 1
        elif finger_id and waktu:
            deleted = LogFingerMentah.query.filter(
                LogFingerMentah.finger_id == str(finger_id),
                LogFingerMentah.waktu == datetime.strptime(waktu, '%Y-%m-%d %H:%M:%S'),
                LogFingerMentah.sumber.in_(['INJECT', 'MANUAL_NON_FINGER']),
            ).delete()
        else:
            return jsonify({'error': 'Data tidak lengkap'})

        db.session.commit()
        return jsonify({'success': True, 'message': f'{deleted} data berhasil dihapus'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_cari_absensi_manual_update():
    try:
        data = request.get_json() or {}
        log_id = data.get('id')
        finger_id = data.get('finger_id', '')
        waktu_lama = data.get('waktu_lama', '')
        jam_baru = data.get('jam_baru', '')
        status = data.get('status', '')

        if not jam_baru:
            return jsonify({'error': 'Data tidak lengkap'})

        row = db.session.get(LogFingerMentah, int(log_id)) if log_id and str(log_id).isdigit() else None
        if not row and finger_id and waktu_lama:
            row = LogFingerMentah.query.filter(
                LogFingerMentah.finger_id == str(finger_id),
                LogFingerMentah.waktu == datetime.strptime(waktu_lama, '%Y-%m-%d %H:%M:%S'),
            ).first()

        if not row:
            return jsonify({'error': 'Data log tidak ditemukan'})

        tgl = row.waktu.strftime('%Y-%m-%d')
        jam_clean = jam_baru.strip()
        if len(jam_clean) == 5:
            row.waktu = datetime.strptime(f"{tgl} {jam_clean}", '%Y-%m-%d %H:%M')
        else:
            row.waktu = datetime.strptime(f"{tgl} {jam_clean}", '%Y-%m-%d %H:%M:%S')
        if status in ('IN', 'OUT'):
            row.status_scan = status
        row.created_by = _actor()
        db.session.commit()
        return jsonify({'success': True, 'message': 'Data berhasil diupdate'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def cari_absensi_pegawai_lembur_manual():
    return render_template('pages/dashboard_1/Cari Absensi Pegawai Lembur Manual.html')


def api_cari_lembur_manual():
    try:
        tgl_awal_str = request.args.get('tgl_awal', '')
        tgl_akhir_str = request.args.get('tgl_akhir', '')
        f1 = request.args.get('filter_field1', '').strip()
        v1 = request.args.get('filter_value1', '').strip()
        f2 = request.args.get('filter_field2', '').strip()
        v2 = request.args.get('filter_value2', '').strip()

        query = (
            db.session.query(Lembur, Pegawai, UnitKerja)
            .join(Pegawai, Lembur.pegawai_id == Pegawai.id)
            .outerjoin(UnitKerja, Pegawai.unit_kerja_id == UnitKerja.id)
        )
        if tgl_awal_str and tgl_akhir_str:
            query = query.filter(
                Lembur.tgl_kerja.between(_safe_date(tgl_awal_str), _safe_date(tgl_akhir_str))
            )

        fmap = {
            'NIP': Pegawai.nip,
            'Nama': Pegawai.nama,
            'UnitKerjaName': UnitKerja.nama_unit,
            'Keterangan': Lembur.keterangan,
            'NoSurat': Lembur.no_surat,
        }
        for fld, val in ((f1, v1), (f2, v2)):
            if fld and val and fld in fmap:
                query = query.filter(fmap[fld].ilike(f'%{val}%'))

        results = query.order_by(Lembur.tgl_kerja.desc(), Pegawai.nama.asc()).limit(500).all()
        data = [
            {
                'no': i,
                'id': lembur.id,
                'nama': peg.nama or '',
                'nip': peg.nip or '',
                'tgl_kerja': lembur.tgl_kerja.strftime('%d %b %Y') if lembur.tgl_kerja else '',
                'jam_in': lembur.jam_in.strftime('%H:%M') if lembur.jam_in else '-',
                'jam_out': lembur.jam_out.strftime('%H:%M') if lembur.jam_out else '-',
                'jam_baku_in': lembur.jam_baku_in.strftime('%H:%M') if lembur.jam_baku_in else '-',
                'jam_baku_out': lembur.jam_baku_out.strftime('%H:%M') if lembur.jam_baku_out else '-',
                'keterangan': lembur.keterangan or '',
                'no_surat': lembur.no_surat or '',
                'unit_kerja': unit.nama_unit if unit else '-',
                'update_by': lembur.updated_by or '',
                'update_date': lembur.updated_at.strftime('%d/%m/%Y %H:%M') if lembur.updated_at else '',
            }
            for i, (lembur, peg, unit) in enumerate(results, 1)
        ]
        return jsonify({'success': True, 'data': data, 'total': len(data)})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e, extra={'data': []})


def api_cari_lembur_manual_delete():
    try:
        data = request.get_json() or {}
        lembur_id = data.get('id', '')
        if not lembur_id:
            return jsonify({'error': 'ID tidak ditemukan'})
        result = Lembur.query.filter_by(id=int(lembur_id)).delete()
        db.session.commit()
        return jsonify({'success': True, 'message': f'{result} data berhasil dihapus'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_cari_lembur_manual_update():
    try:
        data = request.get_json() or {}
        lembur_id = data.get('id', '')
        if not lembur_id:
            return jsonify({'error': 'ID tidak ditemukan'})

        lembur = db.session.get(Lembur, int(lembur_id))
        if not lembur:
            return jsonify({'error': 'Data tidak ditemukan'})

        tgl = lembur.tgl_kerja.strftime('%Y-%m-%d') if lembur.tgl_kerja else datetime.now().strftime('%Y-%m-%d')
        if data.get('jam_in'):
            lembur.jam_in = datetime.strptime(f"{tgl} {data['jam_in']}", '%Y-%m-%d %H:%M')
        if data.get('jam_out'):
            lembur.jam_out = datetime.strptime(f"{tgl} {data['jam_out']}", '%Y-%m-%d %H:%M')
        if data.get('keterangan'):
            lembur.keterangan = data['keterangan']
        if data.get('no_surat'):
            lembur.no_surat = data['no_surat']

        lembur.updated_by = _actor()
        db.session.commit()
        return jsonify({'success': True, 'message': 'Data berhasil diupdate'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)
