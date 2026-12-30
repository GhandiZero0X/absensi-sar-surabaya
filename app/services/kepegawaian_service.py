"""Service query builder dan helper domain Kepegawaian (Pegawai, Sprin, Dinas Luar, Mutasi, Cuti, Sakit)."""

from app import db
from app.models.absensi import KetidakhadiranDinas, Sprin
from app.models.konten import AppSetting
from app.models.master_absensi import AturanPotongan
from app.models.organisasi import Jabatan, MasterGolongan, Pegawai, RiwayatKepegawaian, UnitKerja
from app.services.datetime_service import jakarta_today, safe_date


def get_active_unit_kerja_list():
    return UnitKerja.query.filter_by(is_aktif=True).order_by(
        UnitKerja.urut_report.asc(), UnitKerja.nama_unit.asc()
    ).all()


def get_unit_names_str(unit_ids):
    return ', '.join(
        u.nama_unit for u in UnitKerja.query.filter(UnitKerja.id.in_(unit_ids)).all()
    )


def get_closing_date():
    setting = db.session.get(AppSetting, 'closing_absensi_date')
    if setting and setting.setting_value:
        return safe_date(setting.setting_value)
    return None


def resolve_status_kepegawaian(raw_val):
    val = str(raw_val or '').strip().upper()
    if val in ('1', 'PNS'):
        return 'PNS'
    if val in ('2', 'NON PNS', 'NON_PNS', 'PPNPN'):
        return 'PPNPN'
    if val in ('CPNS', 'PPPK', 'PPPK_PW', 'HONORER', 'LAINNYA'):
        return val
    return 'PNS'


def resolve_jenis_kelamin(raw_val):
    val = str(raw_val or '').strip().upper()
    if val.startswith('L'):
        return 'L'
    if val.startswith('P'):
        return 'P'
    return None


def pegawai_to_form_dict(peg: Pegawai):
    data = peg.to_dict()
    data['status_peg'] = 1 if peg.status_kepegawaian in ('PNS', 'CPNS') else 2
    data['jenis_kel'] = (
        'Laki-laki' if peg.jenis_kelamin == 'L' else ('Perempuan' if peg.jenis_kelamin == 'P' else '')
    )
    return data


def search_pegawai(args):
    filter_field1 = args.get('filter_field1', '').strip()
    filter_value1 = args.get('filter_value1', '').strip()
    filter_field2 = args.get('filter_field2', '').strip()
    filter_value2 = args.get('filter_value2', '').strip()
    status_pegawai = args.get('status_pegawai', 'aktif')
    status_jenis = args.get('status_jenis', 'pns')

    query = (
        db.session.query(Pegawai, UnitKerja, MasterGolongan, Jabatan)
        .outerjoin(UnitKerja, Pegawai.unit_kerja_id == UnitKerja.id)
        .outerjoin(MasterGolongan, Pegawai.golongan_id == MasterGolongan.id)
        .outerjoin(Jabatan, Pegawai.jabatan_id == Jabatan.id)
    )

    if status_pegawai == 'aktif':
        query = query.filter(Pegawai.is_keluar.is_(False))
    else:
        query = query.filter(Pegawai.is_keluar.is_(True))

    if status_jenis == 'pns':
        query = query.filter(Pegawai.status_kepegawaian.in_(['PNS', 'CPNS']))
    else:
        query = query.filter(~Pegawai.status_kepegawaian.in_(['PNS', 'CPNS']))

    field_mapping = {
        'NIP': Pegawai.nip,
        'Nama Peg': Pegawai.nama,
        'Gol': MasterGolongan.kode_gol,
        'Jabatan': Jabatan.nama_jabatan,
        'Unit Kerja': UnitKerja.nama_unit,
        'Jenis Kelamin': Pegawai.jenis_kelamin,
    }

    for fld, val in ((filter_field1, filter_value1), (filter_field2, filter_value2)):
        if fld and val and fld in field_mapping:
            if fld == 'Jenis Kelamin':
                jk = resolve_jenis_kelamin(val)
                if jk:
                    query = query.filter(Pegawai.jenis_kelamin == jk)
            else:
                query = query.filter(field_mapping[fld].ilike(f'%{val}%'))

    results = (
        query.order_by(Jabatan.urut_jabatan.asc(), MasterGolongan.urut_gol.asc(), Pegawai.nip.asc())
        .limit(500)
        .all()
    )

    data = []
    for i, (peg, unit, gol, jab) in enumerate(results, 1):
        keterangan = ''
        if peg.is_keluar:
            tgl = peg.tgl_keluar.strftime('%Y.%m.%d') if peg.tgl_keluar else ''
            keterangan = f"Tanggal keluar {tgl} {peg.alasan_keluar or ''}".strip()

        data.append({
            'no': i,
            'nip': peg.nip,
            'nama': peg.nama or '',
            'gol_pangkat': f"{gol.kode_gol or ''} - {gol.pangkat or ''}" if gol else '-',
            'unit_kerja': unit.nama_unit if unit else '-',
            'jabatan': jab.nama_jabatan if jab else '-',
            'status_peg': peg.status_kepegawaian,
            'keterangan': keterangan,
        })
    return data


def search_dinas_luar(args):
    filter_field1 = args.get('filter_field1', '').strip()
    filter_value1 = args.get('filter_value1', '').strip()
    filter_field2 = args.get('filter_field2', '').strip()
    filter_value2 = args.get('filter_value2', '').strip()
    periode = args.get('periode', '').strip()
    periode_type = args.get('periode_type', 'bulan')
    type_sprin = args.get('type_sprin', 'DL').strip()

    query = Sprin.query.filter(Sprin.tipe_sprin == type_sprin)

    if periode:
        if periode_type == 'tahun' and len(periode) >= 4:
            query = query.filter(db.extract('year', Sprin.tgl_awal) == int(periode[:4]))
        elif len(periode) >= 7:
            query = query.filter(
                db.extract('year', Sprin.tgl_awal) == int(periode[:4]),
                db.extract('month', Sprin.tgl_awal) == int(periode[5:7]),
            )

    field_map = {
        'KeteranganDinasLuar': Sprin.perihal,
        'PenempatanDinasLuar': Sprin.penempatan,
        'NoSurat': Sprin.no_sprin,
        'NamaFile': Sprin.lampiran_path,
    }
    for fld, val in ((filter_field1, filter_value1), (filter_field2, filter_value2)):
        if fld and val and fld in field_map:
            query = query.filter(field_map[fld].ilike(f'%{val}%'))

    results = query.order_by(Sprin.tgl_awal.desc()).limit(500).all()

    peg_cache = {}
    data = []
    jenis_label = 'Umum' if type_sprin == 'DL' else ('Operasi' if type_sprin == 'OPR' else 'Potensi')

    for i, sprin in enumerate(results, 1):
        update_by_name = ''
        if sprin.created_by:
            if sprin.created_by not in peg_cache:
                peg = Pegawai.query.filter_by(nip=sprin.created_by).first()
                peg_cache[sprin.created_by] = peg.nama if peg else sprin.created_by
            update_by_name = peg_cache[sprin.created_by]

        update_date_str = sprin.updated_at.strftime('%d-%b-%Y') if sprin.updated_at else ''
        tgl_awal = sprin.tgl_awal.strftime('%d-%b-%Y') if sprin.tgl_awal else '-'
        tgl_akhir = sprin.tgl_akhir.strftime('%d-%b-%Y') if sprin.tgl_akhir else '-'

        data.append({
            'no': i,
            'no_surat': sprin.no_sprin or '-',
            'tgl_sprin': f"{tgl_awal} - {tgl_akhir}",
            'keterangan': sprin.perihal or '-',
            'penempatan': sprin.penempatan or '-',
            'update_by': f"{update_by_name} - {update_date_str}" if update_by_name else '-',
            'guid_sprin': str(sprin.id),
            'jenis': jenis_label,
        })
    return data


def upsert_sprin(no_surat, tipe_sprin, tgl_awal, tgl_akhir, perihal, penempatan, actor,
                 status_um_bool=False, klasifikasi_kode=None, lampiran_path=None,
                 sprin_id_existing=None):
    sprin = None
    if sprin_id_existing and str(sprin_id_existing).isdigit():
        sprin = db.session.get(Sprin, int(sprin_id_existing))
    if not sprin and no_surat:
        sprin = Sprin.query.filter_by(no_sprin=no_surat).first()

    tgl_aw = tgl_awal or jakarta_today()
    tgl_ak = tgl_akhir or tgl_aw

    if not sprin:
        sprin = Sprin(
            no_sprin=no_surat,
            tipe_sprin=tipe_sprin,
            tgl_sprin=tgl_ak,
            tgl_awal=tgl_aw,
            tgl_akhir=tgl_ak,
            perihal=perihal or '-',
            created_by=actor,
        )
        db.session.add(sprin)
    else:
        sprin.no_sprin = no_surat
        sprin.tipe_sprin = tipe_sprin
        if tgl_awal:
            sprin.tgl_awal = tgl_awal
        if tgl_akhir:
            sprin.tgl_akhir = tgl_akhir
            sprin.tgl_sprin = tgl_akhir
        sprin.perihal = perihal or sprin.perihal or '-'

    sprin.penempatan = penempatan or ''
    sprin.status_uang_makan = status_um_bool
    if klasifikasi_kode is not None:
        sprin.klasifikasi_kode = klasifikasi_kode
    if lampiran_path and lampiran_path != '-':
        sprin.lampiran_path = lampiran_path
    db.session.flush()
    return sprin


def upsert_dinas_peserta(sprin: Sprin, sub_jenis: str, peserta_list: list, actor: str, lampiran_path=None):
    saved_count = 0
    for item in peserta_list:
        nip = (item.get('nip') or '').strip()
        tgl_awal = safe_date(item.get('tgl_awal')) or sprin.tgl_awal
        tgl_akhir = safe_date(item.get('tgl_akhir')) or sprin.tgl_akhir
        if not nip or not tgl_awal or not tgl_akhir:
            continue

        peg = Pegawai.query.filter_by(nip=nip).first()
        if not peg:
            continue

        status_um_raw = str(item.get('status_um', '0'))
        status_um_bool = status_um_raw in ('1', 'true', 'True', 'Y')

        existing = KetidakhadiranDinas.query.filter_by(
            sprin_id=sprin.id,
            pegawai_id=peg.id,
            kategori='DinasLuar',
        ).first()

        if existing:
            existing.tgl_awal = tgl_awal
            existing.tgl_akhir = tgl_akhir
            existing.keterangan = sprin.perihal
            existing.penempatan = sprin.penempatan
            existing.no_surat = sprin.no_sprin
            existing.sub_jenis = sub_jenis
            existing.status_uang_makan = status_um_bool
            if lampiran_path and lampiran_path != '-':
                existing.lampiran_path = lampiran_path
            existing.updated_by = actor
        else:
            kd = KetidakhadiranDinas(
                pegawai_id=peg.id,
                sprin_id=sprin.id,
                kategori='DinasLuar',
                sub_jenis=sub_jenis,
                tgl_awal=tgl_awal,
                tgl_akhir=tgl_akhir,
                penempatan=sprin.penempatan,
                keterangan=sprin.perihal,
                no_surat=sprin.no_sprin,
                lampiran_path=lampiran_path if lampiran_path and lampiran_path != '-' else None,
                pendukung_valid=True,
                status_uang_makan=status_um_bool,
                status_approval='approved',
                updated_by=actor,
            )
            db.session.add(kd)
        saved_count += 1
    return saved_count


def search_mutasi(args):
    f1 = args.get('filter_field1', '').strip()
    v1 = args.get('filter_value1', '').strip()
    f2 = args.get('filter_field2', '').strip()
    v2 = args.get('filter_value2', '').strip()

    query = (
        db.session.query(RiwayatKepegawaian, Pegawai, UnitKerja)
        .join(Pegawai, RiwayatKepegawaian.pegawai_id == Pegawai.id)
        .outerjoin(UnitKerja, RiwayatKepegawaian.unit_kerja_id == UnitKerja.id)
        .filter(RiwayatKepegawaian.jenis_riwayat == 'mutasi_unit')
    )

    fmap = {'NIP': Pegawai.nip, 'Nama': Pegawai.nama, 'NoSK': RiwayatKepegawaian.no_sk}
    for fld, val in ((f1, v1), (f2, v2)):
        if fld and val and fld in fmap:
            query = query.filter(fmap[fld].ilike(f'%{val}%'))

    results = (
        query.order_by(RiwayatKepegawaian.tgl_berlaku.desc(), Pegawai.nama.asc())
        .limit(500)
        .all()
    )
    return [
        {
            'no': i,
            'no_sk': mut.no_sk or '-',
            'nip': peg.nip,
            'nama': peg.nama,
            'tgl_sk': mut.tgl_berlaku.strftime('%d-%b-%Y') if mut.tgl_berlaku else '-',
            'unit_kerja': unit.nama_unit if unit else '-',
            'keterangan': mut.keterangan or '-',
            'update_by': mut.created_by or '-',
            'update_date': mut.updated_at.strftime('%d-%b-%Y') if mut.updated_at else '-',
        }
        for i, (mut, peg, unit) in enumerate(results, 1)
    ]


def search_cuti(args):
    f1 = args.get('filter_field1', '').strip()
    v1 = args.get('filter_value1', '').strip()
    f2 = args.get('filter_field2', '').strip()
    v2 = args.get('filter_value2', '').strip()

    query = (
        db.session.query(KetidakhadiranDinas, Pegawai, AturanPotongan)
        .join(Pegawai, KetidakhadiranDinas.pegawai_id == Pegawai.id)
        .outerjoin(
            AturanPotongan,
            db.and_(
                KetidakhadiranDinas.sub_jenis == AturanPotongan.tingkat,
                AturanPotongan.kategori == 'CUTI',
            ),
        )
        .filter(KetidakhadiranDinas.kategori == 'Cuti')
    )

    fmap = {
        'NIP': Pegawai.nip,
        'Nama': Pegawai.nama,
        'KeteranganCuti': KetidakhadiranDinas.keterangan,
        'JenisCuti': AturanPotongan.nama_potongan,
    }
    for fld, val in ((f1, v1), (f2, v2)):
        if fld and val and fld in fmap:
            query = query.filter(fmap[fld].ilike(f'%{val}%'))

    results = query.order_by(KetidakhadiranDinas.updated_at.desc()).limit(500).all()
    return [
        {
            'no': i,
            'transaksi_id': str(kd.id),
            'nip': peg.nip,
            'nama': peg.nama,
            'tgl_awal': kd.tgl_awal.strftime('%d-%b-%Y') if kd.tgl_awal else '-',
            'tgl_akhir': kd.tgl_akhir.strftime('%d-%b-%Y') if kd.tgl_akhir else '-',
            'keterangan': kd.keterangan or '-',
            'jenis_cuti': pot.nama_potongan if pot else (kd.sub_jenis or '-'),
            'update_by': (
                f"{kd.updated_by or '-'} - {kd.updated_at.strftime('%d-%b-%Y')}"
                if kd.updated_at
                else '-'
            ),
        }
        for i, (kd, peg, pot) in enumerate(results, 1)
    ]
