# controllers/dashboard_3HomeController.py
from datetime import date, timedelta
from flask import jsonify, render_template, request, session
from app import db
from app.models.absensi import Absensi, KetidakhadiranDinas
from app.models.kinerja import BukuHarian, SkpPegawai
from app.models.organisasi import Pegawai
from app.models.siaga import JadwalSiaga
from app.utils.security import safe_error_response
from app.services.datetime_service import jakarta_today


def get_active_pegawai():
    """Ambil objek Pegawai aktif dan Atasannya dari session['nip']."""
    nip = session.get('nip')
    if not nip:
        return None, None
    peg = Pegawai.query.filter_by(nip=nip).first()
    atasan = Pegawai.query.filter_by(nip=peg.nip_atasan).first() if (peg and peg.nip_atasan) else None
    return peg, atasan


def dashboard_kinerja():
    """Render halaman Dashboard Kinerja dengan identitas user aktif dari DB."""
    peg, atasan = get_active_pegawai()
    return render_template(
        'pages/dashboard_3/Dashboard_Kinerja.html',
        pegawai=peg,
        atasan=atasan,
    )


def api_kinerja_dashboard_summary():
    """Statistik kinerja, grafik absensi 15 hari terakhir, dan aktivitas terbaru user aktif."""
    try:
        peg, atasan = get_active_pegawai()
        today = jakarta_today()
        start_15 = today - timedelta(days=14)
        start_month = date(today.year, today.month, 1)

        if not peg:
            return jsonify({
                'success': True,
                'has_pegawai': False,
                'identitas': {
                    'nip': session.get('nip', '-'),
                    'nama': session.get('nama', 'Administrator'),
                    'jabatan': session.get('jabatan', '-'),
                    'unit_kerja': '-',
                    'atasan': '-',
                },
                'kpi': {'hadir_bulan': 0, 'skp_count': 0, 'buku_harian_approved': 0, 'piket_bulan': 0},
                'chart': {'labels': [], 'tlm': [], 'psw': [], 'hadir': []},
                'recent_activities': [],
            })

        abs_15 = (
            Absensi.query.filter(
                Absensi.pegawai_id == peg.id,
                Absensi.tgl_kerja.between(start_15, today),
            )
            .order_by(Absensi.tgl_kerja.asc())
            .all()
        )
        abs_map = {a.tgl_kerja: a for a in abs_15}
        labels, tlm_series, psw_series, hadir_series = [], [], [], []
        cur = start_15
        while cur <= today:
            a = abs_map.get(cur)
            labels.append(cur.strftime('%d %b'))
            tlm_series.append(int(a.total_tlm_menit or 0) if a else 0)
            psw_series.append(abs(int(a.total_psw_menit or 0)) if (a and (a.total_psw_menit or 0) < 0) else 0)
            hadir_series.append(1 if (a and a.jam_masuk) else 0)
            cur += timedelta(days=1)

        hadir_bulan = Absensi.query.filter(
            Absensi.pegawai_id == peg.id,
            Absensi.tgl_kerja >= start_month,
            Absensi.jam_masuk.isnot(None),
        ).count()
        skp_count = SkpPegawai.query.filter_by(pegawai_id=peg.id, tahun=today.year).count()
        bh_approved = BukuHarian.query.filter_by(pegawai_id=peg.id, status_approval='approved').count()
        piket_bulan = JadwalSiaga.query.filter(
            JadwalSiaga.pegawai_id == peg.id,
            JadwalSiaga.tgl_siaga >= start_month,
            JadwalSiaga.status_code != 0,
        ).count()

        recent_bh = (
            BukuHarian.query.filter_by(pegawai_id=peg.id)
            .order_by(BukuHarian.tgl_kegiatan.desc(), BukuHarian.id.desc())
            .limit(10)
            .all()
        )

        return jsonify({
            'success': True,
            'has_pegawai': True,
            'identitas': {
                'nip': peg.nip,
                'nama': peg.nama,
                'jabatan': peg.jabatan_ref.nama_jabatan if peg.jabatan_ref else '-',
                'unit_kerja': peg.unit_kerja.nama_unit if peg.unit_kerja else '-',
                'golongan': f'{peg.golongan_ref.kode_gol} - {peg.golongan_ref.pangkat}' if peg.golongan_ref else '-',
                'atasan': f'{atasan.nama} ({atasan.nip})' if atasan else '-',
            },
            'kpi': {
                'hadir_bulan': hadir_bulan,
                'skp_count': skp_count,
                'buku_harian_approved': bh_approved,
                'piket_bulan': piket_bulan,
            },
            'chart': {
                'labels': labels,
                'tlm': tlm_series,
                'psw': psw_series,
                'hadir': hadir_series,
            },
            'recent_activities': [
                {
                    'id': b.id,
                    'tanggal': b.tgl_kegiatan.isoformat() if b.tgl_kegiatan else '',
                    'unsur': b.unsur,
                    'deskripsi': b.deskripsi,
                    'qty': float(b.qty or 0),
                    'satuan': b.satuan_qty or '-',
                    'status': b.status_approval,
                }
                for b in recent_bh
            ],
        })
    except Exception as e:
        return safe_error_response('Gagal memuat ringkasan dashboard kinerja.', 500, exc=e)
