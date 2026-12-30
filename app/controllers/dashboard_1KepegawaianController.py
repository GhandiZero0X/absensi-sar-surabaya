import os
import secrets
import uuid
from datetime import datetime, timedelta
from types import SimpleNamespace
from flask import current_app, render_template, request, jsonify, session, url_for
from sqlalchemy.orm import joinedload
from werkzeug.security import generate_password_hash
from werkzeug.utils import secure_filename

from app import db
from app.models.absensi import Absensi, KetidakhadiranDinas, Sprin
from app.models.auth import Role, User, UserRole
from app.models.konten import AppSetting
from app.models.master_absensi import AturanPotongan, Kalender
from app.models.organisasi import (
    Jabatan,
    MasterGolongan,
    MasterTunkinClass,
    Pegawai,
    RiwayatKepegawaian,
    UnitKerja,
)
from app.utils.security import get_current_actor, safe_error_response, validate_document_upload


def _actor():
    return get_current_actor()


def _safe_int(value, default=None):
    """Konversi nilai ke integer dengan aman."""
    try:
        if value is None or value == '':
            return default
        return int(value)
    except (ValueError, TypeError):
        return default


def _safe_date(value):
    """Konversi string YYYY-MM-DD ke date object dengan aman."""
    if not value:
        return None
    if hasattr(value, 'year'):
        return value.date() if isinstance(value, datetime) else value
    for fmt in ('%Y-%m-%d', '%d-%m-%Y', '%d-%b-%Y'):
        try:
            return datetime.strptime(str(value).strip(), fmt).date()
        except ValueError:
            continue
    return None


def _get_closing_date():
    setting = db.session.get(AppSetting, 'closing_absensi_date')
    if setting and setting.setting_value:
        return _safe_date(setting.setting_value)
    return None


def _resolve_status_kepegawaian(raw_val):
    val = str(raw_val or '').strip().upper()
    if val in ('1', 'PNS'):
        return 'PNS'
    if val in ('2', 'NON PNS', 'NON_PNS', 'PPNPN'):
        return 'PPNPN'
    if val in ('CPNS', 'PPPK', 'PPPK_PW', 'HONORER', 'LAINNYA'):
        return val
    return 'PNS'


def _resolve_jenis_kelamin(raw_val):
    val = str(raw_val or '').strip().upper()
    if val.startswith('L'):
        return 'L'
    if val.startswith('P'):
        return 'P'
    return None


def _pegawai_to_form_dict(peg: Pegawai):
    data = peg.to_dict()
    data['status_peg'] = 1 if peg.status_kepegawaian in ('PNS', 'CPNS') else 2
    data['jenis_kel'] = (
        'Laki-laki' if peg.jenis_kelamin == 'L' else ('Perempuan' if peg.jenis_kelamin == 'P' else '')
    )
    return data


# ==============================================================================
# CARI DATA PEGAWAI
# ==============================================================================

def kepegawaian_cari_data_pegawai():
    """Render halaman Kepegawaian Cari Data Pegawai."""
    return render_template('pages/dashboard_1/Kepegawaian Cari Data Pegawai.html')


def api_pegawai_cari():
    """API: Cari data pegawai dengan filter."""
    try:
        filter_field1 = request.args.get('filter_field1', '').strip()
        filter_value1 = request.args.get('filter_value1', '').strip()
        filter_field2 = request.args.get('filter_field2', '').strip()
        filter_value2 = request.args.get('filter_value2', '').strip()
        status_pegawai = request.args.get('status_pegawai', 'aktif')
        status_jenis = request.args.get('status_jenis', 'pns')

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
                    jk = _resolve_jenis_kelamin(val)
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

        return jsonify({'success': True, 'data': data, 'total': len(data)})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e, extra={'data': []})


def api_pegawai_get_filter_fields():
    """API: Get list field untuk filter dropdown."""
    fields = [
        {'field_id': 'NIP', 'field_name': 'NIP'},
        {'field_id': 'Nama Peg', 'field_name': 'Nama Peg'},
        {'field_id': 'Gol', 'field_name': 'Gol'},
        {'field_id': 'Jabatan', 'field_name': 'Jabatan'},
        {'field_id': 'Unit Kerja', 'field_name': 'Unit Kerja'},
        {'field_id': 'Jenis Kelamin', 'field_name': 'Jenis Kelamin'},
    ]
    return jsonify({'success': True, 'data': fields})


# ==============================================================================
# CARI DINAS LUAR
# ==============================================================================

def kepegawaian_cari_dinas_luar_umum():
    """Render halaman Kepegawaian Cari Dinas Luar Umum."""
    return render_template('pages/dashboard_1/Kepegawaian Cari Dinas Luar Umum.html')


def api_dinas_luar_cari():
    """API: Cari data Dinas Luar (Umum, Operasi, Potensi) berdasarkan Sprin."""
    try:
        filter_field1 = request.args.get('filter_field1', '').strip()
        filter_value1 = request.args.get('filter_value1', '').strip()
        filter_field2 = request.args.get('filter_field2', '').strip()
        filter_value2 = request.args.get('filter_value2', '').strip()
        periode = request.args.get('periode', '').strip()
        periode_type = request.args.get('periode_type', 'bulan')
        type_sprin = request.args.get('type_sprin', 'DL').strip()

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

        return jsonify({'success': True, 'data': data, 'total': len(data)})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e, extra={'data': []})


def api_dinas_luar_get_filter_fields():
    """API: Get list field untuk filter dropdown Dinas Luar."""
    fields = [
        {'field_id': 'KeteranganDinasLuar', 'field_name': 'Keterangan'},
        {'field_id': 'PenempatanDinasLuar', 'field_name': 'Penempatan'},
        {'field_id': 'NoSurat', 'field_name': 'No. Surat'},
        {'field_id': 'NamaFile', 'field_name': 'Nama File (Y/N)'},
    ]
    return jsonify({'success': True, 'data': fields})


# ==============================================================================
# DATA PEGAWAI CRUD
# ==============================================================================

def kepegawaian_data_pegawai():
    """Render halaman Kepegawaian Data Pegawai."""
    unit_kerja_list = UnitKerja.query.filter_by(is_aktif=True).order_by(UnitKerja.nama_unit.asc()).all()
    jabatan_list = Jabatan.query.filter_by(is_aktif=True).order_by(Jabatan.urut_jabatan.asc()).all()
    golongan_list = MasterGolongan.query.order_by(MasterGolongan.urut_gol.asc()).all()
    eselon_list = [
        SimpleNamespace(ESELON=e)
        for e in ('I.a', 'I.b', 'II.a', 'II.b', 'III.a', 'III.b', 'IV.a', 'IV.b', 'V.a', 'V.b', 'Non-Eselon')
    ]
    distinct_levels = (
        db.session.query(MasterTunkinClass.class_level)
        .distinct()
        .order_by(MasterTunkinClass.class_level.asc())
        .all()
    )
    class_list = [SimpleNamespace(CLASS_ID=row[0], class_level=row[0]) for row in distinct_levels]

    return render_template(
        'pages/dashboard_1/Kepegawaian Data Pegawai.html',
        unit_kerja_list=unit_kerja_list,
        jabatan_list=jabatan_list,
        golongan_list=golongan_list,
        eselon_list=eselon_list,
        class_list=class_list,
    )


def api_pegawai_get():
    """API: Get data pegawai by NIP."""
    try:
        nip = request.args.get('nip', '').strip()
        if not nip:
            return jsonify({'error': 'NIP tidak boleh kosong'})

        pegawai = Pegawai.query.filter_by(nip=nip).first()
        if not pegawai:
            return jsonify({'error': 'Pegawai tidak ditemukan'})

        return jsonify({'success': True, 'data': _pegawai_to_form_dict(pegawai)})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_pegawai_save():
    """API: Simpan/Update data pegawai."""
    try:
        data = request.get_json() or {}
        nip = (data.get('nip') or '').strip()
        nama = (data.get('nama') or '').strip()
        tgl_masuk = _safe_date(data.get('tgl_masuk'))

        if not nip:
            return jsonify({'error': 'NIP tidak boleh kosong'})
        if not nama:
            return jsonify({'error': 'Nama tidak boleh kosong'})
        if not tgl_masuk:
            return jsonify({'error': 'Tanggal Masuk tidak boleh kosong'})

        pegawai = Pegawai.query.filter_by(nip=nip).first()
        is_update = pegawai is not None
        if not pegawai:
            pegawai = Pegawai(nip=nip)
            db.session.add(pegawai)

        default_unit = UnitKerja.query.order_by(UnitKerja.id.asc()).first()
        unit_id = _safe_int(data.get('unit_kerja_id'), default_unit.id if default_unit else 1)

        pegawai.nama = nama
        pegawai.unit_kerja_id = unit_id
        pegawai.jabatan_id = _safe_int(data.get('jabatan_id'))
        pegawai.golongan_id = _safe_int(data.get('gol_id'))
        pegawai.eselon = (data.get('eselon') or '').strip() or None
        pegawai.class_level = _safe_int(data.get('class_id'))
        pegawai.alamat = (data.get('alamat') or '').strip() or None
        pegawai.jenis_kelamin = _resolve_jenis_kelamin(data.get('jenis_kel'))
        pegawai.tgl_lahir = _safe_date(data.get('tgl_lahir'))
        pegawai.kelurahan = (data.get('kelurahan') or '').strip() or None
        pegawai.kecamatan = (data.get('kecamatan') or '').strip() or None
        pegawai.kota = (data.get('kota') or '').strip() or None
        pegawai.no_telp = (data.get('no_telp') or '').strip() or None
        pegawai.email = (data.get('email') or data.get('mail') or '').strip() or None
        pegawai.tgl_masuk = tgl_masuk
        pegawai.tmt_pangkat = _safe_date(data.get('tmt_pangkat'))
        pegawai.tmt_cpns = _safe_date(data.get('tmt_cpns'))
        pegawai.tmt_pns = _safe_date(data.get('tmt_pns'))
        pegawai.tmt_class = _safe_date(data.get('tmt_class'))
        pegawai.tmt_jabatan = _safe_date(data.get('tmt_jabatan'))
        pegawai.gol_recruit = (data.get('gol_recruit') or '').strip() or None
        pegawai.status_kepegawaian = _resolve_status_kepegawaian(data.get('status_peg'))
        is_keluar = str(data.get('is_keluar', 'N')).upper() == 'Y'
        pegawai.is_keluar = is_keluar
        pegawai.status_aktif_pegawai = not is_keluar
        pegawai.tgl_keluar = _safe_date(data.get('tgl_keluar')) if is_keluar else None
        pegawai.alasan_keluar = (data.get('alasan_keluar') or '').strip() if is_keluar else None
        pegawai.updated_by = _actor()
        db.session.flush()

        # Pastikan pegawai baru memiliki akun login dengan password hash (bukan plaintext)
        if not is_update:
            existing_user = User.query.filter_by(username=nip).first()
            if not existing_user:
                default_pw = os.getenv('DEFAULT_USER_PASSWORD') or secrets.token_urlsafe(12)
                new_user = User(
                    pegawai_id=pegawai.id,
                    username=nip,
                    password_hash=generate_password_hash(default_pw),
                    is_active=not is_keluar,
                )
                db.session.add(new_user)
                db.session.flush()
                peg_role = Role.query.filter_by(kode_role='pegawai').first()
                if peg_role:
                    db.session.add(UserRole(user_id=new_user.id, role_id=peg_role.id, modul='KINERJA'))

        db.session.commit()
        msg = 'Data pegawai berhasil diupdate' if is_update else 'Data pegawai berhasil disimpan'
        return jsonify({'success': True, 'message': msg})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_pegawai_delete():
    """API: Delete pegawai."""
    try:
        data = request.get_json() or {}
        nip = (data.get('nip') or '').strip()
        if not nip:
            return jsonify({'error': 'NIP tidak boleh kosong'})

        pegawai = Pegawai.query.filter_by(nip=nip).first()
        if not pegawai:
            return jsonify({'error': 'Pegawai tidak ditemukan'})

        db.session.delete(pegawai)
        db.session.commit()
        return jsonify({'success': True, 'message': 'Data pegawai berhasil dihapus'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


# ==============================================================================
# HELPER SHARED UNTUK DINAS LUAR (UMUM, OPERASI, PELATIHAN)
# ==============================================================================

def _upsert_sprin(no_surat, tipe_sprin, tgl_awal, tgl_akhir, perihal, penempatan,
                  status_um_bool=False, klasifikasi_kode=None, lampiran_path=None,
                  sprin_id_existing=None):
    sprin = None
    if sprin_id_existing and str(sprin_id_existing).isdigit():
        sprin = db.session.get(Sprin, int(sprin_id_existing))
    if not sprin and no_surat:
        sprin = Sprin.query.filter_by(no_sprin=no_surat).first()

    tgl_aw = tgl_awal or datetime.today().date()
    tgl_ak = tgl_akhir or tgl_aw

    if not sprin:
        sprin = Sprin(
            no_sprin=no_surat,
            tipe_sprin=tipe_sprin,
            tgl_sprin=tgl_ak,
            tgl_awal=tgl_aw,
            tgl_akhir=tgl_ak,
            perihal=perihal or '-',
            created_by=_actor(),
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


def _upsert_dinas_peserta(sprin: Sprin, sub_jenis: str, peserta_list: list, lampiran_path=None):
    saved_count = 0
    for item in peserta_list:
        nip = (item.get('nip') or '').strip()
        tgl_awal = _safe_date(item.get('tgl_awal')) or sprin.tgl_awal
        tgl_akhir = _safe_date(item.get('tgl_akhir')) or sprin.tgl_akhir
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
            existing.updated_by = _actor()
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
                updated_by=_actor(),
            )
            db.session.add(kd)
        saved_count += 1
    return saved_count


# ==============================================================================
# DINAS LUAR OPERASI
# ==============================================================================

def kepegawaian_dinas_luar_operasi():
    """Render halaman Kepegawaian Dinas Luar Operasi."""
    return render_template('pages/dashboard_1/Kepegawaian Dinas Luar Operasi.html')


def api_dinas_luar_operasi_save():
    """API: Simpan Header + Peserta Dinas Luar Operasi."""
    try:
        data = request.get_json() or {}
        no_surat = (data.get('no_surat') or '').strip()
        tgl_awal_surat = _safe_date(data.get('tgl_awal_surat'))
        tgl_akhir_surat = _safe_date(data.get('tgl_akhir_surat'))
        keterangan = data.get('keterangan', '')
        penempatan = data.get('penempatan', '')
        jenis_operasi = bool(data.get('jenis_operasi', True))
        status_um = str(data.get('status_um', '1'))
        peserta_list = data.get('peserta', [])
        nama_file = data.get('nama_file', '-')
        is_update = bool(data.get('is_update', False))
        guid_sprin_existing = data.get('guid_sprin', '')
        save_header_only = bool(data.get('save_header_only', False))

        if not no_surat:
            return jsonify({'success': False, 'error': 'No. Surat tidak boleh kosong'})
        if not tgl_awal_surat or not tgl_akhir_surat:
            return jsonify({'success': False, 'error': 'Tanggal Surat tidak boleh kosong'})

        sprin = _upsert_sprin(
            no_surat=no_surat,
            tipe_sprin='OPR',
            tgl_awal=tgl_awal_surat,
            tgl_akhir=tgl_akhir_surat,
            perihal=keterangan,
            penempatan=penempatan,
            status_um_bool=(status_um != '0'),
            klasifikasi_kode='1' if jenis_operasi else '0',
            lampiran_path=nama_file,
            sprin_id_existing=guid_sprin_existing,
        )

        if save_header_only:
            db.session.commit()
            return jsonify({
                'success': True,
                'message': 'Header berhasil disimpan',
                'guid_sprin': str(sprin.id),
            })

        if not peserta_list:
            return jsonify({'success': False, 'error': 'Peserta tidak boleh kosong'})

        if is_update:
            KetidakhadiranDinas.query.filter_by(
                sprin_id=sprin.id, kategori='DinasLuar', sub_jenis='OP'
            ).delete()
            db.session.flush()

        saved_count = _upsert_dinas_peserta(sprin, 'OP', peserta_list, lampiran_path=nama_file)
        db.session.commit()
        return jsonify({
            'success': True,
            'message': f'{saved_count} peserta berhasil disimpan',
            'guid_sprin': str(sprin.id),
        })
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_dinas_luar_operasi_save_peserta():
    """API: Simpan Peserta Dinas Luar Operasi (setelah header ada)."""
    try:
        data = request.get_json() or {}
        guid_sprin = data.get('guid_sprin', '')
        peserta_list = data.get('peserta', [])
        nama_file = data.get('nama_file', '-')

        if not guid_sprin or not str(guid_sprin).isdigit():
            return jsonify({'success': False, 'error': 'GUID SPRIN tidak valid'})
        if not peserta_list:
            return jsonify({'success': False, 'error': 'Peserta tidak boleh kosong'})

        sprin = db.session.get(Sprin, int(guid_sprin))
        if not sprin:
            return jsonify({'success': False, 'error': 'Header tidak ditemukan'})

        saved_count = _upsert_dinas_peserta(sprin, 'OP', peserta_list, lampiran_path=nama_file)
        db.session.commit()
        return jsonify({'success': True, 'message': f'{saved_count} peserta berhasil disimpan'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_dinas_luar_operasi_get():
    """API: Get data Dinas Luar Operasi by No Surat."""
    try:
        no_surat = request.args.get('no_surat', '').strip()
        if not no_surat:
            return jsonify({'success': False, 'error': 'No Surat tidak boleh kosong'})

        rows = (
            db.session.query(KetidakhadiranDinas, Pegawai, Sprin)
            .join(Pegawai, KetidakhadiranDinas.pegawai_id == Pegawai.id)
            .outerjoin(Sprin, KetidakhadiranDinas.sprin_id == Sprin.id)
            .filter(
                KetidakhadiranDinas.no_surat == no_surat,
                KetidakhadiranDinas.kategori == 'DinasLuar',
                KetidakhadiranDinas.sub_jenis == 'OP',
            )
            .order_by(Pegawai.nama.asc())
            .all()
        )
        if not rows:
            return jsonify({'success': False, 'error': 'Data tidak ditemukan'})

        first_kd, _, first_sprin = rows[0]
        header = {
            'guid_sprin': str(first_kd.sprin_id or ''),
            'no_surat': first_kd.no_surat,
            'tgl_awal_surat': first_sprin.tgl_awal.strftime('%Y-%m-%d') if first_sprin and first_sprin.tgl_awal else (first_kd.tgl_awal.strftime('%Y-%m-%d') if first_kd.tgl_awal else ''),
            'tgl_akhir_surat': first_sprin.tgl_akhir.strftime('%Y-%m-%d') if first_sprin and first_sprin.tgl_akhir else (first_kd.tgl_akhir.strftime('%Y-%m-%d') if first_kd.tgl_akhir else ''),
            'keterangan': first_kd.keterangan or '',
            'penempatan': first_kd.penempatan or '',
            'status_um': '1' if first_kd.status_uang_makan else '0',
            'tipe': first_sprin.klasifikasi_kode if first_sprin and first_sprin.klasifikasi_kode else '1',
            'nama_file': first_kd.lampiran_path or '-',
        }

        peserta = []
        for kd, peg, _ in rows:
            st = '1' if kd.status_uang_makan else '0'
            peserta.append({
                'transaksi_id': str(kd.id),
                'nip': peg.nip,
                'nama': peg.nama,
                'tgl_awal': kd.tgl_awal.strftime('%Y-%m-%d') if kd.tgl_awal else '',
                'tgl_akhir': kd.tgl_akhir.strftime('%Y-%m-%d') if kd.tgl_akhir else '',
                'status_um': st,
                'status_um_name': 'Terpotong' if st == '1' else 'Tdk Terpotong',
            })

        return jsonify({'success': True, 'data': {'header': header, 'peserta': peserta}})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_dinas_luar_operasi_delete():
    """API: Delete Dinas Luar Operasi."""
    try:
        data = request.get_json() or {}
        guid_sprin = data.get('guid_sprin', '')
        transaksi_id = data.get('transaksi_id', '')

        if not guid_sprin and not transaksi_id:
            return jsonify({'success': False, 'error': 'Parameter tidak lengkap'})

        closing_date = _get_closing_date()
        if transaksi_id and str(transaksi_id).isdigit():
            kd = db.session.get(KetidakhadiranDinas, int(transaksi_id))
            if kd:
                if closing_date and kd.tgl_awal <= closing_date:
                    return jsonify({'success': False, 'error': f'Data sudah di-closing pada {closing_date}'})
                db.session.delete(kd)
        elif guid_sprin and str(guid_sprin).isdigit():
            sprin = db.session.get(Sprin, int(guid_sprin))
            if sprin:
                if closing_date and sprin.tgl_awal <= closing_date:
                    return jsonify({'success': False, 'error': f'Data sudah di-closing pada {closing_date}'})
                db.session.delete(sprin)

        db.session.commit()
        return jsonify({'success': True, 'message': 'Data berhasil dihapus'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


# ==============================================================================
# DINAS LUAR PELATIHAN / POTENSI
# ==============================================================================

def kepegawaian_dinas_luar_pelatihan():
    """Render halaman Kepegawaian Dinas Luar Pelatihan."""
    return render_template('pages/dashboard_1/Kepegawaian Dinas Luar Pelatihan.html')


def api_dinas_luar_pelatihan_save_peserta():
    """API: Simpan Peserta Dinas Luar Pelatihan (Potensi)."""
    try:
        data = request.get_json() or {}
        guid_sprin = data.get('guid_sprin', '')
        peserta_list = data.get('peserta', [])
        nama_file = data.get('nama_file', '-')

        if not guid_sprin or not str(guid_sprin).isdigit():
            return jsonify({'success': False, 'error': 'GUID SPRIN tidak valid'})
        if not peserta_list:
            return jsonify({'success': False, 'error': 'Peserta tidak boleh kosong'})

        sprin = db.session.get(Sprin, int(guid_sprin))
        if not sprin:
            return jsonify({'success': False, 'error': 'Header tidak ditemukan'})

        saved_count = _upsert_dinas_peserta(sprin, 'PL', peserta_list, lampiran_path=nama_file)
        db.session.commit()
        return jsonify({'success': True, 'message': f'{saved_count} peserta berhasil disimpan'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_dinas_luar_pelatihan_get():
    """API: Get data Dinas Luar Pelatihan by No Surat."""
    try:
        no_surat = request.args.get('no_surat', '').strip()
        if not no_surat:
            return jsonify({'success': False, 'error': 'No Surat tidak boleh kosong'})

        rows = (
            db.session.query(KetidakhadiranDinas, Pegawai, Sprin)
            .join(Pegawai, KetidakhadiranDinas.pegawai_id == Pegawai.id)
            .outerjoin(Sprin, KetidakhadiranDinas.sprin_id == Sprin.id)
            .filter(
                KetidakhadiranDinas.no_surat == no_surat,
                KetidakhadiranDinas.kategori == 'DinasLuar',
                KetidakhadiranDinas.sub_jenis == 'PL',
            )
            .order_by(Pegawai.nama.asc())
            .all()
        )
        if not rows:
            return jsonify({'success': False, 'error': 'Data tidak ditemukan'})

        first_kd, _, first_sprin = rows[0]
        header = {
            'guid_sprin': str(first_kd.sprin_id or ''),
            'no_surat': first_kd.no_surat,
            'tgl_awal_surat': first_sprin.tgl_awal.strftime('%Y-%m-%d') if first_sprin and first_sprin.tgl_awal else '',
            'tgl_akhir_surat': first_sprin.tgl_akhir.strftime('%Y-%m-%d') if first_sprin and first_sprin.tgl_akhir else '',
            'keterangan': first_kd.keterangan or '',
            'penempatan': first_kd.penempatan or '',
            'status_um': '1' if first_kd.status_uang_makan else '0',
            'nama_file': first_kd.lampiran_path or '-',
        }
        peserta = [
            {
                'transaksi_id': str(kd.id),
                'nip': peg.nip,
                'nama': peg.nama,
                'tgl_awal': kd.tgl_awal.strftime('%Y-%m-%d') if kd.tgl_awal else '',
                'tgl_akhir': kd.tgl_akhir.strftime('%Y-%m-%d') if kd.tgl_akhir else '',
                'status_um': '1' if kd.status_uang_makan else '0',
            }
            for kd, peg, _ in rows
        ]
        return jsonify({'success': True, 'data': {'header': header, 'peserta': peserta}})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_dinas_luar_pelatihan_delete():
    """API: Delete Dinas Luar Pelatihan."""
    return api_dinas_luar_operasi_delete()


# ==============================================================================
# DINAS LUAR UMUM
# ==============================================================================

def kepegawaian_dinas_luar_umum():
    return render_template('pages/dashboard_1/Kepegawaian Dinas Luar Umum.html')


def api_dinas_luar_search_pegawai():
    """API: Search pegawai untuk Select2."""
    q = request.args.get('q', '').strip()
    pegawai_list = (
        Pegawai.query.filter(
            Pegawai.is_keluar.is_(False),
            db.or_(Pegawai.nama.ilike(f'%{q}%'), Pegawai.nip.ilike(f'%{q}%')),
        )
        .order_by(Pegawai.nama.asc())
        .limit(30)
        .all()
    )
    return jsonify({'results': [{'id': p.nip, 'text': f"{p.nip} - {p.nama}"} for p in pegawai_list]})


def api_sprin_header_save():
    """API: Simpan Header ke SPRIN terlebih dahulu."""
    try:
        data = request.get_json() or {}
        no_surat = (data.get('no_surat') or '').strip()
        tgl_awal = _safe_date(data.get('tgl_awal_surat'))
        tgl_akhir = _safe_date(data.get('tgl_akhir_surat'))
        keterangan = data.get('keterangan', '')
        penempatan = data.get('penempatan', '')
        type_sprin_id = (data.get('type_sprin_id') or 'DL').strip()

        if not no_surat:
            return jsonify({'error': 'No. Surat tidak boleh kosong'})

        sprin = _upsert_sprin(
            no_surat=no_surat,
            tipe_sprin=type_sprin_id if type_sprin_id in ('DL', 'OPR', 'POT') else 'DL',
            tgl_awal=tgl_awal,
            tgl_akhir=tgl_akhir,
            perihal=keterangan,
            penempatan=penempatan,
        )
        db.session.commit()
        return jsonify({
            'success': True,
            'guid_sprin': str(sprin.id),
            'message': 'Header berhasil disimpan',
        })
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_dinas_luar_save_peserta():
    """API: Simpan Peserta ke DINAS_LUAR (setelah header ada)."""
    try:
        data = request.get_json() or {}
        guid_sprin = data.get('guid_sprin', '')
        peserta_list = data.get('peserta', [])

        if not guid_sprin or not str(guid_sprin).isdigit():
            return jsonify({'error': 'GUID SPRIN tidak valid'})
        if not peserta_list:
            return jsonify({'error': 'Peserta tidak boleh kosong'})

        sprin = db.session.get(Sprin, int(guid_sprin))
        if not sprin:
            return jsonify({'error': 'Header tidak ditemukan'})

        saved_count = _upsert_dinas_peserta(sprin, 'DL', peserta_list)
        db.session.commit()
        return jsonify({'success': True, 'message': f'{saved_count} peserta berhasil disimpan'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_dinas_luar_save():
    """API: Simpan Header + Peserta Dinas Luar Umum."""
    try:
        data = request.get_json() or {}
        no_surat = (data.get('no_surat') or '').strip()
        tgl_awal_surat = _safe_date(data.get('tgl_awal_surat'))
        tgl_akhir_surat = _safe_date(data.get('tgl_akhir_surat'))
        keterangan = data.get('keterangan', '')
        penempatan = data.get('penempatan', '')
        status_um = str(data.get('status_um', '0'))
        peserta_list = data.get('peserta', [])

        if not no_surat:
            return jsonify({'error': 'No. Surat tidak boleh kosong'})
        if not peserta_list:
            return jsonify({'error': 'Peserta tidak boleh kosong'})

        sprin = _upsert_sprin(
            no_surat=no_surat,
            tipe_sprin='DL',
            tgl_awal=tgl_awal_surat,
            tgl_akhir=tgl_akhir_surat,
            perihal=keterangan,
            penempatan=penempatan,
            status_um_bool=(status_um != '0'),
        )
        saved_count = _upsert_dinas_peserta(sprin, 'DL', peserta_list)
        db.session.commit()
        return jsonify({
            'success': True,
            'message': f'{saved_count} peserta berhasil disimpan',
            'guid_sprin': str(sprin.id),
        })
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_dinas_luar_get():
    """API: Get data Dinas Luar Umum by No Surat."""
    try:
        no_surat = request.args.get('no_surat', '').strip()
        if not no_surat:
            return jsonify({'error': 'No Surat tidak boleh kosong'})

        rows = (
            db.session.query(KetidakhadiranDinas, Pegawai, Sprin)
            .join(Pegawai, KetidakhadiranDinas.pegawai_id == Pegawai.id)
            .outerjoin(Sprin, KetidakhadiranDinas.sprin_id == Sprin.id)
            .filter(
                KetidakhadiranDinas.no_surat == no_surat,
                KetidakhadiranDinas.kategori == 'DinasLuar',
                KetidakhadiranDinas.sub_jenis == 'DL',
            )
            .all()
        )
        if not rows:
            return jsonify({'error': 'Data tidak ditemukan'})

        first_kd, _, first_sprin = rows[0]
        header = {
            'guid_sprin': str(first_kd.sprin_id or ''),
            'no_surat': first_kd.no_surat,
            'tgl_awal_surat': first_sprin.tgl_awal.strftime('%Y-%m-%d') if first_sprin and first_sprin.tgl_awal else '',
            'tgl_akhir_surat': first_sprin.tgl_akhir.strftime('%Y-%m-%d') if first_sprin and first_sprin.tgl_akhir else '',
            'keterangan': first_kd.keterangan or '',
            'penempatan': first_kd.penempatan or '',
            'status_um': '1' if first_kd.status_uang_makan else '0',
        }
        peserta = [
            {
                'transaksi_id': str(kd.id),
                'nip': peg.nip,
                'nama': peg.nama,
                'tgl_awal': kd.tgl_awal.strftime('%Y-%m-%d') if kd.tgl_awal else '',
                'tgl_akhir': kd.tgl_akhir.strftime('%Y-%m-%d') if kd.tgl_akhir else '',
                'status_um': '1' if kd.status_uang_makan else '0',
            }
            for kd, peg, _ in rows
        ]
        return jsonify({'success': True, 'data': {'header': header, 'peserta': peserta}})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_dinas_luar_delete():
    """API: Delete Dinas Luar."""
    try:
        data = request.get_json() or {}
        guid_sprin = data.get('guid_sprin', '')
        transaksi_id = data.get('transaksi_id', '')

        if transaksi_id and str(transaksi_id).isdigit():
            kd = db.session.get(KetidakhadiranDinas, int(transaksi_id))
            if kd:
                db.session.delete(kd)
        elif guid_sprin and str(guid_sprin).isdigit():
            sprin = db.session.get(Sprin, int(guid_sprin))
            if sprin:
                db.session.delete(sprin)
        else:
            return jsonify({'error': 'Parameter tidak lengkap'})

        db.session.commit()
        return jsonify({'success': True, 'message': 'Data berhasil dihapus'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


# ==============================================================================
# MUTASI PENEMPATAN PEGAWAI
# ==============================================================================

def kepegawaian_mutasi_penempatan_pegawai():
    """Render halaman Kepegawaian Mutasi Penempatan Pegawai."""
    unit_kerja_list = UnitKerja.query.filter_by(is_aktif=True).order_by(UnitKerja.nama_unit.asc()).all()
    return render_template(
        'pages/dashboard_1/Kepegawaian Mutasi Penempatan Pegawai.html',
        unit_kerja_list=unit_kerja_list,
    )


def api_mutasi_save():
    """API: Simpan Data Mutasi Penempatan Pegawai."""
    try:
        data = request.get_json() or {}
        no_sk = (data.get('no_sk') or '').strip()
        tgl_mutasi = _safe_date(data.get('tgl_mutasi'))
        unit_kerja_raw = data.get('unit_kerja_id', '')
        keterangan = data.get('keterangan', '')
        peserta_list = data.get('peserta', [])
        is_edit = bool(data.get('is_edit', False))

        if not no_sk:
            return jsonify({'success': False, 'error': 'No. SK tidak boleh kosong'})
        if not tgl_mutasi:
            return jsonify({'success': False, 'error': 'Tanggal Mutasi tidak boleh kosong'})
        if not unit_kerja_raw:
            return jsonify({'success': False, 'error': 'Unit Kerja tujuan tidak boleh kosong'})
        if not peserta_list:
            return jsonify({'success': False, 'error': 'Peserta tidak boleh kosong'})

        if not is_edit:
            existing = RiwayatKepegawaian.query.filter_by(
                no_sk=no_sk, jenis_riwayat='mutasi_unit'
            ).first()
            if existing:
                return jsonify({'success': False, 'error': 'No SK sudah ter-record di database'})

        unit = None
        if str(unit_kerja_raw).isdigit():
            unit = db.session.get(UnitKerja, int(unit_kerja_raw))
        if not unit:
            unit = UnitKerja.query.filter(UnitKerja.nama_unit.ilike(str(unit_kerja_raw).strip())).first()
        if not unit:
            return jsonify({'success': False, 'error': 'Unit Kerja tujuan tidak valid'})

        RiwayatKepegawaian.query.filter_by(no_sk=no_sk, jenis_riwayat='mutasi_unit').delete()
        db.session.flush()

        saved_count = 0
        for item in peserta_list:
            nip = (item.get('nip') or '').strip()
            if not nip:
                continue
            peg = Pegawai.query.filter_by(nip=nip).first()
            if not peg:
                continue

            peg.unit_kerja_id = unit.id
            peg.updated_by = _actor()

            mutasi = RiwayatKepegawaian(
                pegawai_id=peg.id,
                jenis_riwayat='mutasi_unit',
                unit_kerja_id=unit.id,
                tgl_berlaku=tgl_mutasi,
                no_sk=no_sk,
                keterangan=keterangan,
                created_by=_actor(),
            )
            db.session.add(mutasi)
            saved_count += 1

        db.session.commit()
        return jsonify({
            'success': True,
            'message': f'{saved_count} pegawai berhasil dimutasi',
            'no_sk': no_sk,
        })
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_mutasi_get():
    """API: Get data Mutasi by No SK."""
    try:
        no_sk = request.args.get('no_sk', '').strip()
        if not no_sk:
            return jsonify({'success': False, 'error': 'No SK tidak boleh kosong'})

        mutasi_list = (
            db.session.query(RiwayatKepegawaian, Pegawai)
            .join(Pegawai, RiwayatKepegawaian.pegawai_id == Pegawai.id)
            .filter(
                RiwayatKepegawaian.no_sk == no_sk,
                RiwayatKepegawaian.jenis_riwayat == 'mutasi_unit',
            )
            .order_by(Pegawai.nama.asc())
            .all()
        )
        if not mutasi_list:
            return jsonify({'success': False, 'error': 'Data tidak ditemukan'})

        first_mut, _ = mutasi_list[0]
        header = {
            'no_sk': first_mut.no_sk,
            'tgl_mutasi': first_mut.tgl_berlaku.strftime('%Y-%m-%d') if first_mut.tgl_berlaku else '',
            'unit_kerja_id': str(first_mut.unit_kerja_id or ''),
            'keterangan': first_mut.keterangan or '',
        }
        peserta = [{'nip': peg.nip, 'nama': peg.nama} for _, peg in mutasi_list]
        return jsonify({'success': True, 'data': {'header': header, 'peserta': peserta}})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_mutasi_delete():
    """API: Delete data Mutasi by No SK."""
    try:
        data = request.get_json() or {}
        no_sk = (data.get('no_sk') or '').strip()
        if not no_sk:
            return jsonify({'success': False, 'error': 'No SK tidak boleh kosong'})

        deleted = RiwayatKepegawaian.query.filter_by(
            no_sk=no_sk, jenis_riwayat='mutasi_unit'
        ).delete()
        db.session.commit()
        return jsonify({'success': True, 'message': f'{deleted} data mutasi berhasil dihapus'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_mutasi_cari():
    """API: Cari data Mutasi."""
    try:
        f1 = request.args.get('filter_field1', '').strip()
        v1 = request.args.get('filter_value1', '').strip()
        f2 = request.args.get('filter_field2', '').strip()
        v2 = request.args.get('filter_value2', '').strip()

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
        data = [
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
        return jsonify({'success': True, 'data': data, 'total': len(data)})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e, extra={'data': []})


def api_mutasi_get_filter_fields():
    fields = [
        {'field_id': 'NIP', 'field_name': 'NIP'},
        {'field_id': 'Nama', 'field_name': 'Nama Pegawai'},
        {'field_id': 'NoSK', 'field_name': 'No. SK'},
    ]
    return jsonify({'success': True, 'data': fields})


# ==============================================================================
# PEGAWAI CUTI
# ==============================================================================

def kepegawaian_pegawai_cuti():
    """Render halaman Kepegawaian Pegawai Cuti."""
    return render_template('pages/dashboard_1/Kepegawaian Pegawai Cuti.html')


def api_cuti_save():
    """API: Simpan Data Cuti Pegawai + sinkronkan baris Absensi."""
    try:
        data = request.get_json() or {}
        nip = (data.get('nip') or '').strip()
        tgl_awal = _safe_date(data.get('tgl_awal'))
        tgl_akhir = _safe_date(data.get('tgl_akhir'))
        keterangan = data.get('keterangan', '')
        jenis_cuti = (data.get('jenis_cuti') or '').strip()
        transaksi_id_existing = data.get('transaksi_id', '')

        if not nip:
            return jsonify({'success': False, 'error': 'Pegawai tidak boleh kosong'})
        if not tgl_awal or not tgl_akhir:
            return jsonify({'success': False, 'error': 'Tanggal tidak boleh kosong'})
        if not jenis_cuti:
            return jsonify({'success': False, 'error': 'Jenis Cuti tidak boleh kosong'})

        peg = Pegawai.query.filter_by(nip=nip).first()
        if not peg:
            return jsonify({'success': False, 'error': 'Pegawai tidak ditemukan'})

        # Cek kalender
        expected_days = (tgl_akhir - tgl_awal).days + 1
        kalender_rows = Kalender.query.filter(
            Kalender.tgl_kerja >= tgl_awal,
            Kalender.tgl_kerja <= tgl_akhir,
        ).all()
        if len(kalender_rows) < expected_days:
            return jsonify({
                'success': False,
                'error': 'Master Kalender ada yang belum tercreate sesuai range tanggal',
            })

        # Hapus transaksi lama jika update
        if transaksi_id_existing:
            if str(transaksi_id_existing).isdigit():
                old_kd = db.session.get(KetidakhadiranDinas, int(transaksi_id_existing))
                if old_kd:
                    Absensi.query.filter_by(ref_transaksi_id=f"CUTI_{old_kd.id}").delete()
                    db.session.delete(old_kd)
            else:
                Absensi.query.filter_by(ref_transaksi_id=str(transaksi_id_existing)).delete()
            db.session.flush()

        new_kd = KetidakhadiranDinas(
            pegawai_id=peg.id,
            kategori='Cuti',
            sub_jenis=jenis_cuti,
            tgl_awal=tgl_awal,
            tgl_akhir=tgl_akhir,
            penempatan=jenis_cuti,
            keterangan=keterangan,
            no_surat='-',
            pendukung_valid=True,
            status_uang_makan=False,
            status_approval='approved',
            updated_by=_actor(),
        )
        db.session.add(new_kd)
        db.session.flush()

        ref_id = f"CUTI_{new_kd.id}"
        potongan = AturanPotongan.query.filter_by(kategori='CUTI', tingkat=jenis_cuti).first()
        persen_pot = float(potongan.persen_pot) if potongan else 0.0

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
            ab.updated_in_by = _actor()
            ab.updated_in_at = datetime.now()

        db.session.commit()
        return jsonify({
            'success': True,
            'message': 'Data Cuti berhasil disimpan',
            'transaksi_id': str(new_kd.id),
        })
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_cuti_get():
    """API: Get data Cuti by TransaksiID."""
    try:
        transaksi_id = request.args.get('transaksi_id', '').strip()
        if not transaksi_id or not transaksi_id.isdigit():
            return jsonify({'success': False, 'error': 'Transaksi ID tidak valid'})

        kd = (
            KetidakhadiranDinas.query.options(joinedload(KetidakhadiranDinas.pegawai))
            .filter_by(id=int(transaksi_id), kategori='Cuti')
            .first()
        )
        if not kd:
            return jsonify({'success': False, 'error': 'Data tidak ditemukan'})

        potongan = AturanPotongan.query.filter_by(kategori='CUTI', tingkat=kd.sub_jenis).first()
        result = {
            'transaksi_id': str(kd.id),
            'nip': kd.pegawai.nip if kd.pegawai else '-',
            'nama': kd.pegawai.nama if kd.pegawai else '-',
            'tgl_awal': kd.tgl_awal.strftime('%Y-%m-%d') if kd.tgl_awal else '',
            'tgl_akhir': kd.tgl_akhir.strftime('%Y-%m-%d') if kd.tgl_akhir else '',
            'keterangan': kd.keterangan or '',
            'jenis_cuti': kd.sub_jenis or '',
            'jenis_cuti_nama': potongan.nama_potongan if potongan else (kd.sub_jenis or ''),
            'update_by': kd.updated_by or '',
            'update_date': kd.updated_at.strftime('%d-%b-%Y %H:%M') if kd.updated_at else '',
        }
        return jsonify({'success': True, 'data': result})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_cuti_delete():
    """API: Delete data Cuti."""
    try:
        data = request.get_json() or {}
        transaksi_id = data.get('transaksi_id', '')
        if not transaksi_id or not str(transaksi_id).isdigit():
            return jsonify({'success': False, 'error': 'Transaksi ID tidak valid'})

        kd = KetidakhadiranDinas.query.filter_by(id=int(transaksi_id), kategori='Cuti').first()
        if kd:
            Absensi.query.filter_by(ref_transaksi_id=f"CUTI_{kd.id}").delete()
            db.session.delete(kd)
            db.session.commit()

        return jsonify({'success': True, 'message': 'Data Cuti berhasil dihapus'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_cuti_cari():
    """API: Cari data Cuti."""
    try:
        f1 = request.args.get('filter_field1', '').strip()
        v1 = request.args.get('filter_value1', '').strip()
        f2 = request.args.get('filter_field2', '').strip()
        v2 = request.args.get('filter_value2', '').strip()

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
        data = [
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
        return jsonify({'success': True, 'data': data, 'total': len(data)})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e, extra={'data': []})


def api_cuti_get_jenis():
    """API: Get list Jenis Cuti dari AturanPotongan."""
    try:
        potongan_list = (
            AturanPotongan.query.filter_by(kategori='CUTI')
            .order_by(AturanPotongan.tingkat.asc())
            .all()
        )
        data = [
            {'tingkat': p.tingkat, 'nama': p.nama_potongan, 'persen': float(p.persen_pot)}
            for p in potongan_list
        ]
        return jsonify({'success': True, 'data': data})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e, extra={'data': []})


def api_cuti_get_filter_fields():
    fields = [
        {'field_id': 'NIP', 'field_name': 'NIP'},
        {'field_id': 'Nama', 'field_name': 'Nama Pegawai'},
        {'field_id': 'KeteranganCuti', 'field_name': 'Keterangan Cuti'},
        {'field_id': 'JenisCuti', 'field_name': 'Jenis Cuti'},
    ]
    return jsonify({'success': True, 'data': fields})


# ==============================================================================
# SAKIT, TIDAK HADIR, CARI CUTI/MUTASI & UPLOAD LAMPIRAN DINAS LUAR
# ==============================================================================

def kepegawaian_cari_cuti():
    return render_template('pages/dashboard_1/Kepegawaian Cari Cuti.html')


def kepegawaian_cari_mutasi():
    return render_template('pages/dashboard_1/Kepegawaian Cari Mutasi.html')


def kepegawaian_pegawai_sakit():
    return render_template('pages/dashboard_1/Kepegawaian Pegawai Sakit.html')


def kepegawaian_pegawai_tidak_hadir():
    return render_template('pages/dashboard_1/Kepegawaian Pegawai Tidak Hadir.html')


def api_sakit_list():
    try:
        rows = (
            db.session.query(KetidakhadiranDinas, Pegawai)
            .join(Pegawai, KetidakhadiranDinas.pegawai_id == Pegawai.id)
            .filter(KetidakhadiranDinas.kategori == 'Sakit')
            .order_by(KetidakhadiranDinas.tgl_awal.desc(), KetidakhadiranDinas.id.desc())
            .limit(200)
            .all()
        )
        return jsonify({
            'success': True,
            'data': [
                {
                    'id': kd.id,
                    'nip': peg.nip,
                    'nama': peg.nama,
                    'tgl_awal': kd.tgl_awal.isoformat() if kd.tgl_awal else '',
                    'tgl_akhir': kd.tgl_akhir.isoformat() if kd.tgl_akhir else '',
                    'pendukung_valid': bool(kd.pendukung_valid),
                    'pendukung_label': 'Surat Dokter' if kd.pendukung_valid else 'Tanpa Surat Dokter',
                    'keterangan': kd.keterangan or '',
                    'updated_by': kd.updated_by or '-',
                }
                for kd, peg in rows
            ],
        })
    except Exception as e:
        return safe_error_response('Gagal memuat data pegawai sakit.', 500, exc=e, extra={'data': []})


def api_sakit_save():
    try:
        data = request.get_json(silent=True) or {}
        nip = (data.get('nip') or '').strip()
        tgl_awal = _safe_date(data.get('tgl_awal'))
        tgl_akhir = _safe_date(data.get('tgl_akhir')) or tgl_awal
        pendukung_raw = str(data.get('pendukung', '')).strip().lower()
        pendukung_valid = pendukung_raw in ('1', 'true', 'y', 'ya', 'ada', 'surat dokter')
        keterangan = (data.get('keterangan') or '').strip()

        if not nip or not tgl_awal:
            return jsonify({'success': False, 'error': 'Pegawai (NIP) dan Tanggal wajib diisi.'}), 400
        if tgl_akhir < tgl_awal:
            return jsonify({'success': False, 'error': 'Tanggal akhir tidak boleh sebelum tanggal awal.'}), 400

        peg = Pegawai.query.filter_by(nip=nip).first()
        if not peg:
            return jsonify({'success': False, 'error': 'Pegawai tidak ditemukan.'}), 404

        closing_date = _get_closing_date()
        if closing_date and tgl_awal <= closing_date:
            return jsonify({'success': False, 'error': f'Tanggal sudah di-closing pada {closing_date}.'}), 400

        kd = KetidakhadiranDinas(
            pegawai_id=peg.id,
            kategori='Sakit',
            sub_jenis='S-1' if pendukung_valid else 'S-5',
            tgl_awal=tgl_awal,
            tgl_akhir=tgl_akhir,
            keterangan=keterangan or ('Sakit (Surat Dokter)' if pendukung_valid else 'Sakit Tanpa Surat Dokter'),
            pendukung_valid=pendukung_valid,
            updated_by=_actor(),
        )
        db.session.add(kd)
        db.session.commit()
        return jsonify({'success': True, 'message': 'Data pegawai sakit berhasil disimpan.', 'id': kd.id})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal menyimpan data pegawai sakit.', 500, exc=e)


def api_sakit_delete():
    try:
        data = request.get_json(silent=True) or {}
        rec_id = data.get('id')
        if not rec_id or not str(rec_id).isdigit():
            return jsonify({'success': False, 'error': 'ID tidak valid.'}), 400
        kd = KetidakhadiranDinas.query.filter_by(id=int(rec_id), kategori='Sakit').first()
        if not kd:
            return jsonify({'success': False, 'error': 'Data tidak ditemukan.'}), 404
        db.session.delete(kd)
        db.session.commit()
        return jsonify({'success': True, 'message': 'Data pegawai sakit berhasil dihapus.'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal menghapus data pegawai sakit.', 500, exc=e)


def api_tidak_hadir_list():
    try:
        rows = (
            db.session.query(KetidakhadiranDinas, Pegawai)
            .join(Pegawai, KetidakhadiranDinas.pegawai_id == Pegawai.id)
            .filter(KetidakhadiranDinas.kategori.in_(['Ijin', 'Alpa']))
            .order_by(KetidakhadiranDinas.tgl_awal.desc(), KetidakhadiranDinas.id.desc())
            .limit(200)
            .all()
        )
        return jsonify({
            'success': True,
            'data': [
                {
                    'id': kd.id,
                    'nip': peg.nip,
                    'nama': peg.nama,
                    'kategori': kd.kategori,
                    'tgl_awal': kd.tgl_awal.isoformat() if kd.tgl_awal else '',
                    'tgl_akhir': kd.tgl_akhir.isoformat() if kd.tgl_akhir else '',
                    'pendukung_valid': bool(kd.pendukung_valid),
                    'izin_label': 'Dengan Izin' if kd.kategori == 'Ijin' or kd.pendukung_valid else 'Tanpa Keterangan',
                    'keterangan': kd.keterangan or '',
                    'updated_by': kd.updated_by or '-',
                }
                for kd, peg in rows
            ],
        })
    except Exception as e:
        return safe_error_response('Gagal memuat data pegawai tidak hadir.', 500, exc=e, extra={'data': []})


def api_tidak_hadir_save():
    try:
        data = request.get_json(silent=True) or {}
        nip = (data.get('nip') or '').strip()
        tgl_awal = _safe_date(data.get('tgl_awal'))
        tgl_akhir = _safe_date(data.get('tgl_akhir')) or tgl_awal
        izin_raw = str(data.get('izin', '')).strip().lower()
        dengan_izin = izin_raw in ('1', 'true', 'y', 'ya', 'izin', 'ijin', 'dengan izin')
        keterangan = (data.get('keterangan') or '').strip()

        if not nip or not tgl_awal:
            return jsonify({'success': False, 'error': 'Pegawai (NIP) dan Tanggal wajib diisi.'}), 400
        if tgl_akhir < tgl_awal:
            return jsonify({'success': False, 'error': 'Tanggal akhir tidak boleh sebelum tanggal awal.'}), 400

        peg = Pegawai.query.filter_by(nip=nip).first()
        if not peg:
            return jsonify({'success': False, 'error': 'Pegawai tidak ditemukan.'}), 404

        closing_date = _get_closing_date()
        if closing_date and tgl_awal <= closing_date:
            return jsonify({'success': False, 'error': f'Tanggal sudah di-closing pada {closing_date}.'}), 400

        kd = KetidakhadiranDinas(
            pegawai_id=peg.id,
            kategori='Ijin' if dengan_izin else 'Alpa',
            sub_jenis='I' if dengan_izin else 'TA',
            tgl_awal=tgl_awal,
            tgl_akhir=tgl_akhir,
            keterangan=keterangan or ('Tidak Hadir Dengan Izin' if dengan_izin else 'Tidak Hadir Tanpa Keterangan'),
            pendukung_valid=dengan_izin,
            updated_by=_actor(),
        )
        db.session.add(kd)
        db.session.commit()
        return jsonify({'success': True, 'message': 'Data pegawai tidak hadir berhasil disimpan.', 'id': kd.id})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal menyimpan data pegawai tidak hadir.', 500, exc=e)


def api_tidak_hadir_delete():
    try:
        data = request.get_json(silent=True) or {}
        rec_id = data.get('id')
        if not rec_id or not str(rec_id).isdigit():
            return jsonify({'success': False, 'error': 'ID tidak valid.'}), 400
        kd = KetidakhadiranDinas.query.filter(
            KetidakhadiranDinas.id == int(rec_id),
            KetidakhadiranDinas.kategori.in_(['Ijin', 'Alpa']),
        ).first()
        if not kd:
            return jsonify({'success': False, 'error': 'Data tidak ditemukan.'}), 404
        db.session.delete(kd)
        db.session.commit()
        return jsonify({'success': True, 'message': 'Data pegawai tidak hadir berhasil dihapus.'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal menghapus data pegawai tidak hadir.', 500, exc=e)


def api_upload_dokumen_dinas():
    """Upload file fisik lampiran Dinas Luar (PDF/JPG/PNG/WEBP) ke static/dokumen_file/."""
    if 'file' not in request.files:
        return jsonify({'success': False, 'error': 'File lampiran wajib dipilih.'}), 400
    file = request.files['file']
    is_valid, ext, err_msg = validate_document_upload(file)
    if not is_valid:
        return jsonify({'success': False, 'error': err_msg}), 400

    cleaned = secure_filename(file.filename or '')
    display_name = cleaned if (cleaned and '.' in cleaned) else f'lampiran.{ext}'
    unique_name = f'{uuid.uuid4().hex}.{ext}'
    upload_dir = os.path.join(current_app.static_folder, 'dokumen_file')
    os.makedirs(upload_dir, exist_ok=True)
    target_path = os.path.join(upload_dir, unique_name)

    try:
        file.save(target_path)
    except Exception as e:
        return safe_error_response('Gagal menyimpan file lampiran.', 500, exc=e)

    rel_path = f'dokumen_file/{unique_name}'
    no_surat = (request.form.get('no_surat') or '').strip()
    if no_surat:
        sprin = Sprin.query.filter_by(no_sprin=no_surat).first()
        if sprin:
            sprin.lampiran_path = rel_path
            KetidakhadiranDinas.query.filter_by(sprin_id=sprin.id).update({'lampiran_path': rel_path})
            db.session.commit()

    return jsonify({
        'success': True,
        'message': 'File lampiran berhasil diupload.',
        'data': {
            'filename': display_name,
            'stored_name': unique_name,
            'path': rel_path,
            'url': url_for('static', filename=rel_path),
        },
    })


# ==============================================================================
# UPDATE PENDUKUNG
# ==============================================================================

def kepegawaian_update_pendukung():
    return render_template('pages/dashboard_1/Kepegawaian Update Pendukung.html')


def api_update_pendukung_search():
    """API: Cari data pelanggaran absensi (TLM, PSW, Sakit, Alpa) untuk Update Pendukung."""
    try:
        periode = request.args.get('periode', '').strip()
        filter_field = request.args.get('filter_field', '').strip()
        filter_value = request.args.get('filter_value', '').strip()
        tingkatan = request.args.get('tingkatan', '').strip()

        if not periode or len(periode) < 7:
            return jsonify({'success': False, 'error': 'Periode tidak boleh kosong'})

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
        formatted = []
        for row in all_results:
            formatted.append({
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
            })

        formatted.sort(key=lambda x: (str(x['tgl_kerja'] or ''), x['urutan'], x['nama'] or ''))

        data = [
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
        return jsonify({'success': True, 'data': data, 'total': len(data)})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e, extra={'data': []})


def api_update_pendukung_save():
    """API: Simpan Update Pendukung."""
    try:
        data = request.get_json() or {}
        items = data.get('items', [])
        if not items:
            return jsonify({'success': False, 'error': 'Tidak ada data untuk disimpan'})

        saved_count = 0
        for item in items:
            tgl_kerja = _safe_date(item.get('tgl_kerja'))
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

            now = datetime.now()
            actor = _actor()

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

        db.session.commit()
        return jsonify({'success': True, 'message': f'{saved_count} data berhasil diupdate'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_update_pendukung_get_tingkatan():
    """API: Get list Tingkatan dari AturanPotongan."""
    try:
        rows = db.session.query(AturanPotongan.tingkat).distinct().order_by(AturanPotongan.tingkat).all()
        return jsonify({'success': True, 'data': [r[0] for r in rows if r[0]]})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e, extra={'data': []})


def api_update_pendukung_get_filter_fields():
    fields = [
        {'field_id': 'NIP', 'field_name': 'NIP'},
        {'field_id': 'Nama', 'field_name': 'Nama Pegawai'},
    ]
    return jsonify({'success': True, 'data': fields})
