# controllers/dashboard_2HomeController.py
from collections import defaultdict
from datetime import date, timedelta
from flask import jsonify, render_template, request
from app import db
from app.models.organisasi import UnitKerja
from app.models.siaga import JadwalSiaga
from app.utils.security import safe_error_response
from app.services.datetime_service import jakarta_today


def dashboard_tim_siaga():
    """Render halaman dashboard tim siaga dengan unit kerja aktif."""
    unit_kerja_list = UnitKerja.query.filter_by(is_aktif=True).order_by(
        UnitKerja.urut_report.asc(), UnitKerja.nama_unit.asc()
    ).all()
    return render_template(
        'pages/dashboard_2/Dashboard_Piket_Siaga.html',
        unit_kerja_list=unit_kerja_list,
    )


def api_dashboard_piket_siaga_matrix():
    """Matriks kehadiran piket siaga dinamis per tanggal, shift, dan unit kerja."""
    try:
        periode = (request.args.get('periode') or jakarta_today().strftime('%Y-%m')).strip()
        try:
            tahun, bulan = map(int, periode.split('-'))
            tgl_awal = date(tahun, bulan, 1)
            tgl_akhir = (date(tahun + 1, 1, 1) if bulan == 12 else date(tahun, bulan + 1, 1)) - timedelta(days=1)
        except ValueError:
            return jsonify({'success': False, 'error': 'Format periode harus YYYY-MM'}), 400

        units = UnitKerja.query.filter_by(is_aktif=True).order_by(
            UnitKerja.urut_report.asc(), UnitKerja.nama_unit.asc()
        ).all()

        rows = (
            JadwalSiaga.query.filter(
                JadwalSiaga.tgl_siaga.between(tgl_awal, tgl_akhir),
                JadwalSiaga.status_code != 0,
            )
            .order_by(JadwalSiaga.tgl_siaga.asc(), JadwalSiaga.kode_shift.asc())
            .all()
        )

        # Group by (date, shift, unit_id) -> [total, hadir]
        agg = defaultdict(lambda: [0, 0])
        dates_set = set()
        shifts_set = set()
        for r in rows:
            d_str = r.tgl_siaga.strftime('%d/%m/%Y')
            dates_set.add((r.tgl_siaga, d_str))
            shifts_set.add(r.kode_shift or '1')
            cell = agg[(r.tgl_siaga, r.kode_shift or '1', r.unit_kerja_id)]
            cell[0] += 1
            if r.status_code == 3 or r.hadir_shift_1 or r.hadir_shift_2:
                cell[1] += 1

        shifts = sorted(shifts_set) if shifts_set else ['1', '2']
        sorted_dates = sorted(dates_set, key=lambda x: x[0])

        summary = {'komplit': 0, 'sebagian': 0, 'belum': 0}
        matrix = []
        for d_obj, d_str in sorted_dates:
            for sh in shifts:
                cells = {}
                for u in units:
                    tot, had = agg.get((d_obj, sh, u.id), [0, 0])
                    if tot == 0:
                        st = 'none'
                    elif had >= tot:
                        st = 'success'
                        summary['komplit'] += 1
                    elif had > 0:
                        st = 'warning'
                        summary['sebagian'] += 1
                    else:
                        st = 'danger'
                        summary['belum'] += 1
                    cells[str(u.id)] = {'status': st, 'hadir': had, 'total': tot}
                matrix.append({
                    'tanggal': d_str,
                    'tanggal_iso': d_obj.isoformat(),
                    'shift': sh,
                    'cells': cells,
                })

        return jsonify({
            'success': True,
            'periode': periode,
            'units': [{'id': u.id, 'nama': u.nama_unit} for u in units],
            'shifts': shifts,
            'summary': summary,
            'rows': matrix,
        })
    except Exception as e:
        return safe_error_response('Gagal memuat matriks piket siaga.', 500, exc=e)
