from datetime import datetime, timedelta
from flask import render_template, request, jsonify, session
from sqlalchemy import func, or_
from app import db
from app.models.organisasi import Pegawai, UnitKerja
from app.models.siaga import TimSiaga, TimSiagaAnggota
from app.models.absensi import Absensi, KetidakhadiranDinas, Sprin
from app.models.master_absensi import AturanPotongan
from app.models.auth import User
from app.models.kinerja import SkpPegawai
from app.models.konten import AppSetting, KritikSaran
from app.services.datetime_service import jakarta_now, utc_now
from app.utils.security import safe_error_response


def home():
    from app.controllers.dashboard_1MediaInformasiController import (
        get_latest_running_text,
        get_hero_images,
    )

    running_text = get_latest_running_text() or 'Selamat Datang di Portal Internal Basarnas Surabaya'
    hero_images = get_hero_images()

    # Dynamic stats for Portal Home widgets (last_login_at disimpan dalam UTC)
    cutoff_24h = utc_now() - timedelta(hours=24)
    online_count = User.query.filter(
        User.is_active.is_(True),
        User.last_login_at.isnot(None),
        User.last_login_at >= cutoff_24h,
    ).count()

    closing_row = db.session.get(AppSetting, 'closing_absensi_date')
    closing_date_str = '-'
    if closing_row and closing_row.setting_value:
        try:
            dt = datetime.strptime(closing_row.setting_value.strip(), '%Y-%m-%d')
            closing_date_str = dt.strftime('%d-%b-%Y')
        except ValueError:
            closing_date_str = closing_row.setting_value.strip()

    saran_stats = db.session.query(
        func.min(KritikSaran.created_at),
        func.max(KritikSaran.created_at),
        func.count(KritikSaran.id),
    ).first()
    saran_min, saran_max, saran_count = saran_stats if saran_stats else (None, None, 0)
    if saran_min and saran_max:
        saran_periode_str = f"Periode {saran_min.strftime('%Y.%m.%d')} s.d {saran_max.strftime('%Y.%m.%d')} ({saran_count} masukan)"
    else:
        today = jakarta_now()
        saran_periode_str = f"Periode {today.strftime('%Y.%m.01')} s.d {today.strftime('%Y.%m.%d')} ({saran_count} masukan)"

    return render_template(
        'index.html',
        running_text=running_text,
        hero_images=hero_images,
        online_count=online_count,
        closing_date_str=closing_date_str,
        saran_periode_str=saran_periode_str,
    )


def search_buku_telp():
    q = request.args.get('q', '').strip()
    if not q:
        return jsonify([])

    is_logged_in = bool(session.get('logged_in'))
    keyword = f'%{q.lower()}%'
    filters = [
        func.lower(Pegawai.nama).like(keyword),
    ]
    if is_logged_in:
        filters.extend([
            func.lower(Pegawai.no_telp).like(keyword),
            func.lower(Pegawai.alamat).like(keyword),
        ])

    results = (
        Pegawai.query.filter(
            Pegawai.is_keluar.is_(False),
            or_(*filters),
        )
        .limit(100)
        .all()
    )

    data = [
        {
            'nama': p.nama or '',
            'instansi': f'Basarnas Surabaya ({p.unit_kerja.nama_unit})' if p.unit_kerja else 'Basarnas Surabaya',
            'no_telp': (p.no_telp or '') if is_logged_in else '(Login untuk melihat)',
            'alamat': (p.alamat or '') if is_logged_in else '(Login untuk melihat)',
        }
        for p in results
    ]
    return jsonify(data)


def get_piket_siaga():
    tanggal = request.args.get('tanggal')
    shift = request.args.get('shift')

    if not tanggal or not shift:
        return jsonify({'success': False, 'message': 'Tanggal dan shift wajib diisi.'}), 400

    try:
        parsed_date = datetime.strptime(tanggal, '%Y-%m-%d').date()
    except ValueError:
        return jsonify({'success': False, 'message': 'Format tanggal tidak valid.'}), 400

    is_logged_in = bool(session.get('logged_in'))
    rows = (
        db.session.query(TimSiagaAnggota, TimSiaga, UnitKerja, Pegawai)
        .join(TimSiaga, TimSiagaAnggota.tim_siaga_id == TimSiaga.id)
        .join(UnitKerja, TimSiaga.unit_kerja_id == UnitKerja.id)
        .join(Pegawai, TimSiagaAnggota.pegawai_id == Pegawai.id)
        .filter(
            TimSiaga.bulan_periode == parsed_date.month,
            TimSiaga.tahun_periode == parsed_date.year,
            TimSiaga.kode_shift == shift,
            TimSiaga.is_aktif.is_(True),
            TimSiagaAnggota.is_aktif.is_(True),
        )
        .all()
    )

    if not rows:
        return jsonify({'success': False, 'message': 'Tidak ada data piket siaga.'}), 404

    wilayah_map = {}
    for ag, tim, unit, pegawai in rows:
        wilayah = unit.nama_unit or 'Tidak Diketahui'
        wilayah_map.setdefault(wilayah, []).append({
            'nama': pegawai.nama,
            'no_telp': (pegawai.no_telp or '-') if is_logged_in else '-',
            'fungsional': ag.fungsional or '',
        })

    data = [{'wilayah': w, 'anggota': a} for w, a in wilayah_map.items()]
    return jsonify({'success': True, 'periode': tanggal, 'shift': shift, 'data': data})


def get_pelanggaran_disiplin():
    """Mengambil ringkasan pelanggaran disiplin pegawai berdasarkan rekap absensi dan aturan potongan."""
    try:
        results = (
            db.session.query(
                Pegawai.nama,
                func.sum(Absensi.total_tlm_menit).label('sum_tlm'),
                func.sum(Absensi.total_psw_menit).label('sum_psw'),
                func.max(Absensi.tingkat_tlm).label('max_tingkat_tlm'),
                func.max(AturanPotongan.tingkat).label('pot_tingkat'),
                func.max(AturanPotongan.tindakan).label('pot_tindakan'),
                func.max(AturanPotongan.nama_potongan).label('pot_nama'),
                func.max(AturanPotongan.persen_pot).label('pot_persen'),
                func.max(AturanPotongan.durasi_pot).label('pot_durasi'),
                func.max(AturanPotongan.satuan_durasi).label('pot_satuan'),
            )
            .select_from(Absensi)
            .join(Pegawai, Absensi.pegawai_id == Pegawai.id)
            .outerjoin(AturanPotongan, Absensi.potongan_tlm_id == AturanPotongan.id)
            .filter(or_(Absensi.total_tlm_menit > 0, Absensi.total_psw_menit > 0))
            .group_by(Pegawai.id, Pegawai.nama)
            .order_by(func.sum(Absensi.total_tlm_menit).desc())
            .all()
        )

        if not results:
            return jsonify({'success': False, 'message': 'Tidak ada data pelanggaran disiplin.'}), 404

        data = []
        for i, row in enumerate(results, 1):
            tingkat_raw = (row.pot_tingkat or row.max_tingkat_tlm or '').strip().upper()
            if 'HDB' in tingkat_raw or 'BERAT' in tingkat_raw:
                kategori = 'Hukuman Disiplin Berat'
            elif 'HDS' in tingkat_raw or 'SEDANG' in tingkat_raw:
                kategori = 'Hukuman Disiplin Sedang'
            else:
                kategori = 'Hukuman Disiplin Ringan'

            total_menit = int((row.sum_tlm or 0) + (row.sum_psw or 0))
            hari = max(1, total_menit // 480) if total_menit > 0 else 0

            if row.pot_durasi and row.pot_durasi > 0:
                lama_pot = f"{int(row.pot_durasi)} {(row.pot_satuan or 'Bulan').strip()}"
            else:
                lama_pot = '0'

            data.append({
                'no': i,
                'nama': row.nama or '-',
                'hari': hari,
                'kategori': kategori,
                'jenis': row.pot_tindakan or row.pot_nama or '-',
                'potongan': int(float(row.pot_persen or 0)),
                'lama_pot': lama_pot,
            })

        return jsonify({'success': True, 'data': data})
    except Exception as e:
        return safe_error_response('Gagal memuat data pelanggaran disiplin.', 500, exc=e, key='message')


def get_info_absensi_kantor():
    """Ringkasan kehadiran pegawai terbaru per unit kerja untuk modal INFORMASI."""
    try:
        latest_date = db.session.query(func.max(Absensi.tgl_kerja)).scalar()
        if not latest_date:
            return jsonify({'success': True, 'tanggal': '-', 'data': []})

        rows = (
            db.session.query(
                UnitKerja.nama_unit,
                func.count(Absensi.id).label('total'),
                func.sum(db.case((Absensi.total_tlm_menit > 0, 1), else_=0)).label('tlm'),
                func.sum(db.case((Absensi.total_psw_menit < 0, 1), else_=0)).label('psw'),
                func.sum(db.case((func.upper(Absensi.transaksi_in) == 'SAKIT', 1), else_=0)).label('sakit'),
                func.sum(db.case((func.upper(Absensi.transaksi_in) == 'CUTI', 1), else_=0)).label('cuti'),
                func.sum(db.case((func.upper(Absensi.transaksi_in) == 'DINASLUAR', 1), else_=0)).label('dl'),
                func.sum(db.case((func.upper(Absensi.transaksi_in) == 'ALPA', 1), else_=0)).label('alpa'),
            )
            .select_from(Absensi)
            .join(Pegawai, Absensi.pegawai_id == Pegawai.id)
            .join(UnitKerja, Pegawai.unit_kerja_id == UnitKerja.id)
            .filter(Absensi.tgl_kerja == latest_date)
            .group_by(UnitKerja.id, UnitKerja.nama_unit)
            .order_by(UnitKerja.nama_unit.asc())
            .all()
        )
        data = [
            {
                'unit_kerja': r.nama_unit,
                'total': int(r.total or 0),
                'tlm': int(r.tlm or 0),
                'psw': int(r.psw or 0),
                'sakit': int(r.sakit or 0),
                'cuti': int(r.cuti or 0),
                'dl': int(r.dl or 0),
                'alpa': int(r.alpa or 0),
            }
            for r in rows
        ]
        return jsonify({'success': True, 'tanggal': latest_date.isoformat(), 'data': data})
    except Exception as e:
        return safe_error_response('Gagal memuat rekap absensi kantor.', 500, exc=e, key='message')


def _get_rekap_dl(sub_jenis):
    rows = (
        db.session.query(KetidakhadiranDinas, Pegawai, Sprin)
        .join(Pegawai, KetidakhadiranDinas.pegawai_id == Pegawai.id)
        .outerjoin(Sprin, KetidakhadiranDinas.sprin_id == Sprin.id)
        .filter(
            KetidakhadiranDinas.kategori == 'DinasLuar',
            KetidakhadiranDinas.sub_jenis == sub_jenis,
        )
        .order_by(KetidakhadiranDinas.tgl_awal.desc())
        .limit(100)
        .all()
    )
    return [
        {
            'no': i,
            'no_surat': kd.no_surat or (sp.no_sprin if sp else '-'),
            'nama': peg.nama,
            'nip': peg.nip,
            'tgl_awal': kd.tgl_awal.isoformat() if kd.tgl_awal else '-',
            'tgl_akhir': kd.tgl_akhir.isoformat() if kd.tgl_akhir else '-',
            'penempatan': kd.penempatan or '-',
            'keterangan': kd.keterangan or '-',
        }
        for i, (kd, peg, sp) in enumerate(rows, 1)
    ]


def get_info_rekap_dl_operasi():
    try:
        return jsonify({'success': True, 'data': _get_rekap_dl('OP')})
    except Exception as e:
        return safe_error_response('Gagal memuat rekap dinas luar operasi.', 500, exc=e, key='message')


def get_info_rekap_dl_pelatihan():
    try:
        return jsonify({'success': True, 'data': _get_rekap_dl('PL')})
    except Exception as e:
        return safe_error_response('Gagal memuat rekap dinas luar pelatihan.', 500, exc=e, key='message')


def get_info_resume_skp():
    try:
        rows = (
            db.session.query(SkpPegawai, Pegawai)
            .join(Pegawai, SkpPegawai.pegawai_id == Pegawai.id)
            .order_by(SkpPegawai.tahun.desc(), Pegawai.nama.asc())
            .limit(100)
            .all()
        )
        data = [
            {
                'no': i,
                'nip': peg.nip,
                'nama': peg.nama,
                'tahun': skp.tahun,
                'status': skp.status,
                'nilai_akhir': float(skp.target_mutu) if skp.target_mutu is not None else 0.0,
                'target_ak': float(skp.target_ak) if skp.target_ak is not None else 0.0,
            }
            for i, (skp, peg) in enumerate(rows, 1)
        ]
        return jsonify({'success': True, 'data': data})
    except Exception as e:
        return safe_error_response('Gagal memuat resume SKP.', 500, exc=e, key='message')


def get_info_pegawai_login():
    try:
        rows = (
            db.session.query(User, Pegawai, UnitKerja)
            .outerjoin(Pegawai, User.pegawai_id == Pegawai.id)
            .outerjoin(UnitKerja, Pegawai.unit_kerja_id == UnitKerja.id)
            .filter(User.is_active.is_(True))
            .order_by(User.last_login_at.is_(None).asc(), User.last_login_at.desc())
            .limit(100)
            .all()
        )
        data = [
            {
                'no': i,
                'username': u.username,
                'nama': p.nama if p else 'Administrator Sistem',
                'unit_kerja': unit.nama_unit if unit else '-',
                'last_login': u.last_login_at.strftime('%Y-%m-%d %H:%M:%S') if u.last_login_at else 'Belum pernah login',
            }
            for i, (u, p, unit) in enumerate(rows, 1)
        ]
        return jsonify({'success': True, 'data': data})
    except Exception as e:
        return safe_error_response('Gagal memuat daftar pegawai login.', 500, exc=e, key='message')
