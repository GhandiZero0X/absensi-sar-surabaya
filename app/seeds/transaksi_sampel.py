from datetime import date, datetime, time, timedelta
from app import db
from app.models.organisasi import UnitKerja, Jabatan, Pegawai
from app.models.master_absensi import Kalender, JamKerjaShift, AturanPotongan
from app.models.absensi import LogFingerMentah, Absensi, Lembur, Sprin, KetidakhadiranDinas
from app.models.siaga import TimSiaga, TimSiagaAnggota, JadwalSiaga, OtorisasiSiaga
from app.models.kinerja import MasterButirKegiatan, SkpPegawai, BukuHarian
from app.models.konten import MediaInformasi, KritikSaran, AppSetting
from app.seeds.master_organisasi import _get_or_create


def seed_transaksi_sampel():
    """Seed media informasi, pengaturan, log finger, absensi, lembur, dinas luar, siaga, dan kinerja."""
    today = date.today()
    unit_map = {u.kode_unit: u for u in UnitKerja.query.all()}
    peg_map = {p.nip: p for p in Pegawai.query.all()}
    jab_map = {j.kode_jabatan: j for j in Jabatan.query.all()}

    shift_reg = JamKerjaShift.query.filter_by(kode_shift='REG_SD').first()
    pot_map = {p.tingkat: p for p in AturanPotongan.query.all()}

    # 1. Media Informasi & App Settings
    _get_or_create(
        MediaInformasi,
        tipe='pengumuman',
        judul_file='none.jpg',
        defaults={
            'deskripsi': 'KANTOR PENCARIAN DAN PERTOLONGAN SURABAYA SIAP MENYONGSONG WBBM DAN PELAYANAN SAR 24 JAM',
            'pic': 'Subbagian Umum',
            'alamat': '-',
            'publish_start': date(today.year, 1, 1),
            'publish_end': date(today.year + 1, 12, 31),
            'is_aktif': True,
            'created_by': '198301062009122003',
        },
    )
    for idx, img in enumerate(('hero_1.jpg', 'hero_2.jpg'), 1):
        _get_or_create(
            MediaInformasi,
            tipe='slide_banner',
            judul_file=img,
            defaults={
                'deskripsi': f'Slide Banner Operasional SAR Surabaya #{idx}',
                'pic': 'Humas SAR Surabaya',
                'alamat': '-',
                'publish_start': date(today.year, 1, 1),
                'publish_end': date(today.year + 1, 12, 31),
                'is_aktif': True,
                'created_by': '198301062009122003',
            },
        )

    closing_prev = date(today.year, today.month, 1) - timedelta(days=1)
    settings_data = [
        ('closing_absensi_date', closing_prev.isoformat(), False),
        ('smtp_email', 'portal@sarsurabaya.id', False),
        ('smtp_host', '192.168.100.5', False),
        ('smtp_port', '25', False),
    ]
    for key, val, sec in settings_data:
        _get_or_create(
            AppSetting,
            setting_key=key,
            defaults={'setting_value': val, 'is_secret': sec, 'updated_by': 'system'},
        )

    # 2. Sprin & Ketidakhadiran / Dinas Luar Sampel
    sprin_opr, _ = _get_or_create(
        Sprin,
        no_sprin=f'SPRIN/101/{today.year}/SAR-SBY',
        defaults={
            'tipe_sprin': 'OPR',
            'klasifikasi_kode': 'OL',
            'tgl_sprin': today - timedelta(days=5),
            'tgl_awal': today - timedelta(days=4),
            'tgl_akhir': today - timedelta(days=2),
            'perihal': 'Operasi SAR Kondisi Membahayakan Manusia di Perairan Selat Madura',
            'penempatan': 'Pelabuhan Tanjung Perak - Selat Madura',
            'absensi_finger': False,
            'status_uang_makan': True,
            'nip_otorisator': '197202291993031003',
            'jabatan_otorisator': 'Kepala Kantor Pencarian dan Pertolongan',
            'created_by': '198301062009122003',
        },
    )

    dimas = peg_map['199205182010121001']
    bagus = peg_map['198905192010121001']
    siti = peg_map['199311042019022001']
    dewi = peg_map['199106292020122004']
    rina = peg_map['198301062009122003']

    _get_or_create(
        KetidakhadiranDinas,
        pegawai_id=bagus.id,
        sprin_id=sprin_opr.id,
        kategori='DinasLuar',
        tgl_awal=sprin_opr.tgl_awal,
        defaults={
            'sub_jenis': 'OPR',
            'tgl_akhir': sprin_opr.tgl_akhir,
            'penempatan': sprin_opr.penempatan,
            'keterangan': sprin_opr.perihal,
            'no_surat': sprin_opr.no_sprin,
            'pendukung_valid': True,
            'status_uang_makan': True,
            'status_approval': 'approved',
            'updated_by': '198301062009122003',
        },
    )

    _get_or_create(
        KetidakhadiranDinas,
        pegawai_id=siti.id,
        kategori='Cuti',
        tgl_awal=today - timedelta(days=3),
        defaults={
            'sub_jenis': 'CT',
            'tgl_akhir': today - timedelta(days=3),
            'keterangan': 'Cuti Tahunan keperluan keluarga',
            'no_surat': f'CUTI/{today.year}/021',
            'pendukung_valid': True,
            'status_uang_makan': False,
            'status_approval': 'approved',
            'updated_by': '198301062009122003',
        },
    )

    # 3. Log Finger Mentah & Absensi 10 hari kerja terakhir
    workdays = [
        k.tgl_kerja
        for k in Kalender.query.filter(
            Kalender.tgl_kerja.between(today - timedelta(days=18), today - timedelta(days=1)),
            Kalender.is_libur.is_(False),
        )
        .order_by(Kalender.tgl_kerja.asc())
        .all()
    ][-10:]

    sample_pegs = [rina, dimas, bagus, siti, dewi]
    for idx_day, tgl in enumerate(workdays):
        baku_in = datetime.combine(tgl, time(7, 30))
        baku_out = datetime.combine(tgl, time(16, 0))

        for peg in sample_pegs:
            # Variasi realistis:
            # - bagus sedang Dinas Luar di 2 hari tertentu
            # - siti sedang Cuti di 1 hari tertentu
            # - dimas sempat terlambat TLM-1 (12 menit) & TLM-3 (70 menit)
            # - dewi sempat PSW-1 (pulang cepat 15 menit)
            # - bagus ada 1 hari tanpa keterangan (Alpa) untuk uji rekap pelanggaran
            if peg.id == bagus.id and sprin_opr.tgl_awal <= tgl <= sprin_opr.tgl_akhir:
                _get_or_create(
                    Absensi,
                    pegawai_id=peg.id,
                    tgl_kerja=tgl,
                    defaults={
                        'shift_id': shift_reg.id if shift_reg else None,
                        'jam_masuk': baku_in,
                        'jam_pulang': baku_out,
                        'jam_baku_masuk': baku_in,
                        'jam_baku_pulang': baku_out,
                        'transaksi_in': 'DinasLuar',
                        'transaksi_out': 'DinasLuar',
                        'ket_in': sprin_opr.perihal,
                        'ket_out': sprin_opr.perihal,
                        'tingkat_tlm': 'DL',
                        'tingkat_psw': 'DL',
                        'is_in_valid': True,
                        'is_out_valid': True,
                        'pendukung_in': True,
                        'pendukung_out': True,
                        'status_uang_makan': True,
                        'ref_transaksi_id': sprin_opr.no_sprin,
                        'updated_in_by': 'system',
                        'updated_out_by': 'system',
                    },
                )
                continue

            if peg.id == siti.id and tgl == (today - timedelta(days=3)):
                _get_or_create(
                    Absensi,
                    pegawai_id=peg.id,
                    tgl_kerja=tgl,
                    defaults={
                        'shift_id': shift_reg.id if shift_reg else None,
                        'jam_baku_masuk': baku_in,
                        'jam_baku_pulang': baku_out,
                        'transaksi_in': 'Cuti',
                        'transaksi_out': 'Cuti',
                        'ket_in': 'Cuti Tahunan',
                        'ket_out': 'Cuti Tahunan',
                        'tingkat_tlm': 'CT',
                        'tingkat_psw': 'CT',
                        'is_in_valid': True,
                        'is_out_valid': True,
                        'pendukung_in': True,
                        'pendukung_out': True,
                        'status_uang_makan': False,
                        'updated_in_by': 'system',
                        'updated_out_by': 'system',
                    },
                )
                continue

            if peg.id == bagus.id and idx_day == 0:
                _get_or_create(
                    Absensi,
                    pegawai_id=peg.id,
                    tgl_kerja=tgl,
                    defaults={
                        'shift_id': shift_reg.id if shift_reg else None,
                        'jam_baku_masuk': baku_in,
                        'jam_baku_pulang': baku_out,
                        'transaksi_in': 'Alpa',
                        'transaksi_out': 'Alpa',
                        'ket_in': 'Tanpa Keterangan',
                        'ket_out': 'Tanpa Keterangan',
                        'is_in_valid': False,
                        'is_out_valid': False,
                        'pendukung_in': False,
                        'pendukung_out': False,
                        'status_uang_makan': False,
                        'updated_in_by': 'system',
                        'updated_out_by': 'system',
                    },
                )
                continue

            tlm_menit = 0
            psw_menit = 0
            tingkat_tlm = None
            tingkat_psw = None
            pot_tlm_id = None
            pot_psw_id = None
            pct_tlm = 0.0
            pct_psw = 0.0

            if peg.id == dimas.id and idx_day == 2:
                tlm_menit = 12
                tingkat_tlm = 'TLM-1'
                pot_tlm_id = pot_map['TLM-1'].id
                pct_tlm = 0.50
            elif peg.id == dimas.id and idx_day == 5:
                tlm_menit = 70
                tingkat_tlm = 'TLM-3'
                pot_tlm_id = pot_map['TLM-3'].id
                pct_tlm = 1.25

            if peg.id == dewi.id and idx_day == 4:
                psw_menit = 15
                tingkat_psw = 'PSW-1'
                pot_psw_id = pot_map['PSW-1'].id
                pct_psw = 0.50

            jam_in = baku_in + timedelta(minutes=tlm_menit) - (timedelta(minutes=5) if tlm_menit == 0 else timedelta())
            jam_out = baku_out - timedelta(minutes=psw_menit) + (timedelta(minutes=8) if psw_menit == 0 else timedelta())

            # Raw fingerprint logs (idempoten by pegawai_id + waktu + status_scan)
            if peg.finger_id:
                _get_or_create(
                    LogFingerMentah,
                    pegawai_id=peg.id,
                    waktu=jam_in,
                    status_scan='IN',
                    defaults={
                        'finger_id': peg.finger_id,
                        'mesin_ip': '192.168.80.99',
                        'sumber': 'FINGER',
                        'keterangan': 'LogFP',
                        'created_by': 'FP',
                    },
                )
                _get_or_create(
                    LogFingerMentah,
                    pegawai_id=peg.id,
                    waktu=jam_out,
                    status_scan='OUT',
                    defaults={
                        'finger_id': peg.finger_id,
                        'mesin_ip': '192.168.80.99',
                        'sumber': 'FINGER',
                        'keterangan': 'LogFP',
                        'created_by': 'FP',
                    },
                )

            _get_or_create(
                Absensi,
                pegawai_id=peg.id,
                tgl_kerja=tgl,
                defaults={
                    'shift_id': shift_reg.id if shift_reg else None,
                    'potongan_tlm_id': pot_tlm_id,
                    'potongan_psw_id': pot_psw_id,
                    'jam_masuk': jam_in,
                    'jam_pulang': jam_out,
                    'jam_baku_masuk': baku_in,
                    'jam_baku_pulang': baku_out,
                    'transaksi_in': 'LogFP',
                    'transaksi_out': 'LogFP',
                    'ket_in': '-',
                    'ket_out': '-',
                    'tingkat_tlm': tingkat_tlm,
                    'awal_tlm_menit': tlm_menit,
                    'total_tlm_menit': tlm_menit,
                    'persen_pot_tlm': pct_tlm,
                    'tingkat_psw': tingkat_psw,
                    'total_psw_menit': psw_menit,
                    'persen_pot_psw': pct_psw,
                    'is_in_valid': True,
                    'is_out_valid': True,
                    'pendukung_in': False,
                    'pendukung_out': False,
                    'status_uang_makan': True,
                    'updated_in_by': 'FP',
                    'updated_out_by': 'FP',
                },
            )

    # 4. Lembur sampel
    if workdays:
        tgl_lembur = workdays[-1]
        _get_or_create(
            Lembur,
            pegawai_id=rina.id,
            tgl_kerja=tgl_lembur,
            defaults={
                'jam_in': datetime.combine(tgl_lembur, time(16, 30)),
                'jam_out': datetime.combine(tgl_lembur, time(19, 30)),
                'jam_baku_in': datetime.combine(tgl_lembur, time(16, 30)),
                'jam_baku_pulang' if False else 'jam_baku_out': datetime.combine(tgl_lembur, time(19, 30)),
                'no_surat': f'SPRIN/LMB/{today.year}/001',
                'keterangan': 'Rekapitulasi data kepegawaian akhir bulan',
                'updated_by': '198301062009122003',
            },
        )

    # 5. Tim Siaga, Jadwal Siaga & Otorisasi bulan berjalan
    guid_tim_sby = '11111111-1111-4111-8111-000000000001'
    tim_sby, _ = _get_or_create(
        TimSiaga,
        guid_tim=guid_tim_sby,
        defaults={
            'unit_kerja_id': unit_map['1'].id,
            'no_urut_tim': 1,
            'nama_tim': 'Tim Siaga 1 Surabaya',
            'fungsional_tim': 'Rescuer',
            'bulan_periode': today.month,
            'tahun_periode': today.year,
            'kode_shift': '1',
            'is_aktif': True,
            'updated_by': '198301062009122003',
        },
    )
    for idx_m, (peg, fung) in enumerate([(dimas, 'Rescuer'), (bagus, 'Rescuer'), (siti, 'Kom')], 1):
        _get_or_create(
            TimSiagaAnggota,
            tim_siaga_id=tim_sby.id,
            pegawai_id=peg.id,
            defaults={'fungsional': fung, 'no_urut': idx_m, 'is_aktif': True},
        )
        _get_or_create(
            JadwalSiaga,
            unit_kerja_id=unit_map['1'].id,
            pegawai_id=peg.id,
            tgl_siaga=today,
            kode_shift='1',
            defaults={
                'tim_siaga_id': tim_sby.id,
                'fungsional': fung,
                'hadir_shift_1': True,
                'hadir_shift_2': False,
                'status_code': 2,
                'perihal': f'Jadwal Piket TIM Siaga {today.strftime("%b-%Y")} Unit SURABAYA Shift 1',
                'catatan': '-',
                'updated_by': '198301062009122003',
            },
        )

    _get_or_create(
        OtorisasiSiaga,
        guid_oto='22222222-2222-4222-8222-000000000001',
        level_oto=1,
        defaults={
            'unit_kerja_id': unit_map['1'].id,
            'trx': 'Jadwal Piket Siaga',
            'bulan': today.month,
            'tahun': today.year,
            'status_act': 1,
            'approver_nip': '197903072002121002',
            'jabatan_approver': 'Kepala Seksi Operasi dan Siaga',
            'perihal': f'Jadwal Piket Siaga {today.year}-{today.month:02d} SURABAYA',
            'keterangan': 'Siap dilaksanakan',
            'tgl_pengajuan': datetime.now(),
        },
    )

    # 6. Kinerja & Kritik Saran
    jab_rescuer = jab_map.get('10201313')
    butir, _ = _get_or_create(
        MasterButirKegiatan,
        kode_item='RSC.001',
        jabatan_id=jab_rescuer.id if jab_rescuer else None,
        defaults={
            'deskripsi': 'Melaksanakan kesiapsiagaan peralatan dan perlengkapan pencarian dan pertolongan',
            'unsur': 'Utama',
            'angka_kredit': 0.25,
            'target_qty': 12,
            'satuan_qty': 'Kegiatan',
            'target_mutu': 100,
            'target_waktu_bulan': 12,
            'biaya': 0,
        },
    )
    skp, _ = _get_or_create(
        SkpPegawai,
        pegawai_id=dimas.id,
        tahun=today.year,
        butir_kegiatan_id=butir.id,
        defaults={
            'penilai_id': peg_map['197903072002121002'].id,
            'tgl_mulai': date(today.year, 1, 2),
            'deskripsi': butir.deskripsi,
            'target_ak': 3.0,
            'target_qty': 12,
            'satuan_qty': 'Kegiatan',
            'target_mutu': 100,
            'status': 'approved',
        },
    )
    _get_or_create(
        BukuHarian,
        pegawai_id=dimas.id,
        tgl_kegiatan=today - timedelta(days=1),
        butir_kegiatan_id=butir.id,
        defaults={
            'skp_id': skp.id,
            'unsur': 'Utama',
            'deskripsi': 'Pengecekan rutin peralatan rescue darat dan air di Posko Surabaya',
            'qty': 1,
            'satuan_qty': 'Kegiatan',
            'angka_kredit': 0.25,
            'status_approval': 'approved',
            'approved_by_id': peg_map['197903072002121002'].id,
        },
    )
    _get_or_create(
        KritikSaran,
        nama_pengirim='DIMAS PRASETYO, A.Md.',
        isi_saran='Mohon integrasi rekap piket siaga dengan jadwal libur nasional tetap terjaga setiap awal tahun.',
        defaults={
            'pegawai_id': dimas.id,
            'email': 'dimas.rescuer@sarsurabaya.id',
            'instansi': 'Basarnas Surabaya',
        },
    )
