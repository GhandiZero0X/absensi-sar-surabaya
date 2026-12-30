from datetime import datetime
from flask import render_template, request, jsonify, session
from sqlalchemy import func, or_
from app import db
from app.models.organisasi import Pegawai, UnitKerja
from app.models.siaga import TimSiaga, TimSiagaAnggota
from app.models.absensi import Absensi
from app.models.master_absensi import AturanPotongan
from app.utils.security import safe_error_response


def home():
    from app.controllers.dashboard_1MediaInformasiController import (
        get_latest_running_text,
        get_hero_images,
    )

    running_text = get_latest_running_text() or 'Selamat Datang di Portal Internal Basarnas Surabaya'
    hero_images = get_hero_images()
    return render_template('index.html', running_text=running_text, hero_images=hero_images)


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
