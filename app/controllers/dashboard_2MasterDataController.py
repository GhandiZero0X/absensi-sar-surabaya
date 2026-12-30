import uuid
from datetime import datetime
from flask import render_template, request, jsonify, session, current_app
from app import db
from app.models.organisasi import Pegawai, UnitKerja
from app.models.auth import Role, User, UserRole
from app.models.master_absensi import JamKerjaShift, MasterTunjangan
from app.models.siaga import TimSiaga, TimSiagaAnggota, JadwalSiaga, OtorisasiSiaga
from app.models.konten import AppSetting
from app.utils.security import get_current_actor, safe_error_response


def master_data_email_broadcast():
    return render_template('pages/dashboard_2/Master_Data_Email_Broadcast.html')


def api_email_broadcast_get():
    try:
        keys = ('smtp_email', 'smtp_host', 'smtp_port')
        rows = {s.setting_key: s for s in AppSetting.query.filter(AppSetting.setting_key.in_(keys)).all()}
        email_s = rows.get('smtp_email')
        host_s = rows.get('smtp_host')
        port_s = rows.get('smtp_port')

        update_info = ''
        if email_s and email_s.updated_by:
            peg = Pegawai.query.filter_by(nip=email_s.updated_by).first()
            nama_u = peg.nama if peg else email_s.updated_by
            tgl_u = email_s.updated_at.strftime('%d/%m/%Y %H:%M:%S') if email_s.updated_at else ''
            update_info = f'{nama_u} - {tgl_u}'

        # Kredensial/password SMTP dikelola via environment (.env), TIDAK pernah dikirim di JSON API
        return jsonify({
            'success': True,
            'data': {
                'email_send': (email_s.setting_value if email_s else '') or current_app.config.get('SMTP_USER', ''),
                'smtp_send': (host_s.setting_value if host_s else '') or current_app.config.get('SMTP_HOST', ''),
                'port_send': (port_s.setting_value if port_s else '') or current_app.config.get('SMTP_PORT', ''),
                'smtp_password_configured': bool(current_app.config.get('SMTP_PASSWORD')),
                'update_info': update_info,
            },
        })
    except Exception as e:
        return safe_error_response('Gagal memuat konfigurasi email.', 500, exc=e)


def api_email_broadcast_save():
    try:
        data = request.get_json(silent=True) or {}
        email_send = str(data.get('email_send', '')).strip()
        smtp_send = str(data.get('smtp_send', '')).strip()
        port_send = str(data.get('port_send', '')).strip()

        if not email_send:
            return jsonify({'success': False, 'error': 'Email tidak boleh kosong'}), 400

        actor = get_current_actor()
        for key, val in (('smtp_email', email_send), ('smtp_host', smtp_send), ('smtp_port', port_send)):
            row = AppSetting.query.get(key)
            if row:
                row.setting_value = val
                row.updated_by = actor
            else:
                db.session.add(AppSetting(setting_key=key, setting_value=val, is_secret=False, updated_by=actor))

        db.session.commit()
        return jsonify({'success': True, 'message': 'Update Setting Email Broadcast Sukses'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal menyimpan konfigurasi email.', 500, exc=e)


def master_data_kgr():
    unit_kerja_list = UnitKerja.query.filter_by(is_aktif=True).order_by(UnitKerja.nama_unit.asc()).all()
    return render_template('pages/dashboard_2/Master_Data_KGR.html', unit_kerja_list=unit_kerja_list)


def _search_pegawai_siaga():
    keyword = request.args.get('keyword', '').strip()
    if len(keyword) < 2:
        return jsonify({'data': []})
    pegawai_list = (
        Pegawai.query.filter(Pegawai.is_keluar.is_(False), Pegawai.nama.ilike(f'%{keyword}%'))
        .order_by(Pegawai.nama.asc())
        .limit(15)
        .all()
    )
    return jsonify({'data': [{'nip': p.nip, 'nama': p.nama} for p in pegawai_list]})


def api_kgr_search_pegawai():
    return _search_pegawai_siaga()


def api_kgr_get_shift():
    try:
        shifts = (
            JamKerjaShift.query.filter_by(jenis_jadwal='piket_siaga', is_aktif=True)
            .order_by(JamKerjaShift.nama_shift.asc())
            .all()
        )
        return jsonify({'success': True, 'data': [{'shift_id': s.kode_shift, 'nama_shift': s.nama_shift} for s in shifts]})
    except Exception:
        return jsonify({'error': 'Gagal memuat shift', 'data': []})


def api_kgr_save():
    try:
        data = request.get_json(silent=True) or {}
        guid_tim = str(data.get('guid_tim', '')).strip()
        periode = str(data.get('periode', '')).strip()
        shift = str(data.get('shift', '')).strip()
        no_urut = str(data.get('no_urut', '0')).strip()
        unit_kerja_id = str(data.get('unit_kerja_id', '')).strip()
        fungsional = str(data.get('fungsional', 'KGR')).strip()
        nip = str(data.get('nip', '')).strip()
        check_lintas_tim = bool(data.get('check_lintas_tim', False))
        is_new = bool(data.get('is_new', True))

        if not periode or len(periode) < 7 or not unit_kerja_id.isdigit() or not nip:
            return jsonify({'error': 'Periode, Unit Kerja, dan Pegawai wajib diisi'})

        tahun = int(periode[:4])
        bulan = int(periode[5:7])
        no_urut_int = int(no_urut) if no_urut.isdigit() else 1
        unit_id_int = int(unit_kerja_id)

        peg = Pegawai.query.filter_by(nip=nip).first()
        if not peg:
            return jsonify({'error': 'Pegawai tidak ditemukan'})

        if not check_lintas_tim:
            dup_q = (
                db.session.query(TimSiagaAnggota)
                .join(TimSiaga, TimSiagaAnggota.tim_siaga_id == TimSiaga.id)
                .filter(
                    TimSiagaAnggota.pegawai_id == peg.id,
                    TimSiagaAnggota.is_aktif.is_(True),
                    TimSiaga.bulan_periode == bulan,
                    TimSiaga.tahun_periode == tahun,
                    TimSiaga.kode_shift == shift,
                )
            )
            if not is_new and guid_tim:
                dup_q = dup_q.filter(TimSiaga.guid_tim != guid_tim)
            if dup_q.first():
                return jsonify({'error': f'Pegawai {peg.nama} sudah terdaftar di tim lain'})

        actor = get_current_actor()
        if is_new:
            header = TimSiaga.query.filter_by(
                bulan_periode=bulan,
                tahun_periode=tahun,
                kode_shift=shift,
                unit_kerja_id=unit_id_int,
                fungsional_tim=fungsional,
                no_urut_tim=no_urut_int,
            ).first()
            if not header:
                guid_tim = str(uuid.uuid4())
                header = TimSiaga(
                    guid_tim=guid_tim,
                    no_urut_tim=no_urut_int,
                    nama_tim=f'KGR-{fungsional}-{no_urut_int}',
                    unit_kerja_id=unit_id_int,
                    is_aktif=True,
                    bulan_periode=bulan,
                    tahun_periode=tahun,
                    fungsional_tim=fungsional,
                    kode_shift=shift,
                    updated_by=actor,
                )
                db.session.add(header)
                db.session.flush()
            else:
                guid_tim = header.guid_tim

            existing_member = TimSiagaAnggota.query.filter_by(tim_siaga_id=header.id, pegawai_id=peg.id).first()
            if existing_member:
                existing_member.fungsional = fungsional
                existing_member.no_urut = no_urut_int
                existing_member.is_aktif = True
            else:
                db.session.add(
                    TimSiagaAnggota(
                        tim_siaga_id=header.id,
                        pegawai_id=peg.id,
                        fungsional=fungsional,
                        no_urut=no_urut_int,
                        is_aktif=True,
                    )
                )
        else:
            header = TimSiaga.query.filter_by(guid_tim=guid_tim).first()
            if not header:
                return jsonify({'error': 'Data tidak ditemukan'}), 404
            old_nip = str(data.get('old_nip', '')).strip()
            target_peg_id = peg.id
            if old_nip:
                old_peg = Pegawai.query.filter_by(nip=old_nip).first()
                if old_peg:
                    target_peg_id = old_peg.id
            anggota = TimSiagaAnggota.query.filter_by(
                tim_siaga_id=header.id,
                pegawai_id=target_peg_id,
            ).first() or TimSiagaAnggota.query.filter_by(tim_siaga_id=header.id).first()
            if not anggota:
                return jsonify({'error': 'Data anggota tidak ditemukan'}), 404
            header.unit_kerja_id = unit_id_int
            header.no_urut_tim = no_urut_int
            header.fungsional_tim = fungsional
            header.kode_shift = shift
            header.bulan_periode = bulan
            header.tahun_periode = tahun
            header.updated_by = actor
            anggota.pegawai_id = peg.id
            anggota.fungsional = fungsional
            anggota.no_urut = no_urut_int

        db.session.commit()
        return jsonify({
            'success': True,
            'message': f'Data KGR No Urut {no_urut_int} - {peg.nama} berhasil disimpan',
            'guid_tim': guid_tim,
        })
    except Exception:
        db.session.rollback()
        return jsonify({'error': 'Gagal menyimpan data KGR'})


def api_kgr_delete():
    try:
        data = request.get_json(silent=True) or {}
        guid_tim = str(data.get('guid_tim', '')).strip()
        if not guid_tim:
            return jsonify({'error': 'GUID Tim tidak ditemukan'})

        tim = TimSiaga.query.filter_by(guid_tim=guid_tim).first()
        if not tim:
            return jsonify({'error': 'Data tim tidak ditemukan'})

        log_exists = JadwalSiaga.query.filter(
            JadwalSiaga.tim_siaga_id == tim.id,
            JadwalSiaga.status_code.in_([0, 3]),
        ).first()
        if log_exists:
            return jsonify({'error': f'Data TIM {guid_tim} sudah diabsensi kehadiran, tidak bisa dihapus'})

        JadwalSiaga.query.filter_by(tim_siaga_id=tim.id).delete()
        TimSiagaAnggota.query.filter_by(tim_siaga_id=tim.id).delete()
        db.session.delete(tim)
        db.session.commit()
        return jsonify({'success': True, 'message': 'Data berhasil dihapus'})
    except Exception:
        db.session.rollback()
        return jsonify({'error': 'Gagal menghapus data KGR'})


def api_kgr_get():
    guid_tim = request.args.get('guid_tim', '').strip()
    if not guid_tim:
        return jsonify({'error': 'GUID Tim tidak ditemukan'})

    tim = TimSiaga.query.filter_by(guid_tim=guid_tim).first()
    if not tim:
        return jsonify({'error': 'Data tidak ditemukan'})
    anggota = TimSiagaAnggota.query.filter_by(tim_siaga_id=tim.id).first()
    peg = anggota.pegawai if anggota else None
    unit = tim.unit_kerja

    return jsonify({
        'success': True,
        'data': {
            'guid_tim': tim.guid_tim,
            'nip': peg.nip if peg else '',
            'nama_pegawai': peg.nama if peg else '',
            'unit_kerja_id': tim.unit_kerja_id,
            'nama_unit_kerja': unit.nama_unit if unit else '',
            'no_urut': anggota.no_urut if anggota else tim.no_urut_tim,
            'fungsional': anggota.fungsional if anggota else tim.fungsional_tim,
            'shift': tim.kode_shift,
            'periode': f'{tim.tahun_periode:04d}-{tim.bulan_periode:02d}',
        },
    })


def api_kgr_save_as():
    try:
        data = request.get_json(silent=True) or {}
        periode_sumber = str(data.get('periode_sumber', '')).strip()
        periode_tujuan = str(data.get('periode_tujuan', '')).strip()
        unit_kerja_id = str(data.get('unit_kerja_id', '')).strip()

        if len(periode_sumber) < 7 or len(periode_tujuan) < 7 or not unit_kerja_id.isdigit():
            return jsonify({'error': 'Periode sumber, tujuan, dan Unit Kerja wajib diisi'})

        thn_s, bln_s = int(periode_sumber[:4]), int(periode_sumber[5:7])
        thn_t, bln_t = int(periode_tujuan[:4]), int(periode_tujuan[5:7])
        unit_id = int(unit_kerja_id)

        oto_approved = OtorisasiSiaga.query.filter(
            OtorisasiSiaga.unit_kerja_id == unit_id,
            OtorisasiSiaga.bulan == bln_t,
            OtorisasiSiaga.tahun == thn_t,
            OtorisasiSiaga.level_oto == 1,
            OtorisasiSiaga.status_act >= 0,
        ).first()
        if oto_approved:
            return jsonify({'error': f'Jadwal periode {thn_t}.{bln_t:02d} unit {unit_id} sudah di-approve'})

        src_rows = (
            db.session.query(TimSiagaAnggota, TimSiaga)
            .join(TimSiaga, TimSiagaAnggota.tim_siaga_id == TimSiaga.id)
            .filter(
                TimSiagaAnggota.is_aktif.is_(True),
                TimSiaga.bulan_periode == bln_s,
                TimSiaga.tahun_periode == thn_s,
                TimSiaga.unit_kerja_id == unit_id,
                TimSiagaAnggota.fungsional.in_(['KGR', 'PW']),
            )
            .all()
        )
        if not src_rows:
            return jsonify({'error': 'Data sumber tidak ditemukan'})

        actor = get_current_actor()
        for ag, tim_s in src_rows:
            header = TimSiaga.query.filter_by(
                bulan_periode=bln_t,
                tahun_periode=thn_t,
                kode_shift=tim_s.kode_shift,
                unit_kerja_id=unit_id,
                fungsional_tim=ag.fungsional,
                no_urut_tim=ag.no_urut,
            ).first()
            if not header:
                header = TimSiaga(
                    guid_tim=str(uuid.uuid4()),
                    no_urut_tim=ag.no_urut,
                    nama_tim=f'KGR-{ag.fungsional}-{ag.no_urut}',
                    unit_kerja_id=unit_id,
                    is_aktif=True,
                    bulan_periode=bln_t,
                    tahun_periode=thn_t,
                    fungsional_tim=ag.fungsional,
                    kode_shift=tim_s.kode_shift,
                    updated_by=actor,
                )
                db.session.add(header)
                db.session.flush()

            if not TimSiagaAnggota.query.filter_by(tim_siaga_id=header.id, pegawai_id=ag.pegawai_id).first():
                db.session.add(
                    TimSiagaAnggota(
                        tim_siaga_id=header.id,
                        pegawai_id=ag.pegawai_id,
                        fungsional=ag.fungsional,
                        no_urut=ag.no_urut,
                        is_aktif=True,
                    )
                )

        db.session.commit()
        return jsonify({'success': True, 'message': f'Data KGR berhasil disalin ke periode {thn_t}.{bln_t:02d}'})
    except Exception:
        db.session.rollback()
        return jsonify({'error': 'Gagal menyalin data KGR'})


def api_kgr_cari():
    try:
        periode = request.args.get('periode', '')
        unit_kerja_id = request.args.get('unit_kerja_id', '')
        shift = request.args.get('shift', '')
        ff1 = request.args.get('filter_field1', '')
        fv1 = request.args.get('filter_value1', '')
        ff2 = request.args.get('filter_field2', '')
        fv2 = request.args.get('filter_value2', '')

        query = (
            db.session.query(TimSiagaAnggota, TimSiaga, Pegawai, UnitKerja)
            .join(TimSiaga, TimSiagaAnggota.tim_siaga_id == TimSiaga.id)
            .join(Pegawai, TimSiagaAnggota.pegawai_id == Pegawai.id)
            .join(UnitKerja, TimSiaga.unit_kerja_id == UnitKerja.id)
            .filter(TimSiagaAnggota.fungsional.in_(['KGR', 'PW']))
        )
        if periode and len(periode) >= 7:
            query = query.filter(TimSiaga.bulan_periode == int(periode[5:7]), TimSiaga.tahun_periode == int(periode[:4]))
        if unit_kerja_id and str(unit_kerja_id).isdigit():
            query = query.filter(TimSiaga.unit_kerja_id == int(unit_kerja_id))
        if shift:
            query = query.filter(TimSiaga.kode_shift == shift)

        field_map = {
            'NIP': Pegawai.nip,
            'Nama': Pegawai.nama,
            'UnitKerjaName': UnitKerja.nama_unit,
            'Fungsional': TimSiagaAnggota.fungsional,
        }
        if ff1 in field_map and fv1:
            query = query.filter(field_map[ff1].ilike(f'%{fv1}%'))
        if ff2 in field_map and fv2:
            query = query.filter(field_map[ff2].ilike(f'%{fv2}%'))

        results = query.order_by(TimSiaga.kode_shift, TimSiagaAnggota.no_urut).all()
        data = [
            {
                'guid_tim': tim.guid_tim,
                'nip': peg.nip,
                'nama': peg.nama,
                'no_urut': ag.no_urut,
                'unit_kerja_id': tim.unit_kerja_id,
                'unit_kerja_name': unit.nama_unit,
                'fungsional': ag.fungsional,
                'shift': tim.kode_shift,
                'periode': f'{tim.tahun_periode:04d}.{tim.bulan_periode:02d}',
                'is_aktif': 'Y' if ag.is_aktif else 'N',
            }
            for ag, tim, peg, unit in results
        ]
        return jsonify({'success': True, 'data': data, 'total': len(data)})
    except Exception:
        return jsonify({'error': 'Gagal mencari data KGR', 'data': []})


def master_data_nominal_ut_piket():
    return render_template('pages/dashboard_2/Master_Data_Nominal_UT_Piket.html')


def master_data_tim_siaga():
    unit_kerja_list = UnitKerja.query.filter_by(is_aktif=True).order_by(UnitKerja.nama_unit.asc()).all()
    return render_template('pages/dashboard_2/Master_Data_Tim_Siaga.html', unit_kerja_list=unit_kerja_list)


def api_search_pegawai_tim():
    return _search_pegawai_siaga()


def api_tim_siaga_save():
    try:
        data = request.get_json(silent=True) or {}
        guid_tim = str(data.get('guid_tim', '')).strip()
        nama_tim = str(data.get('nama_tim', '')).strip()
        no_urut = str(data.get('no_urut', '0')).strip()
        unit_kerja_id = str(data.get('unit_kerja_id', '')).strip()
        fungsional = str(data.get('fungsional', '')).strip()
        shift = str(data.get('shift', '1')).strip() or '1'
        periode = str(data.get('periode', '')).strip()
        anggota_list = data.get('anggota', [])
        is_new = bool(data.get('is_new', True))
        check_lintas_tim = bool(data.get('check_lintas_tim', False))

        if not nama_tim or not unit_kerja_id.isdigit() or not fungsional or len(periode) < 7:
            return jsonify({'error': 'Data tidak lengkap'}), 400
        if not anggota_list:
            return jsonify({'error': 'Anggota Tim kosong'}), 400

        tahun = int(periode[:4])
        bulan = int(periode[5:7])
        unit_id = int(unit_kerja_id)
        no_urut_int = int(no_urut) if no_urut.isdigit() else 1
        actor = get_current_actor()

        if not check_lintas_tim:
            nips = [str(item.get('nip', '')).strip() for item in anggota_list if item.get('nip')]
            if nips:
                dup_q = (
                    db.session.query(Pegawai.nama, TimSiaga.nama_tim)
                    .join(TimSiagaAnggota, TimSiagaAnggota.pegawai_id == Pegawai.id)
                    .join(TimSiaga, TimSiagaAnggota.tim_siaga_id == TimSiaga.id)
                    .filter(
                        Pegawai.nip.in_(nips),
                        TimSiagaAnggota.is_aktif.is_(True),
                        TimSiaga.bulan_periode == bulan,
                        TimSiaga.tahun_periode == tahun,
                        TimSiaga.kode_shift == shift,
                    )
                )
                if not is_new and guid_tim:
                    dup_q = dup_q.filter(TimSiaga.guid_tim != guid_tim)
                dup = dup_q.first()
                if dup:
                    return jsonify({'error': f'Pegawai {dup.nama} sudah terdaftar pada tim {dup.nama_tim}. Centang Lintas Tim jika disengaja.'}), 409

        if is_new:
            guid_tim = str(uuid.uuid4())
            tim = TimSiaga(
                guid_tim=guid_tim,
                no_urut_tim=no_urut_int,
                nama_tim=nama_tim,
                unit_kerja_id=unit_id,
                is_aktif=True,
                bulan_periode=bulan,
                tahun_periode=tahun,
                fungsional_tim=fungsional,
                kode_shift=shift,
                updated_by=actor,
            )
            db.session.add(tim)
            db.session.flush()
        else:
            tim = TimSiaga.query.filter_by(guid_tim=guid_tim).first()
            if not tim:
                return jsonify({'error': 'Data tidak ditemukan'})
            tim.nama_tim = nama_tim
            tim.no_urut_tim = no_urut_int
            tim.unit_kerja_id = unit_id
            tim.fungsional_tim = fungsional
            tim.kode_shift = shift
            tim.bulan_periode = bulan
            tim.tahun_periode = tahun
            tim.updated_by = actor
            db.session.flush()
            TimSiagaAnggota.query.filter_by(tim_siaga_id=tim.id).delete()
            db.session.flush()

        for i, item in enumerate(anggota_list, 1):
            peg = Pegawai.query.filter_by(nip=str(item.get('nip', '')).strip()).first()
            if peg:
                db.session.add(
                    TimSiagaAnggota(
                        tim_siaga_id=tim.id,
                        pegawai_id=peg.id,
                        fungsional=fungsional,
                        no_urut=i,
                        is_aktif=True,
                    )
                )

        db.session.commit()
        return jsonify({'success': True, 'message': 'Data berhasil disimpan', 'guid_tim': guid_tim})
    except Exception:
        db.session.rollback()
        return jsonify({'error': 'Gagal menyimpan Tim Siaga'})


def api_tim_siaga_delete():
    try:
        data = request.get_json(silent=True) or {}
        guid_tim = str(data.get('guid_tim', '')).strip()
        if not guid_tim:
            return jsonify({'error': 'GUID Tim tidak ditemukan'})
        tim = TimSiaga.query.filter_by(guid_tim=guid_tim).first()
        if tim:
            TimSiagaAnggota.query.filter_by(tim_siaga_id=tim.id).delete()
            db.session.delete(tim)
            db.session.commit()
        return jsonify({'success': True, 'message': 'Data berhasil dihapus'})
    except Exception:
        db.session.rollback()
        return jsonify({'error': 'Gagal menghapus Tim Siaga'})


def api_tim_siaga_get():
    guid_tim = request.args.get('guid_tim', '').strip()
    if not guid_tim:
        return jsonify({'error': 'GUID Tim tidak ditemukan'})
    tim = TimSiaga.query.filter_by(guid_tim=guid_tim).first()
    if not tim:
        return jsonify({'error': 'Data tidak ditemukan'})

    anggota = TimSiagaAnggota.query.filter_by(tim_siaga_id=tim.id).order_by(TimSiagaAnggota.no_urut).all()
    return jsonify({
        'success': True,
        'data': {
            'guid_tim': tim.guid_tim,
            'nama_tim': tim.nama_tim,
            'no_urut': tim.no_urut_tim,
            'unit_kerja_id': tim.unit_kerja_id,
            'fungsional': tim.fungsional_tim,
            'shift': tim.kode_shift,
            'periode': f'{tim.tahun_periode:04d}-{tim.bulan_periode:02d}',
            'anggota': [
                {
                    'nip': ag.pegawai.nip if ag.pegawai else '',
                    'nama': ag.pegawai.nama if ag.pegawai else '-',
                    'fungsional': ag.fungsional,
                }
                for ag in anggota
            ],
        },
    })


def api_tim_siaga_save_as():
    try:
        data = request.get_json(silent=True) or {}
        periode_sumber = str(data.get('periode_sumber', '')).strip()
        periode_tujuan = str(data.get('periode_tujuan', '')).strip()
        unit_kerja_id = str(data.get('unit_kerja_id', '')).strip()
        shift = str(data.get('shift', '1')).strip()

        if len(periode_sumber) < 7 or len(periode_tujuan) < 7 or not unit_kerja_id.isdigit():
            return jsonify({'error': 'Periode sumber, tujuan, dan Unit Kerja wajib diisi'})

        thn_s, bln_s = int(periode_sumber[:4]), int(periode_sumber[5:7])
        thn_t, bln_t = int(periode_tujuan[:4]), int(periode_tujuan[5:7])
        unit_id = int(unit_kerja_id)

        tim_list = TimSiaga.query.filter_by(
            bulan_periode=bln_s, tahun_periode=thn_s, kode_shift=shift, unit_kerja_id=unit_id
        ).all()
        if not tim_list:
            return jsonify({'error': 'Data sumber tidak ditemukan'})

        old_target = TimSiaga.query.filter_by(
            bulan_periode=bln_t, tahun_periode=thn_t, kode_shift=shift, unit_kerja_id=unit_id
        ).all()
        for t in old_target:
            TimSiagaAnggota.query.filter_by(tim_siaga_id=t.id).delete()
            db.session.delete(t)
        db.session.flush()

        actor = get_current_actor()
        saved = 0
        for tim in tim_list:
            new_tim = TimSiaga(
                guid_tim=str(uuid.uuid4()),
                no_urut_tim=tim.no_urut_tim,
                nama_tim=tim.nama_tim,
                unit_kerja_id=tim.unit_kerja_id,
                is_aktif=True,
                bulan_periode=bln_t,
                tahun_periode=thn_t,
                fungsional_tim=tim.fungsional_tim,
                kode_shift=tim.kode_shift,
                updated_by=actor,
            )
            db.session.add(new_tim)
            db.session.flush()
            for ag in TimSiagaAnggota.query.filter_by(tim_siaga_id=tim.id).all():
                db.session.add(
                    TimSiagaAnggota(
                        tim_siaga_id=new_tim.id,
                        pegawai_id=ag.pegawai_id,
                        fungsional=ag.fungsional,
                        no_urut=ag.no_urut,
                        is_aktif=True,
                    )
                )
            saved += 1

        db.session.commit()
        return jsonify({'success': True, 'message': f'{saved} tim berhasil disalin'})
    except Exception:
        db.session.rollback()
        return jsonify({'error': 'Gagal menyalin tim'})


def master_data_user_account():
    return render_template('pages/dashboard_2/Master_Data_User_Account.html')


def cari_data_kgr():
    unit_kerja_list = UnitKerja.query.filter_by(is_aktif=True).order_by(UnitKerja.nama_unit.asc()).all()
    return render_template('pages/dashboard_2/Cari_Data_KGR.html', unit_kerja_list=unit_kerja_list)


def api_kgr_get_filter_fields():
    return jsonify({
        'success': True,
        'data': [
            {'field_id': 'NIP', 'field_name': 'NIP'},
            {'field_id': 'Nama', 'field_name': 'Nama'},
            {'field_id': 'UnitKerjaName', 'field_name': 'Unit Kerja'},
            {'field_id': 'Fungsional', 'field_name': 'Fungsional'},
        ],
    })


def cari_data_piket_siaga():
    unit_kerja_list = UnitKerja.query.filter_by(is_aktif=True).order_by(UnitKerja.nama_unit.asc()).all()
    return render_template('pages/dashboard_2/Cari_Data_Piket_Siaga.html', unit_kerja_list=unit_kerja_list)


def cari_data_piket_tim_siaga():
    unit_kerja_list = UnitKerja.query.filter_by(is_aktif=True).order_by(UnitKerja.nama_unit.asc()).all()
    return render_template('pages/dashboard_2/Cari_Data_Piket_Tim_Siaga.html', unit_kerja_list=unit_kerja_list)


def api_cari_tim_siaga():
    try:
        periode = request.args.get('periode', '')
        ff1 = request.args.get('filter_field1', '')
        fv1 = request.args.get('filter_value1', '')
        ff2 = request.args.get('filter_field2', '')
        fv2 = request.args.get('filter_value2', '')

        query = (
            db.session.query(TimSiaga, Pegawai, UnitKerja, TimSiagaAnggota)
            .join(TimSiagaAnggota, TimSiaga.id == TimSiagaAnggota.tim_siaga_id)
            .join(Pegawai, TimSiagaAnggota.pegawai_id == Pegawai.id)
            .join(UnitKerja, TimSiaga.unit_kerja_id == UnitKerja.id)
        )
        if periode and len(periode) >= 7:
            query = query.filter(TimSiaga.bulan_periode == int(periode[5:7]), TimSiaga.tahun_periode == int(periode[:4]))

        field_map = {
            'NIP': Pegawai.nip,
            'Nama': Pegawai.nama,
            'UnitKerjaName': UnitKerja.nama_unit,
            'NamaTim': TimSiaga.nama_tim,
            'Fungsional': TimSiaga.fungsional_tim,
            'Shift': TimSiaga.kode_shift,
        }
        if ff1 in field_map and fv1:
            query = query.filter(field_map[ff1].ilike(f'%{fv1}%'))
        if ff2 in field_map and fv2:
            query = query.filter(field_map[ff2].ilike(f'%{fv2}%'))

        results = query.order_by(
            TimSiaga.tahun_periode.desc(),
            TimSiaga.bulan_periode.desc(),
            TimSiaga.kode_shift,
            TimSiaga.no_urut_tim,
            TimSiagaAnggota.no_urut,
        ).all()

        tim_dict = {}
        for tim, peg, unit, anggota in results:
            guid = tim.guid_tim
            if guid not in tim_dict:
                tim_dict[guid] = {
                    'guid_tim': guid,
                    'nama_tim': tim.nama_tim,
                    'no_urut': tim.no_urut_tim,
                    'unit_kerja': unit.nama_unit,
                    'unit_kerja_id': tim.unit_kerja_id,
                    'fungsional': tim.fungsional_tim,
                    'shift': tim.kode_shift,
                    'periode': f'{tim.tahun_periode:04d}.{tim.bulan_periode:02d}',
                    'is_aktif': 'Y' if tim.is_aktif else 'N',
                    'update_by': tim.updated_by or '',
                    'update_date': tim.updated_at.strftime('%d/%m/%Y %H:%M') if tim.updated_at else '',
                    'anggota': [],
                }
            tim_dict[guid]['anggota'].append({
                'nip': peg.nip,
                'nama': peg.nama,
                'fungsional': anggota.fungsional,
            })

        data = list(tim_dict.values())
        return jsonify({'success': True, 'data': data, 'total': len(data)})
    except Exception:
        return jsonify({'error': 'Gagal mencari Tim Siaga', 'data': []})


def api_cari_tim_siaga_get():
    return api_tim_siaga_get()


def cari_data_tim_siaga():
    unit_kerja_list = UnitKerja.query.filter_by(is_aktif=True).order_by(UnitKerja.nama_unit.asc()).all()
    return render_template('pages/dashboard_2/Cari_Data_Tim_Siaga.html', unit_kerja_list=unit_kerja_list)


def api_nominal_ut_piket_list():
    try:
        rows = (
            MasterTunjangan.query.filter_by(jenis_tunjangan='U.Siaga')
            .order_by(MasterTunjangan.tgl_mulai.desc(), MasterTunjangan.id.desc())
            .all()
        )
        return jsonify({
            'success': True,
            'data': [
                {
                    'id': r.id,
                    'activity': r.activity or 'Piket Siaga',
                    'nominal': float(r.nominal or 0),
                    'tgl_mulai': r.tgl_mulai.isoformat() if r.tgl_mulai else '',
                    'kode_shift': r.kode_shift or '-',
                    'fungsional': r.fungsional or '-',
                    'dok_referensi': r.dok_referensi or '-',
                    'updated_by': r.updated_by or '-',
                }
                for r in rows
            ],
        })
    except Exception as e:
        return safe_error_response('Gagal memuat nominal UT piket.', 500, exc=e, extra={'data': []})


def api_nominal_ut_piket_save():
    try:
        data = request.get_json(silent=True) or {}
        nominal_raw = data.get('nominal')
        tgl_raw = (data.get('tgl_mulai') or '').strip()
        if nominal_raw in (None, '') or not tgl_raw:
            return jsonify({'success': False, 'error': 'Nominal dan Tanggal Mulai wajib diisi.'}), 400
        row = MasterTunjangan(
            jenis_tunjangan='U.Siaga',
            activity=(data.get('activity') or 'Piket Siaga').strip(),
            nominal=float(nominal_raw),
            tgl_mulai=datetime.strptime(tgl_raw, '%Y-%m-%d').date(),
            hari_kerja=int(data.get('hari_kerja', 1)),
            kode_shift=(data.get('kode_shift') or '').strip() or None,
            fungsional=(data.get('fungsional') or '').strip() or None,
            dok_referensi=(data.get('dok_referensi') or '').strip() or None,
            updated_by=get_current_actor(),
        )
        db.session.add(row)
        db.session.commit()
        return jsonify({'success': True, 'message': 'Nominal UT Piket berhasil disimpan.', 'id': row.id})
    except ValueError:
        return jsonify({'success': False, 'error': 'Format nominal atau tanggal tidak valid.'}), 400
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal menyimpan nominal UT piket.', 500, exc=e)


def api_nominal_ut_piket_delete():
    try:
        data = request.get_json(silent=True) or {}
        rec_id = data.get('id')
        if not rec_id or not str(rec_id).isdigit():
            return jsonify({'success': False, 'error': 'ID tidak valid.'}), 400
        row = MasterTunjangan.query.filter_by(id=int(rec_id), jenis_tunjangan='U.Siaga').first()
        if not row:
            return jsonify({'success': False, 'error': 'Data tidak ditemukan.'}), 404
        db.session.delete(row)
        db.session.commit()
        return jsonify({'success': True, 'message': 'Nominal UT Piket berhasil dihapus.'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal menghapus nominal UT piket.', 500, exc=e)


def api_siaga_user_list():
    try:
        rows = (
            db.session.query(UserRole, User, Role, Pegawai)
            .join(User, UserRole.user_id == User.id)
            .join(Role, UserRole.role_id == Role.id)
            .outerjoin(Pegawai, User.pegawai_id == Pegawai.id)
            .filter(UserRole.modul.in_(['SIAGA', 'ALL']))
            .order_by(Role.level.asc(), User.username.asc())
            .all()
        )
        return jsonify({
            'success': True,
            'data': [
                {
                    'id': ur.id,
                    'username': u.username,
                    'nip': p.nip if p else u.username,
                    'nama': p.nama if p else 'Administrator Sistem',
                    'role': r.kode_role,
                    'nama_role': r.nama_role,
                    'modul': ur.modul,
                    'is_active': u.is_active,
                }
                for ur, u, r, p in rows
            ],
        })
    except Exception as e:
        return safe_error_response('Gagal memuat user account siaga.', 500, exc=e, extra={'data': []})


def api_siaga_user_save():
    try:
        data = request.get_json(silent=True) or {}
        nip = (data.get('nip') or '').strip()
        kode_role = (data.get('role') or '').strip().lower()
        if not nip or kode_role not in ('kasi_operasi', 'kakansar', 'admin_kepegawaian', 'pegawai'):
            return jsonify({'success': False, 'error': 'NIP dan Role siaga valid wajib diisi.'}), 400
        if nip == session.get('nip'):
            return jsonify({'success': False, 'error': 'Tidak diperbolehkan mengubah role akun sendiri.'}), 403

        peg = Pegawai.query.filter_by(nip=nip).first()
        if not peg:
            return jsonify({'success': False, 'error': 'Pegawai tidak ditemukan.'}), 404
        user = User.query.filter_by(pegawai_id=peg.id).first()
        if not user:
            return jsonify({'success': False, 'error': 'Akun user pegawai belum terdaftar.'}), 404
        role = Role.query.filter_by(kode_role=kode_role).first()
        if not role:
            return jsonify({'success': False, 'error': 'Master role tidak ditemukan.'}), 500

        UserRole.query.filter_by(user_id=user.id, modul='SIAGA').delete()
        db.session.add(UserRole(user_id=user.id, role_id=role.id, modul='SIAGA', unit_kerja_id=peg.unit_kerja_id))
        db.session.commit()
        return jsonify({'success': True, 'message': f'Akses Siaga untuk {peg.nama} diperbarui menjadi {role.nama_role}.'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal menyimpan akses user siaga.', 500, exc=e)


def api_cari_piket_siaga():
    try:
        periode = (request.args.get('periode') or '').strip()
        unit_id = request.args.get('unit_kerja_id', '').strip()
        shift = request.args.get('shift', '').strip()
        keyword = request.args.get('keyword', '').strip()

        q = (
            db.session.query(JadwalSiaga, Pegawai, UnitKerja)
            .join(Pegawai, JadwalSiaga.pegawai_id == Pegawai.id)
            .join(UnitKerja, JadwalSiaga.unit_kerja_id == UnitKerja.id)
            .filter(JadwalSiaga.status_code != 0)
        )
        if len(periode) >= 7:
            q = q.filter(db.func.year(JadwalSiaga.tgl_siaga) == int(periode[:4]), db.func.month(JadwalSiaga.tgl_siaga) == int(periode[5:7]))
        if unit_id.isdigit():
            q = q.filter(JadwalSiaga.unit_kerja_id == int(unit_id))
        if shift:
            q = q.filter(JadwalSiaga.kode_shift == shift)
        if keyword:
            q = q.filter(db.or_(Pegawai.nama.ilike(f'%{keyword}%'), Pegawai.nip.ilike(f'%{keyword}%'), JadwalSiaga.fungsional.ilike(f'%{keyword}%')))

        rows = q.order_by(JadwalSiaga.tgl_siaga.desc(), Pegawai.nama.asc()).limit(300).all()
        return jsonify({
            'success': True,
            'data': [
                {
                    'no': i,
                    'tanggal': j.tgl_siaga.strftime('%d-%m-%Y'),
                    'nip': p.nip,
                    'nama': p.nama,
                    'unit_kerja': u.nama_unit,
                    'shift': j.kode_shift,
                    'fungsional': j.fungsional,
                    'status': 'Hadir' if j.status_code == 3 else ('Tidak Hadir' if j.status_code == -1 else 'Terjadwal'),
                }
                for i, (j, p, u) in enumerate(rows, 1)
            ],
        })
    except Exception as e:
        return safe_error_response('Gagal mencari data piket siaga.', 500, exc=e, extra={'data': []})


def api_cari_piket_tim_siaga():
    try:
        periode = (request.args.get('periode') or '').strip()
        unit_id = request.args.get('unit_kerja_id', '').strip()
        shift = request.args.get('shift', '').strip()
        keyword = request.args.get('keyword', '').strip()

        q = (
            db.session.query(TimSiaga, TimSiagaAnggota, Pegawai, UnitKerja)
            .join(TimSiagaAnggota, TimSiaga.id == TimSiagaAnggota.tim_siaga_id)
            .join(Pegawai, TimSiagaAnggota.pegawai_id == Pegawai.id)
            .join(UnitKerja, TimSiaga.unit_kerja_id == UnitKerja.id)
            .filter(TimSiaga.is_aktif.is_(True), TimSiagaAnggota.is_aktif.is_(True))
        )
        if len(periode) >= 7:
            q = q.filter(TimSiaga.tahun_periode == int(periode[:4]), TimSiaga.bulan_periode == int(periode[5:7]))
        if unit_id.isdigit():
            q = q.filter(TimSiaga.unit_kerja_id == int(unit_id))
        if shift:
            q = q.filter(TimSiaga.kode_shift == shift)
        if keyword:
            q = q.filter(db.or_(TimSiaga.nama_tim.ilike(f'%{keyword}%'), Pegawai.nama.ilike(f'%{keyword}%'), Pegawai.nip.ilike(f'%{keyword}%')))

        rows = q.order_by(TimSiaga.tahun_periode.desc(), TimSiaga.bulan_periode.desc(), TimSiaga.nama_tim.asc()).limit(300).all()
        return jsonify({
            'success': True,
            'data': [
                {
                    'no': i,
                    'periode': f'{t.tahun_periode:04d}-{t.bulan_periode:02d}',
                    'nama_tim': t.nama_tim,
                    'unit_kerja': u.nama_unit,
                    'shift': t.kode_shift,
                    'nip': p.nip,
                    'nama': p.nama,
                    'fungsional': ag.fungsional,
                    'guid_tim': t.guid_tim,
                }
                for i, (t, ag, p, u) in enumerate(rows, 1)
            ],
        })
    except Exception as e:
        return safe_error_response('Gagal mencari data piket tim siaga.', 500, exc=e, extra={'data': []})
