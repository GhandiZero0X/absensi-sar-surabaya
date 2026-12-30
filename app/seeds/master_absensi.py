from datetime import date, time, timedelta
from app import db
from app.models.organisasi import UnitKerja
from app.models.master_absensi import (
    Kalender,
    MesinFingerprint,
    JamKerjaShift,
    AturanPotongan,
    MasterTunjangan,
)
from app.seeds.master_organisasi import _get_or_create


def seed_master_absensi():
    """Seed kalender kerja, mesin fingerprint, jam kerja/shift, aturan potongan, dan tunjangan."""
    today = date.today()
    start_cal = date(today.year, 1, 1)
    end_cal = date(today.year + 1, 1, 31)

    existing_dates = {
        row[0]
        for row in db.session.query(Kalender.tgl_kerja)
        .filter(Kalender.tgl_kerja.between(start_cal, end_cal))
        .all()
    }
    libur_tetap = {(1, 1), (5, 1), (8, 17), (12, 25)}
    cur = start_cal
    new_cal = []
    while cur <= end_cal:
        if cur not in existing_dates:
            is_weekend = cur.weekday() >= 5
            is_holiday = (cur.month, cur.day) in libur_tetap
            ket = 'Libur Nasional' if is_holiday else ('Akhir Pekan' if is_weekend else 'Hari Kerja')
            new_cal.append(
                Kalender(
                    tgl_kerja=cur,
                    is_libur=(is_weekend or is_holiday),
                    keterangan=ket,
                    updated_by='system',
                )
            )
        cur += timedelta(days=1)
    if new_cal:
        db.session.bulk_save_objects(new_cal)
        db.session.flush()

    unit_map = {u.kode_unit: u for u in UnitKerja.query.all()}

    mesin_data = [
        ('1', '192.168.80.99', 'Mesin Fingerprint Kantor Pusat Surabaya'),
        ('2', '192.168.80.22', 'Mesin Fingerprint Pos SAR Jember'),
        ('3', '192.168.80.33', 'Mesin Fingerprint Pos SAR Trenggalek'),
        ('6', '192.168.80.55', 'Mesin Fingerprint Pos SAR Banyuwangi'),
    ]
    for kode_unit, ip, nama in mesin_data:
        _get_or_create(
            MesinFingerprint,
            ip_host=ip,
            defaults={
                'unit_kerja_id': unit_map[kode_unit].id,
                'nama_mesin': nama,
                'is_aktif': True,
            },
        )

    tgl_berlaku = date(2024, 1, 1)
    shift_data = [
        ('REG_SD', 'Reguler Senin-Kamis', 'reguler', time(7, 30), time(16, 0), False, time(5, 30), time(12, 0), time(12, 1), time(19, 0), True, 'Jam Kerja Normal'),
        ('REG_JM', 'Reguler Jumat', 'reguler', time(7, 30), time(16, 30), False, time(5, 30), time(12, 0), time(12, 1), time(19, 30), True, 'Jam Kerja Jumat'),
        ('1', 'Shift 1 (Siaga Pagi)', 'piket_siaga', time(8, 0), time(20, 0), False, time(6, 0), time(12, 0), time(18, 0), time(22, 0), False, 'PiketSiaga'),
        ('2', 'Shift 2 (Siaga Malam)', 'piket_siaga', time(20, 0), time(8, 0), True, time(18, 0), time(22, 0), time(6, 0), time(10, 0), False, 'PiketSiaga'),
        ('LONG', 'LONG Shift', 'piket_siaga', time(0, 0), time(23, 59), False, time(0, 0), time(12, 0), time(12, 1), time(23, 59), False, 'PiketSiaga'),
    ]
    for kode, nama, jenis, j_in, j_out, lintas, si_s, si_e, so_s, so_e, tlm1, agenda in shift_data:
        _get_or_create(
            JamKerjaShift,
            kode_shift=kode,
            tgl_mulai_berlaku=tgl_berlaku,
            defaults={
                'nama_shift': nama,
                'jenis_jadwal': jenis,
                'jam_masuk': j_in,
                'jam_pulang': j_out,
                'lintas_hari': lintas,
                'scan_in_start': si_s,
                'scan_in_end': si_e,
                'scan_out_start': so_s,
                'scan_out_end': so_e,
                'penggantian_tlm1': tlm1,
                'agenda': agenda,
                'is_aktif': True,
                'updated_by': 'system',
            },
        )

    potongan_data = [
        ('TLM', 'TLM-1', 'Terlambat Tk-1', 0.50, 1, 30, True, None, 0, None),
        ('TLM', 'TLM-2', 'Terlambat Tk-2', 1.00, 31, 60, True, None, 0, None),
        ('TLM', 'TLM-3', 'Terlambat Tk-3', 1.25, 61, 90, True, None, 0, None),
        ('TLM', 'TLM-4', 'Terlambat Tk-4', 1.50, 91, 1000, True, None, 0, None),
        ('PSW', 'PSW-1', 'Pulang Sebelum Waktu Tk-1', 0.50, 1, 30, True, None, 0, None),
        ('PSW', 'PSW-2', 'Pulang Sebelum Waktu Tk-2', 1.00, 31, 60, True, None, 0, None),
        ('PSW', 'PSW-3', 'Pulang Sebelum Waktu Tk-3', 1.25, 61, 90, True, None, 0, None),
        ('PSW', 'PSW-4', 'Pulang Sebelum Waktu Tk-4', 1.50, 91, 1000, True, None, 0, None),
        ('DINASLUAR', 'DL', 'Dinas Luar', 0.00, 1, 30, True, None, 0, None),
        ('SAKIT', 'S-1', 'Sakit Surat Dokter 1-2 Hari', 0.00, 1, 2, True, None, 0, None),
        ('SAKIT', 'S-5', 'Sakit Tanpa Surat Dokter', 5.00, 1, 30, False, None, 0, None),
        ('IJIN', 'I', 'Ijin', 5.00, 1, 30, True, None, 0, None),
        ('CUTI', 'CT', 'Cuti Tahunan', 0.00, 1, 12, True, None, 0, None),
        ('HUKUMAN', 'HDR', 'Hukuman Disiplin Ringan', 20.00, 5, 10, True, 'Teguran Tertulis', 2, 'Bulan'),
        ('HUKUMAN', 'HDS', 'Hukuman Disiplin Sedang', 50.00, 11, 20, True, 'Penundaan Kenaikan Gaji Berkala', 6, 'Bulan'),
        ('HUKUMAN', 'HDB', 'Hukuman Disiplin Berat', 100.00, 21, 999, True, 'Pemberhentian / Pembebasan Jabatan', 12, 'Bulan'),
    ]
    for kat, tkt, nama, pct, r_aw, r_ak, pend, tind, dur, sat in potongan_data:
        _get_or_create(
            AturanPotongan,
            kategori=kat,
            tingkat=tkt,
            tgl_mulai=tgl_berlaku,
            defaults={
                'nama_potongan': nama,
                'persen_pot': pct,
                'range_awal': r_aw,
                'range_akhir': r_ak,
                'butuh_pendukung': pend,
                'tindakan': tind,
                'durasi_pot': dur,
                'satuan_durasi': sat,
                'updated_by': 'system',
            },
        )

    tunjangan_data = [
        ('U.Makan', 'Absensi', 37000, 1, None, None, 'PNS', 'PMK No. 49 Tahun 2023'),
        ('U.Siaga', 'Piket Siaga', 75000, 1, 'Rescuer', '1', 'PNS', 'SK Kepala Kantor SAR Surabaya'),
        ('U.Siaga', 'Piket Siaga', 90000, 0, 'Rescuer', '2', 'PNS', 'SK Kepala Kantor SAR Surabaya'),
    ]
    for jenis, act, nom, hk, fung, shift, st, dok in tunjangan_data:
        _get_or_create(
            MasterTunjangan,
            jenis_tunjangan=jenis,
            tgl_mulai=tgl_berlaku,
            kode_shift=shift,
            hari_kerja=hk,
            defaults={
                'activity': act,
                'nominal': nom,
                'fungsional': fung,
                'status_pegawai': st,
                'unit_kerja_id': unit_map['1'].id,
                'dok_referensi': dok,
                'updated_by': 'system',
            },
        )
