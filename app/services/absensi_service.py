"""Service kalkulasi absensi, normalisasi fingerprint, TLM/PSW, potongan, dan tunjangan kinerja."""

from collections import defaultdict
from datetime import datetime, timedelta
from sqlalchemy.orm import joinedload

from app import db
from app.models.absensi import Absensi, KetidakhadiranDinas, LogFingerMentah
from app.models.master_absensi import AturanPotongan, JamKerjaShift, Kalender
from app.models.organisasi import Jabatan, MasterGolongan, MasterTunkinClass, Pegawai, UnitKerja
from app.services.datetime_service import jakarta_now, safe_date, time_to_dt


def hitung_potongan(total_tlm, total_psw, tgl_dt, potongan_list):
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


def resolve_shift(tgl_dt, kode_shift=None):
    """Temukan jadwal kerja shift aktif yang berlaku pada tanggal tertentu."""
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


def koreksi_absensi_non_finger(tgl_str, jam_in, jam_out):
    """Simulasi kalkulasi TLM/PSW dan persentase potongan untuk absensi non-finger."""
    tgl_date = safe_date(tgl_str)
    jam_kerja = resolve_shift(tgl_date)
    if not jam_kerja:
        return None, 'Jam kerja tidak ditemukan'

    baku_in_dt = time_to_dt(tgl_date, jam_kerja.jam_masuk, '07:30')
    baku_out_dt = time_to_dt(tgl_date, jam_kerja.jam_pulang, '16:00')
    tgl_in = datetime.strptime(f"{tgl_str} {jam_in}", '%Y-%m-%d %H:%M')
    tgl_out = datetime.strptime(f"{tgl_str} {jam_out}", '%Y-%m-%d %H:%M')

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
        tingkat_tlm, pot_tlm, tingkat_psw, pot_psw = hitung_potongan(total_tlm, total_psw, tgl_date, pots)

    return {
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
    }, None


def fetch_finger_logs_for_normalisasi(tgl_awal_str, tgl_akhir_str, f1='', v1='', f2='', v2=''):
    """Query mentah LogFingerMentah pada rentang periode dengan filter opsional."""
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


def compute_normalisasi_rows(tgl_awal_str, tgl_akhir_str, default_tdk_check, f1='', v1='', f2='', v2=''):
    """Proses normalisasi log fingerprint menjadi baris absensi siap export."""
    xdefault = float(default_tdk_check) + 1
    tgl_awal = safe_date(tgl_awal_str)
    tgl_akhir = safe_date(tgl_akhir_str)
    import_rows = fetch_finger_logs_for_normalisasi(tgl_awal_str, tgl_akhir_str, f1, v1, f2, v2)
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

        baku_in = time_to_dt(tgl_dt.date(), jk.jam_masuk, '07:30')
        baku_out = time_to_dt(tgl_dt.date(), jk.jam_pulang, '16:00')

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
            ('', 0.0, '', 0.0) if is_libur else hitung_potongan(total_tlm, total_psw, tgl_dt, potongan_list)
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


def export_normalisasi_to_absensi(rows, actor):
    """Simpan hasil normalisasi fingerprint ke tabel Absensi."""
    saved = 0
    now = jakarta_now()
    for r in rows:
        tgl_kerja = safe_date(r['tgl_kerja'])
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
        existing.updated_in_by = actor
        existing.updated_in_at = now
        existing.updated_out_by = actor
        existing.updated_out_at = now
        saved += 1
    return saved


def get_eligible_pegawai_by_unit(unit_kerja_id: int, tgl_date):
    """Ambil daftar pegawai aktif per unit yang tidak sedang sakit/cuti pada tanggal target."""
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


def generate_acak_jam_list(tgl_str, pegawai_list, acak_in=True, acak_out=True, default_out='16:00'):
    """Bangkitkan variasi jam masuk/pulang untuk inject absensi/lembur manual."""
    tgl_date = safe_date(tgl_str)
    jam_kerja = resolve_shift(tgl_date)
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


def compute_tunjangan_kinerja_rows(tgl_awal_date, tgl_akhir_date, unit_kerja_ids=None, order_by_nama=False):
    """Mesin perhitungan tunjangan kinerja & potongan terpusat untuk Trace Tunkin maupun Laporan Tunkin."""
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

    if order_by_nama:
        pegawai_rows = peg_q.order_by(Pegawai.nama.asc()).all()
    else:
        pegawai_rows = peg_q.order_by(
            Jabatan.urut_jabatan.asc(), Pegawai.class_level.desc(), Pegawai.nip.asc()
        ).all()

    if not pegawai_rows:
        return []

    peg_ids = [peg.id for peg, _, _ in pegawai_rows]
    potongan_list = AturanPotongan.query.filter(AturanPotongan.tgl_mulai <= tgl_akhir_date).all()
    dl_rows = (
        KetidakhadiranDinas.query.filter(
            KetidakhadiranDinas.kategori == 'DinasLuar',
            KetidakhadiranDinas.status_uang_makan.is_(True),
            KetidakhadiranDinas.tgl_awal <= tgl_akhir_date,
            KetidakhadiranDinas.tgl_akhir >= tgl_awal_date,
            KetidakhadiranDinas.pegawai_id.in_(peg_ids),
        )
        .all()
    )
    dl_dict = defaultdict(list)
    for dl in dl_rows:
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
    for no, (peg, _unit, jabatan) in enumerate(pegawai_rows, 1):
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
                        break

            d += timedelta(days=1)

        nilai_pot = tunjangan * (persen_pot / 100.0) if persen_pot > 0 else 0.0
        jumlah_dibayar = tunjangan - nilai_pot
        tmt_str = peg.tmt_jabatan.strftime('%d/%m/%Y') if peg.tmt_jabatan else '-'
        data.append({
            'no': no,
            'nip': peg.nip,
            'nama': peg.nama,
            'status_peg': peg.status_kepegawaian,
            'jabatan': jabatan.nama_jabatan if jabatan else '-',
            'jabatan_tmt': f"TMT: {tmt_str}",
            'tmt_jabatan': tmt_str,
            'class_id': peg.class_level or '',
            'tunjangan': tunjangan,
            'persen_pot': round(persen_pot, 2),
            'nilai_pot': round(nilai_pot, 2),
            'jumlah_pot': round(nilai_pot, 2),
            'jumlah_dibayar': round(jumlah_dibayar, 2),
            'dibayarkan': jumlah_dibayar,
        })
    return data


def query_trace_absensi(tgl_awal, tgl_akhir, f1='', v1='', f2='', v2=''):
    """Query detail trace absensi pegawai dalam rentang tanggal."""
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
    return data


def query_log_finger(args, sumber_filter=None):
    """Query pencarian LogFingerMentah untuk menu Cari Absensi."""
    tgl_awal_str = args.get('tgl_awal', '')
    tgl_akhir_str = args.get('tgl_akhir', '')
    f1 = args.get('filter_field1', '').strip()
    v1 = args.get('filter_value1', '').strip()
    f2 = args.get('filter_field2', '').strip()
    v2 = args.get('filter_value2', '').strip()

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
    return [
        {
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
        }
        for i, (tr, peg, unit) in enumerate(results, 1)
    ]


def sync_cuti_to_absensi(peg, kd_id, kalender_rows, jenis_cuti, keterangan, actor):
    """Sinkronkan data cuti yang disetujui ke tabel Absensi untuk setiap hari kerja."""
    ref_id = f"CUTI_{kd_id}"
    potongan = AturanPotongan.query.filter_by(kategori='CUTI', tingkat=jenis_cuti).first()
    persen_pot = float(potongan.persen_pot) if potongan else 0.0
    now = jakarta_now()

    for kal in kalender_rows:
        if kal.is_libur:
            continue
        ab = Absensi.query.filter_by(pegawai_id=peg.id, tgl_kerja=kal.tgl_kerja).first()
        if not ab:
            ab = Absensi(pegawai_id=peg.id, tgl_kerja=kal.tgl_kerja)
            db.session.add(ab)

        ab.potongan_tlm_id = potongan.id if potongan else None
        ab.transaksi_in = 'Cuti'
        ab.transaksi_out = 'Cuti'
        ab.ket_in = f"{jenis_cuti}: {keterangan}" if keterangan else jenis_cuti
        ab.ket_out = ab.ket_in
        ab.tingkat_tlm = jenis_cuti
        ab.persen_pot_tlm = persen_pot
        ab.is_in_valid = False
        ab.is_out_valid = False
        ab.pendukung_in = True
        ab.pendukung_out = True
        ab.status_uang_makan = False
        ab.ref_transaksi_id = ref_id
        ab.updated_in_by = actor
        ab.updated_in_at = now


def search_update_pendukung(periode, filter_field='', filter_value='', tingkatan=''):
    """Cari daftar pelanggaran absensi (TLM, PSW, Sakit, Alpa) pada periode YYYY-MM."""
    tahun = int(periode[:4])
    bulan = int(periode[5:7])
    non_reguler = ['dinasluar', 'cuti', 'sakit', 'alpa']

    q1 = (
        db.session.query(
            Absensi.transaksi_in.label('Transac'),
            Absensi.tgl_kerja.label('TglKerja'),
            Absensi.pendukung_in.label('pendukung'),
            Absensi.tingkat_tlm.label('tingkat'),
            Pegawai.nip.label('FingerID'),
            Pegawai.nama.label('Nama'),
            Absensi.ket_in.label('ket'),
            db.literal('IN').label('Transaksi'),
            MasterGolongan.urut_gol.label('Urutan'),
            Absensi.ref_transaksi_id.label('TransaksiIDFrom'),
        )
        .join(Pegawai, Absensi.pegawai_id == Pegawai.id)
        .outerjoin(MasterGolongan, Pegawai.golongan_id == MasterGolongan.id)
        .filter(
            db.extract('year', Absensi.tgl_kerja) == tahun,
            db.extract('month', Absensi.tgl_kerja) == bulan,
            ~db.func.lower(db.func.coalesce(Absensi.transaksi_in, '')).in_(non_reguler),
            Absensi.tingkat_tlm.isnot(None),
            Absensi.tingkat_tlm != '',
        )
    )

    q2 = (
        db.session.query(
            Absensi.transaksi_in.label('Transac'),
            Absensi.tgl_kerja.label('TglKerja'),
            Absensi.pendukung_in.label('pendukung'),
            db.case(
                (db.func.lower(Absensi.transaksi_in) == 'alpa', 'Ijin'),
                else_=Absensi.transaksi_in,
            ).label('tingkat'),
            Pegawai.nip.label('FingerID'),
            Pegawai.nama.label('Nama'),
            Absensi.ket_in.label('ket'),
            db.literal('IN').label('Transaksi'),
            MasterGolongan.urut_gol.label('Urutan'),
            Absensi.ref_transaksi_id.label('TransaksiIDFrom'),
        )
        .join(Pegawai, Absensi.pegawai_id == Pegawai.id)
        .outerjoin(MasterGolongan, Pegawai.golongan_id == MasterGolongan.id)
        .filter(
            db.extract('year', Absensi.tgl_kerja) == tahun,
            db.extract('month', Absensi.tgl_kerja) == bulan,
            db.func.lower(db.func.coalesce(Absensi.transaksi_in, '')).in_(['alpa', 'sakit']),
        )
    )

    q3 = (
        db.session.query(
            Absensi.transaksi_out.label('Transac'),
            Absensi.tgl_kerja.label('TglKerja'),
            Absensi.pendukung_out.label('pendukung'),
            Absensi.tingkat_psw.label('tingkat'),
            Pegawai.nip.label('FingerID'),
            Pegawai.nama.label('Nama'),
            Absensi.ket_out.label('ket'),
            db.literal('OUT').label('Transaksi'),
            MasterGolongan.urut_gol.label('Urutan'),
            Absensi.ref_transaksi_id.label('TransaksiIDFrom'),
        )
        .join(Pegawai, Absensi.pegawai_id == Pegawai.id)
        .outerjoin(MasterGolongan, Pegawai.golongan_id == MasterGolongan.id)
        .filter(
            db.extract('year', Absensi.tgl_kerja) == tahun,
            db.extract('month', Absensi.tgl_kerja) == bulan,
            ~db.func.lower(db.func.coalesce(Absensi.transaksi_in, '')).in_(non_reguler),
            Absensi.tingkat_psw.isnot(None),
            Absensi.tingkat_psw != '',
        )
    )

    if filter_field and filter_value:
        col = Pegawai.nip if filter_field == 'NIP' else (Pegawai.nama if filter_field == 'Nama' else None)
        if col is not None:
            q1 = q1.filter(col.ilike(f'%{filter_value}%'))
            q2 = q2.filter(col.ilike(f'%{filter_value}%'))
            q3 = q3.filter(col.ilike(f'%{filter_value}%'))

    if tingkatan:
        q1 = q1.filter(Absensi.tingkat_tlm == tingkatan)
        q3 = q3.filter(Absensi.tingkat_psw == tingkatan)

    all_results = list(q1.all()) + list(q2.all()) + list(q3.all())
    formatted = [
        {
            'tgl_kerja': row.TglKerja,
            'pendukung': bool(row.pendukung),
            'tingkat': row.tingkat,
            'nip': row.FingerID,
            'nama': row.Nama,
            'keterangan': row.ket,
            'transaksi': row.Transaksi,
            'transac': row.Transac,
            'transaksi_id_from': row.TransaksiIDFrom,
            'urutan': row.Urutan or 999,
        }
        for row in all_results
    ]
    formatted.sort(key=lambda x: (str(x['tgl_kerja'] or ''), x['urutan'], x['nama'] or ''))

    return [
        {
            'no': i,
            'tgl_kerja': item['tgl_kerja'].strftime('%d-%b-%Y') if item['tgl_kerja'] else '-',
            'pendukung': item['pendukung'],
            'tingkat': item['tingkat'] or '',
            'nip': item['nip'] or '',
            'nama': item['nama'] or '',
            'keterangan': item['keterangan'] or '',
            'transaksi': item['transaksi'] or '',
            'transac': item['transac'] or '',
            'transaksi_id_from': item['transaksi_id_from'] or '',
        }
        for i, item in enumerate(formatted[:1000], 1)
    ]


def save_update_pendukung(items, actor):
    """Perbarui status bukti pendukung dan keterangan pada Absensi & KetidakhadiranDinas."""
    saved_count = 0
    now = jakarta_now()
    for item in items:
        tgl_kerja = safe_date(item.get('tgl_kerja'))
        nip = (item.get('nip') or '').strip()
        pendukung = bool(item.get('pendukung', False))
        keterangan = (item.get('keterangan') or '').strip()
        transaksi = item.get('transaksi', '')
        transac = item.get('transac', '')
        transaksi_id_from = item.get('transaksi_id_from', '')

        if not tgl_kerja or not nip:
            continue

        peg = Pegawai.query.filter_by(nip=nip).first()
        if not peg:
            continue

        absensi = Absensi.query.filter_by(pegawai_id=peg.id, tgl_kerja=tgl_kerja).first()
        if not absensi:
            continue

        if transac.upper() in ('DINASLUAR', 'CUTI', 'SAKIT', 'ALPA'):
            absensi.pendukung_in = pendukung
            absensi.ket_in = keterangan[:500] if keterangan else None
            absensi.updated_in_by = actor
            absensi.updated_in_at = now
            absensi.pendukung_out = pendukung
            absensi.ket_out = keterangan[:500] if keterangan else None
            absensi.updated_out_by = actor
            absensi.updated_out_at = now

            if transaksi_id_from and str(transaksi_id_from).split('_')[-1].isdigit():
                kd_id = int(str(transaksi_id_from).split('_')[-1])
                dinas = db.session.get(KetidakhadiranDinas, kd_id)
                if dinas and dinas.pegawai_id == peg.id:
                    dinas.keterangan = keterangan[:500] if keterangan else dinas.keterangan
                    dinas.pendukung_valid = pendukung
                    dinas.updated_by = actor
        else:
            if transaksi == 'IN':
                absensi.pendukung_in = pendukung
                absensi.ket_in = keterangan[:500] if keterangan else None
                absensi.updated_in_by = actor
                absensi.updated_in_at = now
            elif transaksi == 'OUT':
                absensi.pendukung_out = pendukung
                absensi.ket_out = keterangan[:500] if keterangan else None
                absensi.updated_out_by = actor
                absensi.updated_out_at = now

        saved_count += 1
    return saved_count
