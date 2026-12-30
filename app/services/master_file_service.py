"""Service query builder dan helper domain Master File (Kalender, Jabatan, Jam Kerja, Potongan, Tunjangan, User)."""

from datetime import date, datetime, timedelta
import requests
from flask import current_app

from app import db
from app.models.auth import User
from app.models.master_absensi import AturanPotongan, JamKerjaShift, Kalender, MasterTunjangan
from app.models.organisasi import Jabatan, MasterTunkinClass, Pegawai, UnitKerja

GOOGLE_ID_HOLIDAY_CALENDAR_ID = 'id.indonesian#holiday@group.v.calendar.google.com'


def get_indonesian_holidays(tahun: int) -> dict:
    api_key = current_app.config.get('GOOGLE_CALENDAR_API_KEY')
    if not api_key:
        return {}
    url = f'https://www.googleapis.com/calendar/v3/calendars/{GOOGLE_ID_HOLIDAY_CALENDAR_ID}/events'
    params = {
        'key': api_key,
        'timeMin': f'{tahun}-01-01T00:00:00Z',
        'timeMax': f'{tahun}-12-31T23:59:59Z',
        'singleEvents': 'true',
        'orderBy': 'startTime',
    }
    holidays = {}
    try:
        resp = requests.get(url, params=params, timeout=10)
        resp.raise_for_status()
        for event in resp.json().get('items', []):
            tgl_str = event.get('start', {}).get('date')
            if tgl_str:
                holidays[date.fromisoformat(tgl_str)] = (event.get('summary') or 'Hari Libur Nasional')[:150]
    except requests.RequestException:
        pass
    return holidays


def generate_kalender_tahun(tahun: int, actor: str):
    holidays = get_indonesian_holidays(tahun)
    hari_nama = ['Senin', 'Selasa', 'Rabu', 'Kamis', 'Jumat', 'Sabtu', 'Minggu']

    d = date(tahun, 1, 1)
    akhir_tahun = date(tahun, 12, 31)
    existing_map = {
        k.tgl_kerja: k
        for k in Kalender.query.filter(Kalender.tgl_kerja.between(d, akhir_tahun)).all()
    }

    inserted, updated = 0, 0
    while d <= akhir_tahun:
        holiday_name = holidays.get(d)
        is_weekend = d.weekday() >= 5
        if holiday_name:
            is_libur, ket = True, holiday_name
        elif is_weekend:
            is_libur, ket = True, hari_nama[d.weekday()]
        else:
            is_libur, ket = False, 'Hari Kerja'

        row = existing_map.get(d)
        if row is None:
            db.session.add(Kalender(tgl_kerja=d, is_libur=is_libur, keterangan=ket, updated_by=actor))
            inserted += 1
        else:
            row.is_libur = is_libur
            row.keterangan = ket
            row.updated_by = actor
            updated += 1
        d += timedelta(days=1)

    return inserted, updated


def query_jabatan(field1=None, keyword1='', field2=None, keyword2=''):
    query = Jabatan.query
    for field, keyword in [(field1, keyword1), (field2, keyword2)]:
        if not field or not keyword:
            continue
        if field == 'Jabatan ID':
            query = query.filter(Jabatan.kode_jabatan.ilike(f'%{keyword}%'))
        elif field == 'Nama Jabatan':
            query = query.filter(Jabatan.nama_jabatan.ilike(f'%{keyword}%'))
        elif field == 'Isi Aktif':
            query = query.filter(Jabatan.is_aktif.is_(keyword.lower() in ('aktif', '1')))
    return query.order_by(Jabatan.urut_jabatan.asc(), Jabatan.id.asc()).all()


def query_jam_finger(periode_raw='', field1=None, keyword1='', field2=None, keyword2=''):
    query = JamKerjaShift.query.filter(JamKerjaShift.scan_in_start.isnot(None))
    if periode_raw:
        periode_date = datetime.strptime(periode_raw, '%Y-%m-%d').date()
        query = query.filter(JamKerjaShift.tgl_mulai_berlaku == periode_date)
    for field, keyword in [(field1, keyword1), (field2, keyword2)]:
        if field == 'Tanggal Mulai' and keyword:
            tgl = datetime.strptime(keyword, '%Y-%m-%d').date()
            query = query.filter(JamKerjaShift.tgl_mulai_berlaku == tgl)
    return query.order_by(JamKerjaShift.tgl_mulai_berlaku.desc()).all()


def query_jam_kerja(periode_raw='', field1=None, keyword1='', field2=None, keyword2=''):
    query = JamKerjaShift.query
    if periode_raw:
        query = query.filter(JamKerjaShift.tgl_mulai_berlaku == datetime.strptime(periode_raw, '%Y-%m-%d').date())
    for field, keyword in [(field1, keyword1), (field2, keyword2)]:
        if not field or not keyword:
            continue
        if field == 'Hari Kerja Senin-Kamis(1)/Jumat(2)':
            agenda = {'1': 'Senin-Kamis', '2': "Jum'at"}.get(keyword)
            if agenda:
                query = query.filter(JamKerjaShift.agenda.ilike(f'%{agenda}%'))
        elif field == 'Tanggal(yyyy-mm-dd)':
            query = query.filter(JamKerjaShift.tgl_mulai_berlaku == datetime.strptime(keyword, '%Y-%m-%d').date())
    return query.order_by(JamKerjaShift.tgl_mulai_berlaku.desc()).all()


def query_potongan(periode_raw='', field1=None, keyword1='', field2=None, keyword2=''):
    query = AturanPotongan.query
    if periode_raw:
        periode_date = datetime.strptime(periode_raw, '%Y-%m-%d').date()
        query = query.filter(AturanPotongan.tgl_mulai == periode_date)
    for field, keyword in [(field1, keyword1), (field2, keyword2)]:
        if not field or not keyword:
            continue
        if field == 'Potongan(%)':
            query = query.filter(AturanPotongan.persen_pot == float(keyword))
        elif field == 'Kategori':
            query = query.filter(AturanPotongan.kategori == keyword.upper())
        elif field == 'Tingkat':
            query = query.filter(AturanPotongan.tingkat.ilike(f'%{keyword}%'))
    return query.order_by(AturanPotongan.updated_at.desc()).all()


def query_tunkin_class(periode_raw='', field1=None, keyword1='', field2=None, keyword2=''):
    query = MasterTunkinClass.query
    if periode_raw:
        query = query.filter(MasterTunkinClass.tgl_mulai == datetime.strptime(periode_raw, '%Y-%m-%d').date())
    for field, keyword in [(field1, keyword1), (field2, keyword2)]:
        if not field or not keyword:
            continue
        if field == 'Class':
            query = query.filter(MasterTunkinClass.class_level == int(keyword))
        elif field == 'Tunjangan':
            query = query.filter(MasterTunkinClass.nominal_tunjangan == float(keyword))
        elif field == 'No Surat':
            query = query.filter(MasterTunkinClass.dok_referensi.ilike(f'%{keyword}%'))
    return query.order_by(MasterTunkinClass.class_level.asc()).all()


def query_tunjangan(periode_raw='', field1=None, keyword1='', field2=None, keyword2=''):
    query = MasterTunjangan.query
    if periode_raw:
        query = query.filter(MasterTunjangan.tgl_mulai == datetime.strptime(periode_raw, '%Y-%m-%d').date())
    for field, keyword in [(field1, keyword1), (field2, keyword2)]:
        if not field or not keyword:
            continue
        if field == 'Jenis Tunjangan':
            query = query.filter(MasterTunjangan.jenis_tunjangan == keyword)
        elif field == 'No Surat':
            query = query.filter(MasterTunjangan.dok_referensi.ilike(f'%{keyword}%'))
        elif field == 'Nominal':
            query = query.filter(MasterTunjangan.nominal == float(keyword))
        elif field == 'Tanggal Mulai':
            query = query.filter(MasterTunjangan.tgl_mulai == datetime.strptime(keyword, '%Y-%m-%d').date())
    return query.order_by(MasterTunjangan.id.desc()).all()


def query_pegawai_vip(unit_kerja_id=None, field1=None, keyword1='', field2=None, keyword2=''):
    field_map = {
        'Nama Peg': Pegawai.nama,
        'NIP': Pegawai.nip,
        'Jabatan': Jabatan.nama_jabatan,
        'Jenis Kelamin': Pegawai.jenis_kelamin,
        'Unit Kerja': UnitKerja.nama_unit,
    }
    query = (
        Pegawai.query.outerjoin(Jabatan, Pegawai.jabatan_id == Jabatan.id)
        .outerjoin(UnitKerja, Pegawai.unit_kerja_id == UnitKerja.id)
        .filter(Pegawai.is_keluar.is_(False))
    )
    if unit_kerja_id:
        query = query.filter(Pegawai.unit_kerja_id == unit_kerja_id)
    for field, keyword in [(field1, keyword1), (field2, keyword2)]:
        if field and keyword and field in field_map:
            query = query.filter(field_map[field].ilike(f'%{keyword}%'))
    return query.order_by(Pegawai.nama.asc()).all()


def query_unit_kerja(field1=None, keyword1='', field2=None, keyword2=''):
    query = UnitKerja.query
    for field, keyword in [(field1, keyword1), (field2, keyword2)]:
        if not field or not keyword:
            continue
        if field == 'Unit Kerja ID':
            query = query.filter(UnitKerja.kode_unit.ilike(f'%{keyword}%'))
        elif field == 'Nama Unit Kerja':
            query = query.filter(UnitKerja.nama_unit.ilike(f'%{keyword}%'))
    return query.order_by(UnitKerja.urut_report.asc(), UnitKerja.nama_unit.asc()).all()


def query_user_account(field1=None, keyword1='', field2=None, keyword2=''):
    field_map = {
        'Nama Peg': Pegawai.nama,
        'NIP': Pegawai.nip,
        'Jabatan': Jabatan.nama_jabatan,
        'Jenis Kelamin': Pegawai.jenis_kelamin,
        'Unit Kerja': UnitKerja.nama_unit,
    }
    query = (
        db.session.query(User, Pegawai)
        .join(Pegawai, User.pegawai_id == Pegawai.id)
        .outerjoin(Jabatan, Pegawai.jabatan_id == Jabatan.id)
        .outerjoin(UnitKerja, Pegawai.unit_kerja_id == UnitKerja.id)
    )
    for field, keyword in [(field1, keyword1), (field2, keyword2)]:
        if field and keyword and field in field_map:
            query = query.filter(field_map[field].ilike(f'%{keyword}%'))
    return query.order_by(Pegawai.nama.asc()).all()
