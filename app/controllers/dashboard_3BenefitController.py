# controllers/dashboard_3BenefitController.py
from datetime import date, timedelta
from flask import jsonify, render_template, request
from app.controllers.dashboard_3HomeController import get_active_pegawai
from app.models.absensi import Absensi
from app.models.master_absensi import Kalender, MasterTunjangan
from app.models.organisasi import MasterTunkinClass
from app.utils.security import safe_error_response
from app.services.datetime_service import jakarta_today


def benefit_tunjangan_kinerja():
    peg, _ = get_active_pegawai()
    return render_template('pages/dashboard_3/Benefit_Tunjangan_Kinerja.html', pegawai=peg)


def benefit_rekap_uang_makan():
    peg, _ = get_active_pegawai()
    return render_template('pages/dashboard_3/Benefit_Rekap_Uang_Makan.html', pegawai=peg)


def _month_bounds(periode_str):
    tahun, bulan = map(int, periode_str.split('-'))
    tgl_awal = date(tahun, bulan, 1)
    tgl_akhir = (date(tahun + 1, 1, 1) if bulan == 12 else date(tahun, bulan + 1, 1)) - timedelta(days=1)
    return tgl_awal, tgl_akhir


def api_benefit_tunkin():
    try:
        peg, _ = get_active_pegawai()
        periode = (request.args.get('periode') or jakarta_today().strftime('%Y-%m')).strip()
        tgl_awal, tgl_akhir = _month_bounds(periode)
        if not peg:
            return jsonify({'success': True, 'periode': periode, 'summary': {'tunjangan': 0, 'persen_pot': 0, 'nilai_pot': 0, 'bersih': 0}, 'details': []})

        tc = (
            MasterTunkinClass.query.filter(
                MasterTunkinClass.class_level == peg.class_level,
                MasterTunkinClass.tgl_mulai <= tgl_akhir,
            )
            .order_by(MasterTunkinClass.tgl_mulai.desc())
            .first()
        )
        tunjangan = float(tc.nominal_tunjangan) if tc else 0.0

        abs_rows = (
            Absensi.query.filter(
                Absensi.pegawai_id == peg.id,
                Absensi.tgl_kerja.between(tgl_awal, tgl_akhir),
            )
            .order_by(Absensi.tgl_kerja.asc())
            .all()
        )
        total_pct = 0.0
        details = []
        for a in abs_rows:
            p_tlm = float(a.persen_pot_tlm or 0)
            p_psw = float(a.persen_pot_psw or 0)
            row_pct = p_tlm + p_psw
            total_pct += row_pct
            details.append({
                'tanggal': a.tgl_kerja.isoformat(),
                'jam_masuk': a.jam_masuk.strftime('%H:%M') if a.jam_masuk else '-',
                'jam_pulang': a.jam_pulang.strftime('%H:%M') if a.jam_pulang else '-',
                'tingkat_tlm': a.tingkat_tlm or '-',
                'tingkat_psw': a.tingkat_psw or '-',
                'persen_pot': round(row_pct, 2),
                'keterangan': a.ket_in or a.transaksi_in or '-',
            })

        total_pct = min(100.0, round(total_pct, 2))
        nilai_pot = round(tunjangan * (total_pct / 100.0), 2)
        return jsonify({
            'success': True,
            'periode': periode,
            'summary': {
                'class_level': peg.class_level or '-',
                'tunjangan': tunjangan,
                'persen_pot': total_pct,
                'nilai_pot': nilai_pot,
                'bersih': round(tunjangan - nilai_pot, 2),
            },
            'details': details,
        })
    except ValueError:
        return jsonify({'success': False, 'error': 'Format periode harus YYYY-MM.'}), 400
    except Exception as e:
        return safe_error_response('Gagal memuat rincian tunjangan kinerja.', 500, exc=e)


def api_benefit_uang_makan():
    try:
        peg, _ = get_active_pegawai()
        periode = (request.args.get('periode') or jakarta_today().strftime('%Y-%m')).strip()
        tgl_awal, tgl_akhir = _month_bounds(periode)
        if not peg:
            return jsonify({'success': True, 'periode': periode, 'summary': {'hari_hadir': 0, 'tarif': 0, 'total': 0}, 'details': []})

        tarif_row = (
            MasterTunjangan.query.filter(
                MasterTunjangan.jenis_tunjangan == 'U.Makan',
                MasterTunjangan.tgl_mulai <= tgl_akhir,
            )
            .order_by(MasterTunjangan.tgl_mulai.desc())
            .first()
        )
        tarif = float(tarif_row.nominal) if tarif_row else 35000.0

        abs_rows = (
            Absensi.query.filter(
                Absensi.pegawai_id == peg.id,
                Absensi.tgl_kerja.between(tgl_awal, tgl_akhir),
            )
            .order_by(Absensi.tgl_kerja.asc())
            .all()
        )
        hari_hadir = 0
        details = []
        for a in abs_rows:
            trx = (a.transaksi_in or '').strip().upper()
            eligible = bool(a.jam_masuk) and trx not in ('CUTI', 'SAKIT', 'ALPA', 'IJIN') and not (trx == 'DINASLUAR' and a.status_uang_makan)
            if eligible:
                hari_hadir += 1
            details.append({
                'tanggal': a.tgl_kerja.isoformat(),
                'jam_masuk': a.jam_masuk.strftime('%H:%M') if a.jam_masuk else '-',
                'jam_pulang': a.jam_pulang.strftime('%H:%M') if a.jam_pulang else '-',
                'status': 'Berhak Uang Makan' if eligible else 'Tidak Berhak',
                'nominal': tarif if eligible else 0,
            })

        return jsonify({
            'success': True,
            'periode': periode,
            'summary': {
                'hari_hadir': hari_hadir,
                'tarif': tarif,
                'total': round(hari_hadir * tarif, 2),
            },
            'details': details,
        })
    except ValueError:
        return jsonify({'success': False, 'error': 'Format periode harus YYYY-MM.'}), 400
    except Exception as e:
        return safe_error_response('Gagal memuat rekap uang makan.', 500, exc=e)
