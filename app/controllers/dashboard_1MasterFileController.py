"""Controller Master File Dashboard 1 (HTTP adapter ke master_file_service & export_service)."""

from datetime import date, datetime
import os
import secrets
import uuid

from flask import current_app, jsonify, render_template, request, session, url_for
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash
from werkzeug.utils import secure_filename

from app import db
from app.models.auth import Role, User, UserRole
from app.models.kinerja import MasterButirKegiatan
from app.models.master_absensi import AturanPotongan, JamKerjaShift, Kalender, MasterTunjangan
from app.models.organisasi import Jabatan, MasterTunkinClass, Pegawai, UnitKerja
from app.services.datetime_service import jakarta_now, jakarta_today
from app.services.export_service import create_simple_excel_response
from app.services.kepegawaian_service import get_active_unit_kerja_list
from app.services.master_file_service import (
    generate_kalender_tahun,
    query_jabatan,
    query_jam_finger,
    query_jam_kerja,
    query_pegawai_vip,
    query_potongan,
    query_tunjangan,
    query_tunkin_class,
    query_unit_kerja,
    query_user_account,
)
from app.utils.security import get_current_actor, safe_error_response, validate_image_upload

JENIS_TUNJANGAN_OPTIONS = ['U.Makan', 'U.Transport', 'U.Lembur', 'U.Siaga']
LEVEL_LABEL = {0: 'Admin', 1: 'Operator'}
LEVEL_VALUE = {'admin': 0, 'operator': 1}


def master_butir_kegiatan():
    jabs = Jabatan.query.filter(Jabatan.is_aktif.is_(True)).order_by(Jabatan.urut_jabatan.asc()).all()
    group_jabatan_list = [
        {'GROUP_JABATAN_ID': j.id, 'NAMA_GROUP_JABATAN': j.group_nama or j.nama_jabatan}
        for j in jabs
    ]
    return render_template(
        'pages/dashboard_1/Master File Butir Kegiatan.html',
        group_jabatan_list=group_jabatan_list,
    )


def get_joblist_list():
    jabatan_id = request.args.get('group_jabatan_id', type=int)
    if jabatan_id is None:
        return jsonify({'status': 'error', 'message': 'Group Jabatan wajib dipilih terlebih dahulu'}), 400
    if db.session.get(Jabatan, jabatan_id) is None:
        return jsonify({'status': 'error', 'message': 'Group Jabatan tidak ditemukan'}), 404

    rows = (
        MasterButirKegiatan.query.filter_by(jabatan_id=jabatan_id)
        .order_by(MasterButirKegiatan.kode_item.asc())
        .all()
    )
    data = [{'no': idx + 1, 'item_id': row.kode_item, 'deskripsi': row.deskripsi or '-'} for idx, row in enumerate(rows)]
    return jsonify({'status': 'success', 'data': data})


def save_joblist():
    payload = request.get_json(silent=True) or {}
    jabatan_id_raw = payload.get('group_jabatan_id')
    item_id = (payload.get('item_id') or '').strip()
    deskripsi = (payload.get('deskripsi') or '').strip()

    if jabatan_id_raw in (None, '') or not item_id or not deskripsi:
        return jsonify({'status': 'error', 'message': 'Group Jabatan, ID Kegiatan, dan Deskripsi wajib diisi'}), 400

    try:
        jabatan_id = int(jabatan_id_raw)
    except (TypeError, ValueError):
        return jsonify({'status': 'error', 'message': 'Group Jabatan ID harus berupa angka'}), 400

    if db.session.get(Jabatan, jabatan_id) is None:
        return jsonify({'status': 'error', 'message': 'Group Jabatan tidak ditemukan'}), 400

    if MasterButirKegiatan.query.filter_by(jabatan_id=jabatan_id, kode_item=item_id).first():
        return jsonify({'status': 'error', 'message': f'ID Kegiatan "{item_id}" sudah terdaftar'}), 409

    row = MasterButirKegiatan(jabatan_id=jabatan_id, kode_item=item_id, deskripsi=deskripsi, unsur='Utama')
    try:
        db.session.add(row)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({'status': 'error', 'message': 'Gagal menyimpan: data tidak valid'}), 400

    return jsonify({
        'status': 'success',
        'message': 'Item kegiatan berhasil disimpan',
        'data': {'id': row.id, 'item_id': row.kode_item, 'deskripsi': row.deskripsi},
    })


def master_jabatan():
    jabs = Jabatan.query.order_by(Jabatan.urut_jabatan.asc()).all()
    group_jabatan_list = [{'GROUP_JABATAN_ID': j.id, 'NAMA_GROUP_JABATAN': j.group_nama or j.nama_jabatan} for j in jabs]
    sub_group_jabatan_list = [{'SUB_GROUP_JABATAN_ID': j.id, 'NAMA_SUB_GROUP_JABATAN': j.sub_group_nama or j.nama_jabatan} for j in jabs]
    return render_template(
        'pages/dashboard_1/Master File Master Jabatan.html',
        group_jabatan_list=group_jabatan_list,
        sub_group_jabatan_list=sub_group_jabatan_list,
    )


def save_jabatan():
    payload = request.get_json(silent=True) or {}
    group_jab_raw = payload.get('group_jabatan_id')
    sub_group_raw = payload.get('sub_group_jabatan_id')
    jabatan_id_raw = payload.get('jabatan_id')
    nama_jabatan = (payload.get('nama_jabatan') or '').strip()
    parent_raw = payload.get('parent_jabatan_id')
    level_raw = payload.get('level_jabatan')
    type_jabatan = (payload.get('type_jabatan') or '').strip()
    is_aktif_raw = payload.get('is_aktif')

    if not nama_jabatan or jabatan_id_raw in (None, '') or level_raw in (None, '') or not type_jabatan or is_aktif_raw is None:
        return jsonify({'status': 'error', 'message': 'Semua field wajib harus diisi'}), 400
    if type_jabatan not in ('FT', 'FU', 'STRUKTURAL'):
        return jsonify({'status': 'error', 'message': 'Type harus "FT", "FU", atau "STRUKTURAL"'}), 400

    kode_jab = str(jabatan_id_raw).strip()
    if Jabatan.query.filter_by(kode_jabatan=kode_jab).first():
        return jsonify({'status': 'error', 'message': f'Kode Jabatan {kode_jab} sudah terdaftar'}), 409

    try:
        level_jabatan = int(level_raw)
    except (TypeError, ValueError):
        return jsonify({'status': 'error', 'message': 'Level Jabatan harus berupa angka bulat'}), 400

    parent_id = None
    if parent_raw not in (None, '', 0, '0') and str(parent_raw).isdigit():
        p_obj = Jabatan.query.filter((Jabatan.id == int(parent_raw)) | (Jabatan.kode_jabatan == str(parent_raw))).first()
        if p_obj:
            parent_id = p_obj.id

    grp_ref = db.session.get(Jabatan, int(group_jab_raw)) if str(group_jab_raw).isdigit() else None
    sub_ref = db.session.get(Jabatan, int(sub_group_raw)) if str(sub_group_raw).isdigit() else None

    jabatan = Jabatan(
        kode_jabatan=kode_jab,
        parent_id=parent_id,
        group_nama=grp_ref.group_nama if grp_ref else nama_jabatan,
        sub_group_nama=sub_ref.sub_group_nama if sub_ref else nama_jabatan,
        nama_jabatan=nama_jabatan,
        tipe_jabatan=type_jabatan,
        urut_jabatan=level_jabatan,
        is_aktif=bool(is_aktif_raw),
    )
    try:
        db.session.add(jabatan)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({'status': 'error', 'message': 'Gagal menyimpan data jabatan'}), 400

    return jsonify({'status': 'success', 'message': 'Data jabatan berhasil disimpan', 'data': jabatan.to_dict()})


def master_jam_finger():
    return render_template('pages/dashboard_1/Master File Master Jam Finger.html')


def save_jam_finger():
    payload = request.get_json(silent=True) or {}
    shift_raw = (payload.get('shift') or '').strip()
    tgl_mulai_raw = (payload.get('tgl_mulai') or '').strip()
    jam_in_start_raw = (payload.get('jam_in_start') or '').strip()
    jam_in_end_raw = (payload.get('jam_in_end') or '').strip()
    jam_out_start_raw = (payload.get('jam_out_start') or '').strip()
    jam_out_end_raw = (payload.get('jam_out_end') or '').strip()

    if not all([shift_raw, tgl_mulai_raw, jam_in_start_raw, jam_in_end_raw, jam_out_start_raw, jam_out_end_raw]):
        return jsonify({'status': 'error', 'message': 'Semua field wajib diisi'}), 400

    try:
        tgl_mulai = datetime.strptime(tgl_mulai_raw, '%Y-%m-%d').date()
        si_s = datetime.strptime(jam_in_start_raw, '%H:%M').time()
        si_e = datetime.strptime(jam_in_end_raw, '%H:%M').time()
        so_s = datetime.strptime(jam_out_start_raw, '%H:%M').time()
        so_e = datetime.strptime(jam_out_end_raw, '%H:%M').time()
    except ValueError:
        return jsonify({'status': 'error', 'message': 'Format tanggal/jam tidak valid'}), 400

    row = JamKerjaShift(
        kode_shift=shift_raw,
        nama_shift=f'Jam Finger Shift {shift_raw}',
        jenis_jadwal='reguler',
        jam_masuk=si_e,
        jam_pulang=so_s,
        lintas_hari=(so_s < si_e),
        scan_in_start=si_s,
        scan_in_end=si_e,
        scan_out_start=so_s,
        scan_out_end=so_e,
        tgl_mulai_berlaku=tgl_mulai,
        agenda='Window Jam Finger',
        is_aktif=True,
        updated_by=get_current_actor(),
    )
    try:
        db.session.add(row)
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal menyimpan jam finger.', 500, exc=e, key='message')

    return jsonify({'status': 'success', 'message': 'Data jam finger berhasil disimpan', 'data': row.to_dict()})


def master_jam_kerja():
    return render_template('pages/dashboard_1/Master File Master Jam Kerja.html')


def save_jam_kerja():
    payload = request.get_json(silent=True) or {}
    shift_raw = (payload.get('shift') or '').strip()
    penggantian_tlm1_raw = payload.get('penggantian_tlm1')
    tgl_mulai_raw = (payload.get('tgl_mulai') or '').strip()
    hari_kerja_raw = (payload.get('hari_kerja') or '').strip()
    jam_masuk_raw = (payload.get('jam_masuk') or '').strip()
    jam_pulang_raw = (payload.get('jam_pulang') or '').strip()

    if not all([shift_raw, tgl_mulai_raw, hari_kerja_raw, jam_masuk_raw, jam_pulang_raw]) or penggantian_tlm1_raw is None:
        return jsonify({'status': 'error', 'message': 'Semua field wajib harus diisi'}), 400

    agenda = {'1': 'Senin-Kamis', '2': "Jum'at"}.get(hari_kerja_raw)
    if agenda is None:
        return jsonify({'status': 'error', 'message': 'Hari Kerja tidak valid'}), 400

    try:
        tgl_mulai = datetime.strptime(tgl_mulai_raw, '%Y-%m-%d').date()
        jam_masuk = datetime.strptime(jam_masuk_raw, '%H:%M').time()
        jam_pulang = datetime.strptime(jam_pulang_raw, '%H:%M').time()
    except ValueError:
        return jsonify({'status': 'error', 'message': 'Format tanggal/jam tidak valid'}), 400

    jam_kerja = JamKerjaShift(
        kode_shift=shift_raw,
        nama_shift=f'Shift {shift_raw} ({agenda})',
        jenis_jadwal='reguler',
        jam_masuk=jam_masuk,
        jam_pulang=jam_pulang,
        lintas_hari=(jam_pulang < jam_masuk),
        penggantian_tlm1=bool(penggantian_tlm1_raw),
        tgl_mulai_berlaku=tgl_mulai,
        agenda=agenda,
        is_aktif=True,
        updated_by=get_current_actor(),
    )
    try:
        db.session.add(jam_kerja)
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal menyimpan jam kerja.', 500, exc=e, key='message')

    return jsonify({'status': 'success', 'message': 'Data jam kerja berhasil disimpan', 'data': jam_kerja.to_dict()})


def master_kalender():
    return render_template('pages/dashboard_1/Master File Master Kalender.html')


def create_kalender_tahun():
    payload = request.get_json(silent=True) or {}
    tahun_raw = payload.get('tahun')
    if not tahun_raw or not str(tahun_raw).isdigit():
        return jsonify({'status': 'error', 'message': 'Tahun wajib diisi dan berupa angka'}), 400
    tahun = int(tahun_raw)
    if tahun < 1900 or tahun > 2200:
        return jsonify({'status': 'error', 'message': 'Tahun tidak valid'}), 400

    inserted, updated = generate_kalender_tahun(tahun, get_current_actor())
    db.session.commit()
    return jsonify({
        'status': 'success',
        'tahun': tahun,
        'inserted': inserted,
        'updated': updated,
        'holiday_source_available': bool(current_app.config.get('GOOGLE_CALENDAR_API_KEY')),
    })


def get_kalender_list():
    tahun = request.args.get('tahun', type=int)
    if not tahun:
        return jsonify({'status': 'error', 'message': 'Parameter tahun wajib diisi'}), 400

    rows = (
        Kalender.query.filter(Kalender.tgl_kerja.between(date(tahun, 1, 1), date(tahun, 12, 31)))
        .order_by(Kalender.tgl_kerja.asc())
        .all()
    )
    data = [
        {
            'no': idx + 1,
            'tanggal': row.tgl_kerja.strftime('%d-%m-%Y'),
            'is_libur': 'Y' if row.is_libur else 'N',
            'ket': row.keterangan or '-',
            'updated': row.updated_at.strftime('%d-%m-%Y %H:%M') if row.updated_at else '-',
        }
        for idx, row in enumerate(rows)
    ]
    return jsonify({'status': 'success', 'data': data})


def master_pegawai_vip():
    return render_template(
        'pages/dashboard_1/Master File Master Pegawai VIP.html',
        unit_kerja_list=get_active_unit_kerja_list(),
    )


def get_pegawai_vip_list():
    pegawai_list = query_pegawai_vip(
        request.args.get('unit_kerja_id', type=int),
        request.args.get('field1'),
        request.args.get('keyword1', '').strip(),
        request.args.get('field2'),
        request.args.get('keyword2', '').strip(),
    )
    data = [
        {
            'no': idx + 1,
            'nip': p.nip,
            'nama': p.nama,
            'jabatan': p.jabatan_ref.nama_jabatan if p.jabatan_ref else '-',
            'is_vip': bool(p.is_vip),
        }
        for idx, p in enumerate(pegawai_list)
    ]
    return jsonify({'status': 'success', 'data': data})


def toggle_pegawai_vip():
    payload = request.get_json(silent=True) or {}
    nip = payload.get('nip')
    is_vip = payload.get('is_vip')
    if not nip or is_vip is None:
        return jsonify({'status': 'error', 'message': 'nip dan is_vip wajib diisi'}), 400

    pegawai = Pegawai.query.filter_by(nip=nip).first()
    if pegawai is None:
        return jsonify({'status': 'error', 'message': 'Pegawai tidak ditemukan'}), 404

    pegawai.is_vip = bool(is_vip)
    pegawai.updated_by = get_current_actor()
    db.session.commit()
    return jsonify({'status': 'success', 'nip': pegawai.nip, 'is_vip': bool(pegawai.is_vip)})


def master_potongan():
    return render_template('pages/dashboard_1/Master File Master Potongan.html')


def save_potongan():
    payload = request.get_json(silent=True) or {}
    kategori = (payload.get('kategori') or '').strip().upper()
    tingkat = (payload.get('tingkat') or '').strip()
    diskripsi = (payload.get('diskripsi') or '').strip()
    persen_pot_raw = payload.get('persen_pot')
    is_pendukung_raw = payload.get('is_pendukung')
    tgl_mulai_raw = (payload.get('tgl_mulai') or '').strip()
    range_awal_raw = payload.get('range_awal')
    range_akhir_raw = payload.get('range_akhir')

    if not kategori or not diskripsi or is_pendukung_raw is None:
        return jsonify({'status': 'error', 'message': 'Kategori, Diskripsi, dan Bukti Pendukung wajib diisi'}), 400

    valid_kat = {'TLM', 'PSW', 'SAKIT', 'IJIN', 'CUTI', 'DINASLUAR', 'HUKUMAN'}
    if kategori not in valid_kat:
        return jsonify({'status': 'error', 'message': f'Kategori harus salah satu dari: {", ".join(sorted(valid_kat))}'}), 400

    try:
        persen_pot = float(persen_pot_raw) if persen_pot_raw not in (None, '') else 0.0
        range_awal = int(float(range_awal_raw)) if range_awal_raw not in (None, '') else 0
        range_akhir = int(float(range_akhir_raw)) if range_akhir_raw not in (None, '') else 0
        tgl_mulai = datetime.strptime(tgl_mulai_raw, '%Y-%m-%d').date() if tgl_mulai_raw else jakarta_today()
    except (TypeError, ValueError):
        return jsonify({'status': 'error', 'message': 'Format angka/tanggal tidak valid'}), 400

    potongan = AturanPotongan(
        kategori=kategori,
        tingkat=tingkat or kategori,
        nama_potongan=diskripsi,
        persen_pot=persen_pot,
        butuh_pendukung=bool(is_pendukung_raw),
        tgl_mulai=tgl_mulai,
        range_awal=range_awal,
        range_akhir=range_akhir,
        updated_by=get_current_actor(),
    )
    db.session.add(potongan)
    db.session.commit()
    return jsonify({'status': 'success', 'message': 'Data potongan berhasil disimpan', 'data': potongan.to_dict()})


def get_potongan_list():
    try:
        pot_list = query_potongan(
            request.args.get('periode', '').strip(),
            request.args.get('field1'),
            request.args.get('keyword1', '').strip(),
            request.args.get('field2'),
            request.args.get('keyword2', '').strip(),
        )
    except ValueError:
        return jsonify({'status': 'error', 'message': 'Format filter tidak valid'}), 400

    data = [
        {
            'no': idx + 1,
            'kategori': row.kategori,
            'tingkat': row.tingkat,
            'deskripsi': row.nama_potongan,
            'persen_pot': float(row.persen_pot or 0),
            'range': f'{row.range_awal} s/d {row.range_akhir}',
            'tgl_mulai': row.tgl_mulai.strftime('%d-%m-%Y') if row.tgl_mulai else '-',
            'updated': row.updated_at.strftime('%d-%m-%Y %H:%M') if row.updated_at else '-',
        }
        for idx, row in enumerate(pot_list)
    ]
    return jsonify({'status': 'success', 'data': data})


def master_trt():
    return render_template('pages/dashboard_1/Master File Master TRT.html')


def master_tunkin_class():
    class_list = MasterTunkinClass.query.order_by(MasterTunkinClass.class_level.asc()).all()
    return render_template('pages/dashboard_1/Master File Master Tunkin Class.html', class_list=class_list)


def get_tunkin_class_detail(class_id):
    row = (
        MasterTunkinClass.query.filter_by(class_level=class_id)
        .order_by(MasterTunkinClass.tgl_mulai.desc())
        .first()
    )
    if row is None:
        return jsonify({'status': 'error', 'message': 'Class tidak ditemukan'}), 404
    return jsonify({
        'status': 'success',
        'data': {
            'class_id': row.class_level,
            'tunjangan': float(row.nominal_tunjangan or 0),
            'tgl_mulai': row.tgl_mulai.strftime('%Y-%m-%d') if row.tgl_mulai else '',
            'dokreff': row.dok_referensi or '',
        },
    })


def save_tunkin_class():
    payload = request.get_json(silent=True) or {}
    class_id_raw = payload.get('class_id')
    tunjangan_raw = payload.get('tunjangan')
    tgl_mulai_raw = (payload.get('tgl_mulai') or '').strip()
    dokreff = (payload.get('dokreff') or '').strip()

    if class_id_raw in (None, '') or tunjangan_raw in (None, '') or not dokreff:
        return jsonify({'status': 'error', 'message': 'Class, Tunjangan, dan No Surat wajib diisi'}), 400

    try:
        class_level = int(class_id_raw)
        tunjangan = float(tunjangan_raw)
    except (TypeError, ValueError):
        return jsonify({'status': 'error', 'message': 'Class dan Tunjangan harus berupa angka'}), 400

    existing = (
        MasterTunkinClass.query.filter_by(class_level=class_level)
        .order_by(MasterTunkinClass.tgl_mulai.desc())
        .first()
    )
    if existing is None:
        return jsonify({'status': 'error', 'message': f'Class {class_level} tidak ditemukan'}), 404

    if tgl_mulai_raw:
        try:
            existing.tgl_mulai = datetime.strptime(tgl_mulai_raw, '%Y-%m-%d').date()
        except ValueError:
            return jsonify({'status': 'error', 'message': 'Format tanggal harus YYYY-MM-DD'}), 400

    existing.nominal_tunjangan = tunjangan
    existing.dok_referensi = dokreff
    existing.updated_by = get_current_actor()
    db.session.commit()
    return jsonify({'status': 'success', 'message': f'Data Tunkin/Class {class_level} berhasil diperbarui', 'data': existing.to_dict()})


def master_unit_kerja():
    return render_template('pages/dashboard_1/Master File Master Unit Kerja.html')


def save_unit_kerja():
    payload = request.get_json(silent=True) or {}
    unit_id_raw = payload.get('unit_kerja_id')
    nama_unit = (payload.get('nama_unit_kerja') or '').strip()
    urut_raw = payload.get('urut_report')
    tipe_raw = (payload.get('tipe') or '').strip()

    if unit_id_raw in (None, '') or not nama_unit or not tipe_raw:
        return jsonify({'status': 'error', 'message': 'Unit Kerja ID, Nama Unit Kerja, dan Tipe wajib diisi'}), 400
    if tipe_raw not in ('Pusat', 'Pos'):
        return jsonify({'status': 'error', 'message': 'Tipe harus "Pusat" atau "Pos"'}), 400

    kode_unit = str(unit_id_raw).strip()
    if UnitKerja.query.filter_by(kode_unit=kode_unit).first():
        return jsonify({'status': 'error', 'message': f'Unit Kerja kode {kode_unit} sudah terdaftar'}), 409

    urut_report = int(urut_raw) if str(urut_raw or '').isdigit() else 0
    is_pusat = tipe_raw == 'Pusat'
    unit = UnitKerja(
        kode_unit=kode_unit,
        nama_unit=nama_unit,
        kategori='kantor_pusat' if is_pusat else 'pos_sar',
        is_pusat=is_pusat,
        urut_report=urut_report,
        is_aktif=True,
    )
    db.session.add(unit)
    db.session.commit()
    return jsonify({'status': 'success', 'message': 'Data unit kerja berhasil disimpan', 'data': unit.to_dict()})


def master_user():
    return render_template('pages/dashboard_1/Master File Master User.html')


def get_user_account_detail():
    nip = request.args.get('nip', '').strip()
    if not nip:
        return jsonify({'status': 'error', 'message': 'NIP wajib diisi'}), 400

    pegawai = Pegawai.query.filter_by(nip=nip).first()
    if pegawai is None:
        return jsonify({'status': 'error', 'message': f'Pegawai dengan NIP {nip} tidak ditemukan'}), 404

    user = User.query.filter_by(pegawai_id=pegawai.id).first()
    min_level = min((ur.role.level for ur in user.user_roles if ur.role), default=1) if user else 1
    init_level = 0 if min_level == 0 or any(ur.role.kode_role == 'admin_kepegawaian' for ur in (user.user_roles if user else [])) else 1

    return jsonify({
        'status': 'success',
        'data': {
            'nip': pegawai.nip,
            'nama': pegawai.nama,
            'init_level': init_level,
            'level_label': LEVEL_LABEL.get(init_level, 'Operator'),
            'has_account': user is not None,
            'foto_url': url_for('static', filename=pegawai.foto_path) if pegawai.foto_path else None,
            'operator_forms': [],
        },
    })


def api_user_account_upload_foto():
    nip = (request.form.get('nip') or '').strip()
    if not nip:
        return jsonify({'status': 'error', 'message': 'NIP wajib dipilih terlebih dahulu.'}), 400

    pegawai = Pegawai.query.filter_by(nip=nip).first()
    if not pegawai:
        return jsonify({'status': 'error', 'message': 'Pegawai tidak ditemukan.'}), 404

    if 'file' not in request.files:
        return jsonify({'status': 'error', 'message': 'File foto wajib dipilih.'}), 400

    file = request.files['file']
    is_valid, ext, err_msg = validate_image_upload(file, {'jpg', 'jpeg', 'png', 'webp'})
    if not is_valid:
        return jsonify({'status': 'error', 'message': err_msg}), 400

    unique_name = f'{uuid.uuid4().hex}.{ext}'
    upload_dir = os.path.join(current_app.static_folder, 'dokumen_file', 'foto_user')
    os.makedirs(upload_dir, exist_ok=True)
    target_path = os.path.join(upload_dir, unique_name)

    try:
        file.save(target_path)
    except Exception as e:
        return safe_error_response('Gagal menyimpan foto profil.', 500, exc=e, key='message')

    rel_path = f'dokumen_file/foto_user/{unique_name}'
    pegawai.foto_path = rel_path
    pegawai.updated_by = get_current_actor()
    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': 'Foto profil berhasil diupload.',
        'data': {
            'filename': secure_filename(file.filename or '') or unique_name,
            'foto_path': rel_path,
            'foto_url': url_for('static', filename=rel_path),
        },
    })


def save_user_account():
    actor_roles = {str(r).strip().lower() for r in (session.get('roles') or [])}
    actor_nip = session.get('nip')
    is_superadmin = 'superadmin' in actor_roles
    if not (is_superadmin or 'admin_kepegawaian' in actor_roles):
        return jsonify({'status': 'error', 'message': 'Hanya Admin yang dapat mengubah level/hak akses.'}), 403

    payload = request.get_json(silent=True) or {}
    nip = (payload.get('nip') or '').strip()
    level_raw = (payload.get('level') or '').strip().lower()

    if not nip or level_raw not in LEVEL_VALUE:
        return jsonify({'status': 'error', 'message': 'NIP dan Level ("operator"/"admin") wajib valid'}), 400
    if actor_nip and nip == actor_nip:
        return jsonify({'status': 'error', 'message': 'Anda tidak diperbolehkan mengubah level atau hak akses akun sendiri.'}), 403

    pegawai = Pegawai.query.filter_by(nip=nip).first()
    if pegawai is None:
        return jsonify({'status': 'error', 'message': f'Pegawai dengan NIP {nip} tidak ditemukan'}), 404

    user = User.query.filter_by(pegawai_id=pegawai.id).first()
    if user and not is_superadmin:
        target_roles = {ur.role.kode_role for ur in user.user_roles if ur.role}
        if 'superadmin' in target_roles:
            return jsonify({'status': 'error', 'message': 'Anda tidak memiliki hak mengubah akun Superadmin.'}), 403

    target_role_code = 'admin_kepegawaian' if level_raw == 'admin' else 'pegawai'
    role = Role.query.filter_by(kode_role=target_role_code).first()
    if role is None:
        return jsonify({'status': 'error', 'message': 'Role master tidak ditemukan'}), 500

    created_new = False
    if user is None:
        created_new = True
        default_pw = os.getenv('DEFAULT_USER_PASSWORD') or secrets.token_urlsafe(12)
        user = User(
            pegawai_id=pegawai.id,
            username=pegawai.nip,
            password_hash=generate_password_hash(default_pw),
            is_active=True,
        )
        db.session.add(user)
        db.session.flush()

    UserRole.query.filter_by(user_id=user.id, modul='HRIS').delete()
    db.session.add(UserRole(user_id=user.id, role_id=role.id, modul='HRIS'))
    pegawai.updated_by = actor_nip
    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': f'Data akun {pegawai.nama} berhasil disimpan' + (' (akun baru dibuat).' if created_new else '.'),
        'data': user.to_dict(),
    })


def master_uang_makan():
    return render_template(
        'pages/dashboard_1/Master File Uang Makan.html',
        jenis_tunjangan_options=JENIS_TUNJANGAN_OPTIONS,
    )


def save_uang_makan():
    payload = request.get_json(silent=True) or {}
    jenis_tunjangan = (payload.get('jenis_tunjangan') or '').strip()
    tgl_mulai_raw = (payload.get('tgl_mulai') or '').strip()
    nominal_raw = payload.get('nominal')
    no_surat = (payload.get('no_surat') or '').strip()
    activity = (payload.get('activity') or '').strip() or 'Piket Siaga'
    hari_kerja_raw = payload.get('hari_kerja')
    shift = (payload.get('shift') or '').strip()
    fungsional = (payload.get('fungsional') or '').strip()

    current_nip = session.get('nip')
    if not current_nip:
        return jsonify({'status': 'error', 'message': 'Sesi login tidak valid'}), 401

    peg_pengisi = Pegawai.query.filter_by(nip=current_nip).first()
    if not jenis_tunjangan or not tgl_mulai_raw or nominal_raw in (None, '') or hari_kerja_raw in (None, ''):
        return jsonify({'status': 'error', 'message': 'Field wajib harus diisi'}), 400

    try:
        tgl_mulai = datetime.strptime(tgl_mulai_raw, '%Y-%m-%d').date()
        nominal = float(nominal_raw)
        hari_kerja = int(hari_kerja_raw)
    except (TypeError, ValueError):
        return jsonify({'status': 'error', 'message': 'Format tanggal/nominal/hari kerja tidak valid'}), 400

    tunjangan = MasterTunjangan(
        jenis_tunjangan=jenis_tunjangan,
        activity=activity,
        nominal=nominal,
        tgl_mulai=tgl_mulai,
        hari_kerja=hari_kerja,
        fungsional=fungsional or None,
        status_pegawai=peg_pengisi.status_kepegawaian if peg_pengisi else 'PNS',
        kode_shift=shift or None,
        unit_kerja_id=peg_pengisi.unit_kerja_id if peg_pengisi else None,
        dok_referensi=no_surat or None,
        updated_by=current_nip,
    )
    db.session.add(tunjangan)
    db.session.commit()
    return jsonify({'status': 'success', 'message': f'Data {jenis_tunjangan} berhasil disimpan', 'data': tunjangan.to_dict()})


# ==============================================================================
# CARI & EXPORT MASTER FILE
# ==============================================================================

def cari_master_jabatan():
    return render_template('pages/dashboard_1/Cari Master Jabatan.html')


def get_jabatan_list():
    rows = query_jabatan(
        request.args.get('field1'), request.args.get('keyword1', '').strip(),
        request.args.get('field2'), request.args.get('keyword2', '').strip(),
    )
    data = [
        {
            'no': idx + 1,
            'jabatan_id': row.kode_jabatan,
            'nama_jabatan': row.nama_jabatan,
            'butir_kegiatan': '-',
            'urut_jabatan': row.urut_jabatan,
            'is_aktif': 'Aktif' if row.is_aktif else 'Non Aktif',
            'updated': row.updated_at.strftime('%d-%m-%Y %H:%M') if row.updated_at else '-',
        }
        for idx, row in enumerate(rows)
    ]
    return jsonify({'status': 'success', 'data': data})


def export_jabatan_excel():
    rows = query_jabatan()
    table_rows = [
        [
            idx, row.kode_jabatan, row.nama_jabatan, row.tipe_jabatan, row.urut_jabatan,
            'Aktif' if row.is_aktif else 'Non Aktif',
            row.updated_at.strftime('%d-%m-%Y %H:%M') if row.updated_at else '-',
        ]
        for idx, row in enumerate(rows, 1)
    ]
    return create_simple_excel_response(
        'Master Jabatan',
        ['No', 'Kode Jabatan', 'Nama Jabatan', 'Tipe', 'Urut', 'Status', 'Updated'],
        table_rows,
        f'master_jabatan_{jakarta_now().strftime("%Y%m%d_%H%M%S")}.xlsx',
    )


def cari_master_jam_finger():
    return render_template('pages/dashboard_1/Cari Master Jam Finger.html')


def get_jam_finger_list():
    try:
        rows = query_jam_finger(
            request.args.get('periode', '').strip(),
            request.args.get('field1'), request.args.get('keyword1', '').strip(),
            request.args.get('field2'), request.args.get('keyword2', '').strip(),
        )
    except ValueError:
        return jsonify({'status': 'error', 'message': 'Format tanggal harus YYYY-MM-DD'}), 400

    data = [
        {
            'no': idx + 1,
            'tgl_mulai': row.tgl_mulai_berlaku.strftime('%d-%m-%Y') if row.tgl_mulai_berlaku else '-',
            'shift': row.kode_shift or '-',
            'start_finger': row.scan_in_start.strftime('%H:%M') if row.scan_in_start else '-',
            'end_finger': row.scan_in_end.strftime('%H:%M') if row.scan_in_end else '-',
            'start_finger_out': row.scan_out_start.strftime('%H:%M') if row.scan_out_start else '-',
            'end_finger_out': row.scan_out_end.strftime('%H:%M') if row.scan_out_end else '-',
            'updated': row.updated_at.strftime('%d-%m-%Y %H:%M') if row.updated_at else '-',
        }
        for idx, row in enumerate(rows)
    ]
    return jsonify({'status': 'success', 'data': data})


def export_jam_finger_excel():
    try:
        rows = query_jam_finger(
            request.args.get('periode', '').strip(),
            request.args.get('field1'), request.args.get('keyword1', '').strip(),
            request.args.get('field2'), request.args.get('keyword2', '').strip(),
        )
    except ValueError:
        return jsonify({'status': 'error', 'message': 'Format tanggal harus YYYY-MM-DD'}), 400

    table_rows = [
        [
            idx,
            row.tgl_mulai_berlaku.strftime('%d-%m-%Y') if row.tgl_mulai_berlaku else '-',
            row.kode_shift or '-',
            row.scan_in_start.strftime('%H:%M') if row.scan_in_start else '-',
            row.scan_in_end.strftime('%H:%M') if row.scan_in_end else '-',
            row.scan_out_start.strftime('%H:%M') if row.scan_out_start else '-',
            row.scan_out_end.strftime('%H:%M') if row.scan_out_end else '-',
            row.updated_at.strftime('%d-%m-%Y %H:%M') if row.updated_at else '-',
        ]
        for idx, row in enumerate(rows, 1)
    ]
    return create_simple_excel_response(
        'Jam Finger',
        ['No', 'Tgl Mulai', 'Shift', 'Start Finger (In)', 'End Finger (In)', 'Start Finger (Out)', 'End Finger (Out)', 'Updated'],
        table_rows,
        f'jam_finger_{jakarta_now().strftime("%Y%m%d_%H%M%S")}.xlsx',
    )


def cari_master_jam_kerja():
    return render_template('pages/dashboard_1/Cari Master Jam Kerja.html')


def get_jam_kerja_list():
    try:
        rows = query_jam_kerja(
            request.args.get('periode', '').strip(),
            request.args.get('field1'), request.args.get('keyword1', '').strip(),
            request.args.get('field2'), request.args.get('keyword2', '').strip(),
        )
    except ValueError:
        return jsonify({'status': 'error', 'message': 'Format tanggal harus YYYY-MM-DD'}), 400

    data = [
        {
            'no': idx + 1,
            'tgl_mulai': row.tgl_mulai_berlaku.strftime('%d-%m-%Y') if row.tgl_mulai_berlaku else '-',
            'hari_kerja': row.agenda or '-',
            'shift': row.kode_shift or '-',
            'jam_masuk': row.jam_masuk.strftime('%H:%M') if row.jam_masuk else '-',
            'jam_pulang': row.jam_pulang.strftime('%H:%M') if row.jam_pulang else '-',
            'penggantian_tlm1': 'Ada' if row.penggantian_tlm1 else 'Tidak Ada',
            'updated': row.updated_at.strftime('%d-%m-%Y %H:%M') if row.updated_at else '-',
        }
        for idx, row in enumerate(rows)
    ]
    return jsonify({'status': 'success', 'data': data})


def cari_master_kalender():
    return render_template('pages/dashboard_1/Cari Master Kalender.html')


def cari_master_potongan():
    return render_template('pages/dashboard_1/Cari Master Potongan.html')


def cari_master_tunkin_class():
    return render_template('pages/dashboard_1/Cari Master Tunkin Class.html')


def get_tunkin_class_list():
    try:
        rows = query_tunkin_class(
            request.args.get('periode', '').strip(),
            request.args.get('field1'), request.args.get('keyword1', '').strip(),
            request.args.get('field2'), request.args.get('keyword2', '').strip(),
        )
    except ValueError:
        return jsonify({'status': 'error', 'message': 'Format filter tidak valid'}), 400

    data = [
        {
            'no': idx + 1,
            'class_id': row.class_level,
            'tunjangan': float(row.nominal_tunjangan or 0),
            'tgl_mulai': row.tgl_mulai.strftime('%d-%m-%Y') if row.tgl_mulai else '-',
            'dokreff': row.dok_referensi or '-',
            'updated': row.updated_at.strftime('%d-%m-%Y %H:%M') if row.updated_at else '-',
        }
        for idx, row in enumerate(rows)
    ]
    return jsonify({'status': 'success', 'data': data})


def cari_master_uang_makan():
    return render_template('pages/dashboard_1/Cari Master Uang Makan.html')


def get_tunjangan_list():
    try:
        rows = query_tunjangan(
            request.args.get('periode', '').strip(),
            request.args.get('field1'), request.args.get('keyword1', '').strip(),
            request.args.get('field2'), request.args.get('keyword2', '').strip(),
        )
    except ValueError:
        return jsonify({'status': 'error', 'message': 'Format filter tidak valid'}), 400

    data = [
        {
            'no': idx + 1,
            'tunjangan_id': row.id,
            'jenis_tunjangan': row.jenis_tunjangan or '-',
            'activity': row.activity or '-',
            'nominal': float(row.nominal or 0),
            'tgl_mulai': row.tgl_mulai.strftime('%d-%m-%Y') if row.tgl_mulai else '-',
            'hari_kerja': row.hari_kerja if row.hari_kerja is not None else '-',
            'shift': row.kode_shift or '-',
            'fungsional': row.fungsional or '-',
            'no_surat': row.dok_referensi or '-',
            'updated': row.updated_at.strftime('%d-%m-%Y %H:%M') if row.updated_at else '-',
        }
        for idx, row in enumerate(rows)
    ]
    return jsonify({'status': 'success', 'data': data})


def export_tunjangan_excel():
    try:
        rows = query_tunjangan(
            request.args.get('periode', '').strip(),
            request.args.get('field1'), request.args.get('keyword1', '').strip(),
            request.args.get('field2'), request.args.get('keyword2', '').strip(),
        )
    except ValueError:
        return jsonify({'status': 'error', 'message': 'Format filter tidak valid'}), 400

    table_rows = [
        [
            idx,
            row.jenis_tunjangan or '-',
            row.activity or '-',
            float(row.nominal or 0),
            row.tgl_mulai.strftime('%d-%m-%Y') if row.tgl_mulai else '-',
            {0: 'Hari Libur', 1: 'Hari Kerja'}.get(row.hari_kerja, '-'),
            row.kode_shift or '-',
            row.fungsional or '-',
            row.dok_referensi or '-',
            row.updated_at.strftime('%d-%m-%Y %H:%M') if row.updated_at else '-',
        ]
        for idx, row in enumerate(rows, 1)
    ]
    return create_simple_excel_response(
        'Uang Makan',
        ['No', 'Jenis Tunjangan', 'Activity', 'Nominal', 'Tgl Mulai', 'Hari Kerja', 'Shift', 'Fungsional', 'No Surat', 'Updated'],
        table_rows,
        f'uang_makan_{jakarta_now().strftime("%Y%m%d_%H%M%S")}.xlsx',
    )


def cari_master_unit_kerja():
    return render_template('pages/dashboard_1/Cari Master Unit Kerja.html')


def get_unit_kerja_list():
    rows = query_unit_kerja(
        request.args.get('field1'), request.args.get('keyword1', '').strip(),
        request.args.get('field2'), request.args.get('keyword2', '').strip(),
    )
    data = [
        {
            'no': idx + 1,
            'unit_kerja_id': row.id,
            'nama_unit_kerja': row.nama_unit,
            'tipe': 'Pusat' if row.is_pusat else 'Pos',
            'urut_report': row.urut_report,
            'updated': row.updated_at.strftime('%d-%m-%Y %H:%M') if row.updated_at else '-',
        }
        for idx, row in enumerate(rows)
    ]
    return jsonify({'status': 'success', 'data': data})


def cari_user_account():
    return render_template('pages/dashboard_1/Cari User Account.html')


def get_user_account_list():
    rows = query_user_account(
        request.args.get('field1'), request.args.get('keyword1', '').strip(),
        request.args.get('field2'), request.args.get('keyword2', '').strip(),
    )
    data = []
    for idx, (user, peg) in enumerate(rows, 1):
        role_names = ', '.join(ur.role.nama_role for ur in user.user_roles if ur.role) or '-'
        data.append({
            'no': idx,
            'user_id': peg.nip,
            'nama': peg.nama,
            'jabatan': peg.jabatan_ref.nama_jabatan if peg.jabatan_ref else '-',
            'level': role_names,
            'update_by': peg.updated_by or '-',
        })
    return jsonify({'status': 'success', 'data': data})


def create_kalender():
    return render_template('pages/dashboard_1/Create Kalender.html')
