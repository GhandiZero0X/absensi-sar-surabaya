"""Controller Kepegawaian Dashboard 1 (HTTP adapter ke kepegawaian_service & absensi_service)."""

import os
import secrets
import uuid
from types import SimpleNamespace

from flask import current_app, jsonify, render_template, request, url_for
from sqlalchemy.orm import joinedload
from werkzeug.security import generate_password_hash
from werkzeug.utils import secure_filename

from app import db
from app.models.absensi import Absensi, KetidakhadiranDinas, Sprin
from app.models.auth import Role, User, UserRole
from app.models.master_absensi import AturanPotongan, Kalender
from app.models.organisasi import (
    Jabatan,
    MasterGolongan,
    MasterTunkinClass,
    Pegawai,
    RiwayatKepegawaian,
    UnitKerja,
)
from app.services.absensi_service import (
    save_update_pendukung,
    search_update_pendukung,
    sync_cuti_to_absensi,
)
from app.services.datetime_service import safe_date, safe_int
from app.services.kepegawaian_service import (
    get_closing_date,
    pegawai_to_form_dict,
    resolve_jenis_kelamin,
    resolve_status_kepegawaian,
    search_cuti,
    search_dinas_luar,
    search_mutasi,
    search_pegawai,
    upsert_dinas_peserta,
    upsert_sprin,
)
from app.utils.security import get_current_actor, safe_error_response, validate_document_upload


def _actor():
    return get_current_actor()


# ==============================================================================
# CARI DATA PEGAWAI
# ==============================================================================

def kepegawaian_cari_data_pegawai():
    return render_template('pages/dashboard_1/Kepegawaian Cari Data Pegawai.html')


def api_pegawai_cari():
    try:
        data = search_pegawai(request.args)
        return jsonify({'success': True, 'data': data, 'total': len(data)})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e, extra={'data': []})


def api_pegawai_get_filter_fields():
    return jsonify({
        'success': True,
        'data': [
            {'field_id': 'NIP', 'field_name': 'NIP'},
            {'field_id': 'Nama Peg', 'field_name': 'Nama Peg'},
            {'field_id': 'Gol', 'field_name': 'Gol'},
            {'field_id': 'Jabatan', 'field_name': 'Jabatan'},
            {'field_id': 'Unit Kerja', 'field_name': 'Unit Kerja'},
            {'field_id': 'Jenis Kelamin', 'field_name': 'Jenis Kelamin'},
        ],
    })


# ==============================================================================
# CARI DINAS LUAR
# ==============================================================================

def kepegawaian_cari_dinas_luar_umum():
    return render_template('pages/dashboard_1/Kepegawaian Cari Dinas Luar Umum.html')


def api_dinas_luar_cari():
    try:
        data = search_dinas_luar(request.args)
        return jsonify({'success': True, 'data': data, 'total': len(data)})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e, extra={'data': []})


def api_dinas_luar_get_filter_fields():
    return jsonify({
        'success': True,
        'data': [
            {'field_id': 'KeteranganDinasLuar', 'field_name': 'Keterangan'},
            {'field_id': 'PenempatanDinasLuar', 'field_name': 'Penempatan'},
            {'field_id': 'NoSurat', 'field_name': 'No. Surat'},
            {'field_id': 'NamaFile', 'field_name': 'Nama File (Y/N)'},
        ],
    })


# ==============================================================================
# DATA PEGAWAI CRUD
# ==============================================================================

def kepegawaian_data_pegawai():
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
    try:
        nip = request.args.get('nip', '').strip()
        if not nip:
            return jsonify({'error': 'NIP tidak boleh kosong'})
        pegawai = Pegawai.query.filter_by(nip=nip).first()
        if not pegawai:
            return jsonify({'error': 'Pegawai tidak ditemukan'})
        return jsonify({'success': True, 'data': pegawai_to_form_dict(pegawai)})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_pegawai_save():
    try:
        data = request.get_json() or {}
        nip = (data.get('nip') or '').strip()
        nama = (data.get('nama') or '').strip()
        tgl_masuk = safe_date(data.get('tgl_masuk'))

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
        unit_id = safe_int(data.get('unit_kerja_id'), default_unit.id if default_unit else 1)

        pegawai.nama = nama
        pegawai.unit_kerja_id = unit_id
        pegawai.jabatan_id = safe_int(data.get('jabatan_id'))
        pegawai.golongan_id = safe_int(data.get('gol_id'))
        pegawai.eselon = (data.get('eselon') or '').strip() or None
        pegawai.class_level = safe_int(data.get('class_id'))
        pegawai.alamat = (data.get('alamat') or '').strip() or None
        pegawai.jenis_kelamin = resolve_jenis_kelamin(data.get('jenis_kel'))
        pegawai.tgl_lahir = safe_date(data.get('tgl_lahir'))
        pegawai.kelurahan = (data.get('kelurahan') or '').strip() or None
        pegawai.kecamatan = (data.get('kecamatan') or '').strip() or None
        pegawai.kota = (data.get('kota') or '').strip() or None
        pegawai.no_telp = (data.get('no_telp') or '').strip() or None
        pegawai.email = (data.get('email') or data.get('mail') or '').strip() or None
        pegawai.tgl_masuk = tgl_masuk
        pegawai.tmt_pangkat = safe_date(data.get('tmt_pangkat'))
        pegawai.tmt_cpns = safe_date(data.get('tmt_cpns'))
        pegawai.tmt_pns = safe_date(data.get('tmt_pns'))
        pegawai.tmt_class = safe_date(data.get('tmt_class'))
        pegawai.tmt_jabatan = safe_date(data.get('tmt_jabatan'))
        pegawai.gol_recruit = (data.get('gol_recruit') or '').strip() or None
        pegawai.status_kepegawaian = resolve_status_kepegawaian(data.get('status_peg'))
        is_keluar = str(data.get('is_keluar', 'N')).upper() == 'Y'
        pegawai.is_keluar = is_keluar
        pegawai.status_aktif_pegawai = not is_keluar
        pegawai.tgl_keluar = safe_date(data.get('tgl_keluar')) if is_keluar else None
        pegawai.alasan_keluar = (data.get('alasan_keluar') or '').strip() if is_keluar else None
        pegawai.updated_by = _actor()
        db.session.flush()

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
# DINAS LUAR OPERASI, PELATIHAN & UMUM
# ==============================================================================

def _get_dinas_luar_detail(sub_jenis, include_tipe=False, include_status_name=False):
    no_surat = request.args.get('no_surat', '').strip()
    if not no_surat:
        return None, 'No Surat tidak boleh kosong'

    rows = (
        db.session.query(KetidakhadiranDinas, Pegawai, Sprin)
        .join(Pegawai, KetidakhadiranDinas.pegawai_id == Pegawai.id)
        .outerjoin(Sprin, KetidakhadiranDinas.sprin_id == Sprin.id)
        .filter(
            KetidakhadiranDinas.no_surat == no_surat,
            KetidakhadiranDinas.kategori == 'DinasLuar',
            KetidakhadiranDinas.sub_jenis == sub_jenis,
        )
        .order_by(Pegawai.nama.asc())
        .all()
    )
    if not rows:
        return None, 'Data tidak ditemukan'

    first_kd, _, first_sprin = rows[0]
    header = {
        'guid_sprin': str(first_kd.sprin_id or ''),
        'no_surat': first_kd.no_surat,
        'tgl_awal_surat': first_sprin.tgl_awal.strftime('%Y-%m-%d') if first_sprin and first_sprin.tgl_awal else (first_kd.tgl_awal.strftime('%Y-%m-%d') if first_kd.tgl_awal else ''),
        'tgl_akhir_surat': first_sprin.tgl_akhir.strftime('%Y-%m-%d') if first_sprin and first_sprin.tgl_akhir else (first_kd.tgl_akhir.strftime('%Y-%m-%d') if first_kd.tgl_akhir else ''),
        'keterangan': first_kd.keterangan or '',
        'penempatan': first_kd.penempatan or '',
        'status_um': '1' if first_kd.status_uang_makan else '0',
        'nama_file': first_kd.lampiran_path or '-',
    }
    if include_tipe:
        header['tipe'] = first_sprin.klasifikasi_kode if first_sprin and first_sprin.klasifikasi_kode else '1'

    peserta = []
    for kd, peg, _ in rows:
        st = '1' if kd.status_uang_makan else '0'
        item = {
            'transaksi_id': str(kd.id),
            'nip': peg.nip,
            'nama': peg.nama,
            'tgl_awal': kd.tgl_awal.strftime('%Y-%m-%d') if kd.tgl_awal else '',
            'tgl_akhir': kd.tgl_akhir.strftime('%Y-%m-%d') if kd.tgl_akhir else '',
            'status_um': st,
        }
        if include_status_name:
            item['status_um_name'] = 'Terpotong' if st == '1' else 'Tdk Terpotong'
        peserta.append(item)

    return {'header': header, 'peserta': peserta}, None


def kepegawaian_dinas_luar_operasi():
    return render_template('pages/dashboard_1/Kepegawaian Dinas Luar Operasi.html')


def api_dinas_luar_operasi_save():
    try:
        data = request.get_json() or {}
        no_surat = (data.get('no_surat') or '').strip()
        tgl_awal_surat = safe_date(data.get('tgl_awal_surat'))
        tgl_akhir_surat = safe_date(data.get('tgl_akhir_surat'))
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

        actor = _actor()
        sprin = upsert_sprin(
            no_surat=no_surat, tipe_sprin='OPR',
            tgl_awal=tgl_awal_surat, tgl_akhir=tgl_akhir_surat,
            perihal=keterangan, penempatan=penempatan, actor=actor,
            status_um_bool=(status_um != '0'),
            klasifikasi_kode='1' if jenis_operasi else '0',
            lampiran_path=nama_file, sprin_id_existing=guid_sprin_existing,
        )

        if save_header_only:
            db.session.commit()
            return jsonify({'success': True, 'message': 'Header berhasil disimpan', 'guid_sprin': str(sprin.id)})

        if not peserta_list:
            return jsonify({'success': False, 'error': 'Peserta tidak boleh kosong'})

        if is_update:
            KetidakhadiranDinas.query.filter_by(sprin_id=sprin.id, kategori='DinasLuar', sub_jenis='OP').delete()
            db.session.flush()

        saved_count = upsert_dinas_peserta(sprin, 'OP', peserta_list, actor, lampiran_path=nama_file)
        db.session.commit()
        return jsonify({'success': True, 'message': f'{saved_count} peserta berhasil disimpan', 'guid_sprin': str(sprin.id)})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_dinas_luar_operasi_save_peserta():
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

        saved_count = upsert_dinas_peserta(sprin, 'OP', peserta_list, _actor(), lampiran_path=nama_file)
        db.session.commit()
        return jsonify({'success': True, 'message': f'{saved_count} peserta berhasil disimpan'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_dinas_luar_operasi_get():
    try:
        res, err = _get_dinas_luar_detail('OP', include_tipe=True, include_status_name=True)
        if err:
            return jsonify({'success': False, 'error': err})
        return jsonify({'success': True, 'data': res})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_dinas_luar_operasi_delete():
    try:
        data = request.get_json() or {}
        guid_sprin = data.get('guid_sprin', '')
        transaksi_id = data.get('transaksi_id', '')
        if not guid_sprin and not transaksi_id:
            return jsonify({'success': False, 'error': 'Parameter tidak lengkap'})

        closing_date = get_closing_date()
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


def kepegawaian_dinas_luar_pelatihan():
    return render_template('pages/dashboard_1/Kepegawaian Dinas Luar Pelatihan.html')


def api_dinas_luar_pelatihan_save_peserta():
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

        saved_count = upsert_dinas_peserta(sprin, 'PL', peserta_list, _actor(), lampiran_path=nama_file)
        db.session.commit()
        return jsonify({'success': True, 'message': f'{saved_count} peserta berhasil disimpan'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_dinas_luar_pelatihan_get():
    try:
        res, err = _get_dinas_luar_detail('PL')
        if err:
            return jsonify({'success': False, 'error': err})
        return jsonify({'success': True, 'data': res})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_dinas_luar_pelatihan_delete():
    return api_dinas_luar_operasi_delete()


def kepegawaian_dinas_luar_umum():
    return render_template('pages/dashboard_1/Kepegawaian Dinas Luar Umum.html')


def api_dinas_luar_search_pegawai():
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
    try:
        data = request.get_json() or {}
        no_surat = (data.get('no_surat') or '').strip()
        tgl_awal = safe_date(data.get('tgl_awal_surat'))
        tgl_akhir = safe_date(data.get('tgl_akhir_surat'))
        keterangan = data.get('keterangan', '')
        penempatan = data.get('penempatan', '')
        type_sprin_id = (data.get('type_sprin_id') or 'DL').strip()
        if not no_surat:
            return jsonify({'error': 'No. Surat tidak boleh kosong'})

        sprin = upsert_sprin(
            no_surat=no_surat,
            tipe_sprin=type_sprin_id if type_sprin_id in ('DL', 'OPR', 'POT') else 'DL',
            tgl_awal=tgl_awal, tgl_akhir=tgl_akhir,
            perihal=keterangan, penempatan=penempatan, actor=_actor(),
        )
        db.session.commit()
        return jsonify({'success': True, 'guid_sprin': str(sprin.id), 'message': 'Header berhasil disimpan'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_dinas_luar_save_peserta():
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

        saved_count = upsert_dinas_peserta(sprin, 'DL', peserta_list, _actor())
        db.session.commit()
        return jsonify({'success': True, 'message': f'{saved_count} peserta berhasil disimpan'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_dinas_luar_save():
    try:
        data = request.get_json() or {}
        no_surat = (data.get('no_surat') or '').strip()
        tgl_awal_surat = safe_date(data.get('tgl_awal_surat'))
        tgl_akhir_surat = safe_date(data.get('tgl_akhir_surat'))
        keterangan = data.get('keterangan', '')
        penempatan = data.get('penempatan', '')
        status_um = str(data.get('status_um', '0'))
        peserta_list = data.get('peserta', [])
        if not no_surat:
            return jsonify({'error': 'No. Surat tidak boleh kosong'})
        if not peserta_list:
            return jsonify({'error': 'Peserta tidak boleh kosong'})

        actor = _actor()
        sprin = upsert_sprin(
            no_surat=no_surat, tipe_sprin='DL',
            tgl_awal=tgl_awal_surat, tgl_akhir=tgl_akhir_surat,
            perihal=keterangan, penempatan=penempatan, actor=actor,
            status_um_bool=(status_um != '0'),
        )
        saved_count = upsert_dinas_peserta(sprin, 'DL', peserta_list, actor)
        db.session.commit()
        return jsonify({'success': True, 'message': f'{saved_count} peserta berhasil disimpan', 'guid_sprin': str(sprin.id)})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_dinas_luar_get():
    try:
        res, err = _get_dinas_luar_detail('DL')
        if err:
            return jsonify({'error': err})
        return jsonify({'success': True, 'data': res})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_dinas_luar_delete():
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
    unit_kerja_list = UnitKerja.query.filter_by(is_aktif=True).order_by(UnitKerja.nama_unit.asc()).all()
    return render_template(
        'pages/dashboard_1/Kepegawaian Mutasi Penempatan Pegawai.html',
        unit_kerja_list=unit_kerja_list,
    )


def api_mutasi_save():
    try:
        data = request.get_json() or {}
        no_sk = (data.get('no_sk') or '').strip()
        tgl_mutasi = safe_date(data.get('tgl_mutasi'))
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
            if RiwayatKepegawaian.query.filter_by(no_sk=no_sk, jenis_riwayat='mutasi_unit').first():
                return jsonify({'success': False, 'error': 'No SK sudah ter-record di database'})

        unit = db.session.get(UnitKerja, int(unit_kerja_raw)) if str(unit_kerja_raw).isdigit() else None
        if not unit:
            unit = UnitKerja.query.filter(UnitKerja.nama_unit.ilike(str(unit_kerja_raw).strip())).first()
        if not unit:
            return jsonify({'success': False, 'error': 'Unit Kerja tujuan tidak valid'})

        RiwayatKepegawaian.query.filter_by(no_sk=no_sk, jenis_riwayat='mutasi_unit').delete()
        db.session.flush()

        actor = _actor()
        saved_count = 0
        for item in peserta_list:
            nip = (item.get('nip') or '').strip()
            if not nip:
                continue
            peg = Pegawai.query.filter_by(nip=nip).first()
            if not peg:
                continue

            peg.unit_kerja_id = unit.id
            peg.updated_by = actor
            db.session.add(RiwayatKepegawaian(
                pegawai_id=peg.id, jenis_riwayat='mutasi_unit', unit_kerja_id=unit.id,
                tgl_berlaku=tgl_mutasi, no_sk=no_sk, keterangan=keterangan, created_by=actor,
            ))
            saved_count += 1

        db.session.commit()
        return jsonify({'success': True, 'message': f'{saved_count} pegawai berhasil dimutasi', 'no_sk': no_sk})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_mutasi_get():
    try:
        no_sk = request.args.get('no_sk', '').strip()
        if not no_sk:
            return jsonify({'success': False, 'error': 'No SK tidak boleh kosong'})

        mutasi_list = (
            db.session.query(RiwayatKepegawaian, Pegawai)
            .join(Pegawai, RiwayatKepegawaian.pegawai_id == Pegawai.id)
            .filter(RiwayatKepegawaian.no_sk == no_sk, RiwayatKepegawaian.jenis_riwayat == 'mutasi_unit')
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
    try:
        data = request.get_json() or {}
        no_sk = (data.get('no_sk') or '').strip()
        if not no_sk:
            return jsonify({'success': False, 'error': 'No SK tidak boleh kosong'})
        deleted = RiwayatKepegawaian.query.filter_by(no_sk=no_sk, jenis_riwayat='mutasi_unit').delete()
        db.session.commit()
        return jsonify({'success': True, 'message': f'{deleted} data mutasi berhasil dihapus'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_mutasi_cari():
    try:
        data = search_mutasi(request.args)
        return jsonify({'success': True, 'data': data, 'total': len(data)})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e, extra={'data': []})


def api_mutasi_get_filter_fields():
    return jsonify({
        'success': True,
        'data': [
            {'field_id': 'NIP', 'field_name': 'NIP'},
            {'field_id': 'Nama', 'field_name': 'Nama Pegawai'},
            {'field_id': 'NoSK', 'field_name': 'No. SK'},
        ],
    })


# ==============================================================================
# PEGAWAI CUTI
# ==============================================================================

def kepegawaian_pegawai_cuti():
    return render_template('pages/dashboard_1/Kepegawaian Pegawai Cuti.html')


def api_cuti_save():
    try:
        data = request.get_json() or {}
        nip = (data.get('nip') or '').strip()
        tgl_awal = safe_date(data.get('tgl_awal'))
        tgl_akhir = safe_date(data.get('tgl_akhir'))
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

        expected_days = (tgl_akhir - tgl_awal).days + 1
        kalender_rows = Kalender.query.filter(Kalender.tgl_kerja >= tgl_awal, Kalender.tgl_kerja <= tgl_akhir).all()
        if len(kalender_rows) < expected_days:
            return jsonify({'success': False, 'error': 'Master Kalender ada yang belum tercreate sesuai range tanggal'})

        if transaksi_id_existing:
            if str(transaksi_id_existing).isdigit():
                old_kd = db.session.get(KetidakhadiranDinas, int(transaksi_id_existing))
                if old_kd:
                    Absensi.query.filter_by(ref_transaksi_id=f"CUTI_{old_kd.id}").delete()
                    db.session.delete(old_kd)
            else:
                Absensi.query.filter_by(ref_transaksi_id=str(transaksi_id_existing)).delete()
            db.session.flush()

        actor = _actor()
        new_kd = KetidakhadiranDinas(
            pegawai_id=peg.id, kategori='Cuti', sub_jenis=jenis_cuti,
            tgl_awal=tgl_awal, tgl_akhir=tgl_akhir, penempatan=jenis_cuti,
            keterangan=keterangan, no_surat='-', pendukung_valid=True,
            status_uang_makan=False, status_approval='approved', updated_by=actor,
        )
        db.session.add(new_kd)
        db.session.flush()

        sync_cuti_to_absensi(peg, new_kd.id, kalender_rows, jenis_cuti, keterangan, actor)
        db.session.commit()
        return jsonify({'success': True, 'message': 'Data Cuti berhasil disimpan', 'transaksi_id': str(new_kd.id)})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_cuti_get():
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
        return jsonify({
            'success': True,
            'data': {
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
            },
        })
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_cuti_delete():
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
    try:
        data = search_cuti(request.args)
        return jsonify({'success': True, 'data': data, 'total': len(data)})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e, extra={'data': []})


def api_cuti_get_jenis():
    try:
        potongan_list = AturanPotongan.query.filter_by(kategori='CUTI').order_by(AturanPotongan.tingkat.asc()).all()
        return jsonify({
            'success': True,
            'data': [{'tingkat': p.tingkat, 'nama': p.nama_potongan, 'persen': float(p.persen_pot)} for p in potongan_list],
        })
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e, extra={'data': []})


def api_cuti_get_filter_fields():
    return jsonify({
        'success': True,
        'data': [
            {'field_id': 'NIP', 'field_name': 'NIP'},
            {'field_id': 'Nama', 'field_name': 'Nama Pegawai'},
            {'field_id': 'KeteranganCuti', 'field_name': 'Keterangan Cuti'},
            {'field_id': 'JenisCuti', 'field_name': 'Jenis Cuti'},
        ],
    })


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
                    'id': kd.id, 'nip': peg.nip, 'nama': peg.nama,
                    'tgl_awal': kd.tgl_awal.isoformat() if kd.tgl_awal else '',
                    'tgl_akhir': kd.tgl_akhir.isoformat() if kd.tgl_akhir else '',
                    'pendukung_valid': bool(kd.pendukung_valid),
                    'pendukung_label': 'Surat Dokter' if kd.pendukung_valid else 'Tanpa Surat Dokter',
                    'keterangan': kd.keterangan or '', 'updated_by': kd.updated_by or '-',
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
        tgl_awal = safe_date(data.get('tgl_awal'))
        tgl_akhir = safe_date(data.get('tgl_akhir')) or tgl_awal
        pendukung_valid = str(data.get('pendukung', '')).strip().lower() in ('1', 'true', 'y', 'ya', 'ada', 'surat dokter')
        keterangan = (data.get('keterangan') or '').strip()

        if not nip or not tgl_awal:
            return jsonify({'success': False, 'error': 'Pegawai (NIP) dan Tanggal wajib diisi.'}), 400
        if tgl_akhir < tgl_awal:
            return jsonify({'success': False, 'error': 'Tanggal akhir tidak boleh sebelum tanggal awal.'}), 400

        peg = Pegawai.query.filter_by(nip=nip).first()
        if not peg:
            return jsonify({'success': False, 'error': 'Pegawai tidak ditemukan.'}), 404

        closing_date = get_closing_date()
        if closing_date and tgl_awal <= closing_date:
            return jsonify({'success': False, 'error': f'Tanggal sudah di-closing pada {closing_date}.'}), 400

        kd = KetidakhadiranDinas(
            pegawai_id=peg.id, kategori='Sakit', sub_jenis='S-1' if pendukung_valid else 'S-5',
            tgl_awal=tgl_awal, tgl_akhir=tgl_akhir,
            keterangan=keterangan or ('Sakit (Surat Dokter)' if pendukung_valid else 'Sakit Tanpa Surat Dokter'),
            pendukung_valid=pendukung_valid, updated_by=_actor(),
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
                    'id': kd.id, 'nip': peg.nip, 'nama': peg.nama, 'kategori': kd.kategori,
                    'tgl_awal': kd.tgl_awal.isoformat() if kd.tgl_awal else '',
                    'tgl_akhir': kd.tgl_akhir.isoformat() if kd.tgl_akhir else '',
                    'pendukung_valid': bool(kd.pendukung_valid),
                    'izin_label': 'Dengan Izin' if kd.kategori == 'Ijin' or kd.pendukung_valid else 'Tanpa Keterangan',
                    'keterangan': kd.keterangan or '', 'updated_by': kd.updated_by or '-',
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
        tgl_awal = safe_date(data.get('tgl_awal'))
        tgl_akhir = safe_date(data.get('tgl_akhir')) or tgl_awal
        dengan_izin = str(data.get('izin', '')).strip().lower() in ('1', 'true', 'y', 'ya', 'izin', 'ijin', 'dengan izin')
        keterangan = (data.get('keterangan') or '').strip()

        if not nip or not tgl_awal:
            return jsonify({'success': False, 'error': 'Pegawai (NIP) dan Tanggal wajib diisi.'}), 400
        if tgl_akhir < tgl_awal:
            return jsonify({'success': False, 'error': 'Tanggal akhir tidak boleh sebelum tanggal awal.'}), 400

        peg = Pegawai.query.filter_by(nip=nip).first()
        if not peg:
            return jsonify({'success': False, 'error': 'Pegawai tidak ditemukan.'}), 404

        closing_date = get_closing_date()
        if closing_date and tgl_awal <= closing_date:
            return jsonify({'success': False, 'error': f'Tanggal sudah di-closing pada {closing_date}.'}), 400

        kd = KetidakhadiranDinas(
            pegawai_id=peg.id, kategori='Ijin' if dengan_izin else 'Alpa',
            sub_jenis='I' if dengan_izin else 'TA', tgl_awal=tgl_awal, tgl_akhir=tgl_akhir,
            keterangan=keterangan or ('Tidak Hadir Dengan Izin' if dengan_izin else 'Tidak Hadir Tanpa Keterangan'),
            pendukung_valid=dengan_izin, updated_by=_actor(),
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
            KetidakhadiranDinas.id == int(rec_id), KetidakhadiranDinas.kategori.in_(['Ijin', 'Alpa']),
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
            'filename': display_name, 'stored_name': unique_name,
            'path': rel_path, 'url': url_for('static', filename=rel_path),
        },
    })


# ==============================================================================
# UPDATE PENDUKUNG
# ==============================================================================

def kepegawaian_update_pendukung():
    return render_template('pages/dashboard_1/Kepegawaian Update Pendukung.html')


def api_update_pendukung_search():
    try:
        periode = request.args.get('periode', '').strip()
        if not periode or len(periode) < 7:
            return jsonify({'success': False, 'error': 'Periode tidak boleh kosong'})
        data = search_update_pendukung(
            periode,
            request.args.get('filter_field', '').strip(),
            request.args.get('filter_value', '').strip(),
            request.args.get('tingkatan', '').strip(),
        )
        return jsonify({'success': True, 'data': data, 'total': len(data)})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e, extra={'data': []})


def api_update_pendukung_save():
    try:
        data = request.get_json() or {}
        items = data.get('items', [])
        if not items:
            return jsonify({'success': False, 'error': 'Tidak ada data untuk disimpan'})
        saved_count = save_update_pendukung(items, _actor())
        db.session.commit()
        return jsonify({'success': True, 'message': f'{saved_count} data berhasil diupdate'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e)


def api_update_pendukung_get_tingkatan():
    try:
        rows = db.session.query(AturanPotongan.tingkat).distinct().order_by(AturanPotongan.tingkat).all()
        return jsonify({'success': True, 'data': [r[0] for r in rows if r[0]]})
    except Exception as e:
        return safe_error_response('Gagal memproses permintaan.', 500, exc=e, extra={'data': []})


def api_update_pendukung_get_filter_fields():
    return jsonify({
        'success': True,
        'data': [
            {'field_id': 'NIP', 'field_name': 'NIP'},
            {'field_id': 'Nama', 'field_name': 'Nama Pegawai'},
        ],
    })
