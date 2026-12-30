from collections import defaultdict
from datetime import date, datetime, timedelta
from flask import render_template, request
from sqlalchemy import and_, or_
from app import db
from app.models.organisasi import Pegawai, MasterGolongan
from app.models.master_absensi import Kalender, AturanPotongan
from app.models.absensi import Absensi
from app.services.datetime_service import jakarta_today


def _parse_tahun_param():
    tahun_str = request.args.get('tahun', str(jakarta_today().year))
    try:
        return int(tahun_str)
    except ValueError:
        return jakarta_today().year


def dashboard_pelanggaran():
    tahun = _parse_tahun_param()
    data_pelanggaran = _get_data_pelanggaran(tahun)
    return render_template(
        'pages/dashboard_1/Dashboard Pelanggaran.html',
        data_pelanggaran=data_pelanggaran,
        selected_year=tahun,
    )


def _get_data_pelanggaran(tahun=None):
    try:
        if tahun is None:
            tahun = jakarta_today().year

        x_tgl_awal = date(tahun, 1, 1)
        today = jakarta_today()
        x_tgl_akhir = (today - timedelta(days=1)) if tahun == today.year else date(tahun, 12, 31)

        kalender_rows = (
            Kalender.query.filter(
                Kalender.tgl_kerja.between(x_tgl_awal, x_tgl_akhir),
                Kalender.is_libur.is_(False),
            ).all()
        )
        default_tgl_kerja = len(kalender_rows)

        absensi_rows = (
            db.session.query(Absensi, Pegawai)
            .join(Pegawai, Absensi.pegawai_id == Pegawai.id)
            .join(Kalender, Absensi.tgl_kerja == Kalender.tgl_kerja)
            .filter(
                Absensi.tgl_kerja.between(x_tgl_awal, x_tgl_akhir),
                Kalender.is_libur.is_(False),
                Pegawai.is_vip.is_(False),
                Pegawai.status_aktif_pegawai.is_(True),
            )
            .all()
        )

        pegawai_list = (
            Pegawai.query.filter(
                Pegawai.is_vip.is_(False),
                Pegawai.status_aktif_pegawai.is_(True),
                Pegawai.golongan_id.isnot(None),
                or_(
                    and_(Pegawai.tgl_masuk <= x_tgl_akhir, Pegawai.is_keluar.is_(False)),
                    and_(
                        Pegawai.is_keluar.is_(True),
                        Pegawai.tgl_keluar >= x_tgl_akhir,
                        Pegawai.tgl_masuk <= x_tgl_akhir,
                    ),
                ),
            ).all()
        )

        potongan_list = (
            AturanPotongan.query.filter(
                AturanPotongan.kategori == 'HUKUMAN',
                AturanPotongan.tgl_mulai <= x_tgl_akhir,
            ).all()
        )

        absensi_dict = defaultdict(list)
        for a, _p in absensi_rows:
            absensi_dict[a.pegawai_id].append(a)

        dtresult = []
        for peg in pegawai_list:
            abs_list = absensi_dict.get(peg.id, [])

            tot_tlma = sum(
                a.awal_tlm_menit or 0
                for a in abs_list
                if a.tingkat_tlm in ('TLM-1', 'TLM-2', 'TLM-3', 'TLM-4')
                and not a.pendukung_in
                and a.transaksi_in in ('LogFP', 'Manual', '-', 'IN NonFP')
            )
            tot_pswa = sum(
                abs(a.total_psw_menit or 0)
                for a in abs_list
                if a.tingkat_psw in ('PSW-1', 'PSW-2', 'PSW-3', 'PSW-4')
                and not a.pendukung_out
                and a.transaksi_out in ('LogFP', 'Manual', '-', 'OUT NonFP')
            )
            sakit_a = sum(
                1
                for a in abs_list
                if a.transaksi_in and a.transaksi_in.strip().upper() == 'SAKIT' and not a.pendukung_in
            )
            alpa_a = sum(
                1
                for a in abs_list
                if a.transaksi_in and a.transaksi_in.strip().upper() == 'ALPA' and not a.pendukung_in
            )

            tgl_masuk = peg.tgl_masuk
            if tgl_masuk and tgl_masuk > x_tgl_awal:
                xn_tgl_kerja = len([k for k in kalender_rows if k.tgl_kerja > tgl_masuk])
            else:
                xn_tgl_kerja = default_tgl_kerja

            # Gunakan alpa eksplisit jika absensi sudah tercatat; fallback ke selisih hari kerja hanya bila ada data
            belum_tercatat = max(0, xn_tgl_kerja - len(abs_list)) if abs_list else 0
            tdk_masuk = alpa_a + belum_tercatat

            grand_tot = tot_pswa + tot_tlma + (sakit_a * 60 * 8) + (tdk_masuk * 60 * 8)
            tot_hr = grand_tot // (60 * 8)

            if tot_hr > 4:
                dtresult.append({'nip': peg.nip, 'nama': peg.nama, 'hari': int(tot_hr)})

        dtresult.sort(key=lambda x: x['hari'], reverse=True)

        data = []
        no = 1
        for row in dtresult:
            hari = row['hari']
            hukuman = None
            for pot in potongan_list:
                if pot.range_awal <= hari <= pot.range_akhir:
                    hukuman = pot
                    break

            if hukuman:
                tingkat = (hukuman.tingkat or '').strip().upper()
                if 'HDB' in tingkat:
                    kategori = 'Hukuman Disiplin Berat'
                    row_class = 'alert-error'
                elif 'HDS' in tingkat:
                    kategori = 'Hukuman Disiplin Sedang'
                    row_class = 'bg-orange-active'
                else:
                    kategori = 'Hukuman Disiplin Ringan'
                    row_class = 'bg-yellow-gradient'

                if float(hukuman.persen_pot or 0) == 100:
                    durasi_pot = hukuman.satuan_durasi or ''
                else:
                    durasi_pot = f'{int(hukuman.durasi_pot or 0)} {hukuman.satuan_durasi or ""}'.strip()

                data.append({
                    'no': no,
                    'nama': row['nama'],
                    'hari': hari,
                    'kategori': kategori,
                    'jenis': hukuman.tindakan or hukuman.nama_potongan or '-',
                    'potongan': int(float(hukuman.persen_pot or 0)),
                    'lama_pot': durasi_pot,
                    'row_class': row_class,
                })
                no += 1

        return data
    except Exception:
        current_app.logger.exception('Terjadi kesalahan pada dashboard_1HomeController')
        return []


def _parse_tanggal(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return None


def dashboard_pensiun():
    tahun = _parse_tahun_param()
    data_pensiun = _get_data_pensiun(tahun=tahun)
    return render_template(
        'pages/dashboard_1/Dashboard Pensiun.html',
        data_pensiun=data_pensiun,
        selected_year=tahun,
    )


def _get_data_pensiun(tahun=None, batas_usia_minimal=57):
    try:
        results = Pegawai.query.filter(
            Pegawai.tgl_lahir.isnot(None),
            Pegawai.is_keluar.is_(False),
            Pegawai.status_aktif_pegawai.is_(True),
            Pegawai.golongan_id.isnot(None),
        ).all()

        if tahun is None:
            tahun = jakarta_today().year
        today = jakarta_today()
        x_tgl_jalan = (
            date(today.year, today.month, 1) - timedelta(days=1)
            if tahun == today.year
            else date(tahun, 12, 31)
        )

        data = []
        for pegawai in results:
            tgl_lahir = None
            if pegawai.nip and len(pegawai.nip) >= 8 and pegawai.nip[:8].isdigit():
                try:
                    tgl_lahir = datetime.strptime(pegawai.nip[:8], '%Y%m%d').date()
                except ValueError:
                    tgl_lahir = None
            if tgl_lahir is None:
                tgl_lahir = _parse_tanggal(pegawai.tgl_lahir)
            if tgl_lahir is None:
                continue

            umur_str = _hitung_rentang(tgl_lahir, x_tgl_jalan)
            parts = umur_str.replace('t', '').replace('b', '').replace('h', '').split(',')
            thn_umur = int(parts[0].strip()) if parts else 0

            if thn_umur >= batas_usia_minimal:
                data.append({
                    'no': 0,
                    'nip': pegawai.nip,
                    'nama': pegawai.nama,
                    'tgl_lahir': tgl_lahir,
                    'tgl_lahir_str': tgl_lahir.strftime('%Y.%m.%d'),
                    'umur': thn_umur,
                })

        data.sort(key=lambda x: x['umur'], reverse=True)
        for i, row in enumerate(data, 1):
            row['no'] = i
        return data
    except Exception:
        current_app.logger.exception('Terjadi kesalahan pada dashboard_1HomeController')
        return []


def dashboard_pangkat():
    tahun = _parse_tahun_param()
    data_pangkat = _get_data_pangkat(tahun=tahun)
    return render_template(
        'pages/dashboard_1/Dashboard Pangkat.html',
        data_pangkat=data_pangkat,
        selected_year=tahun,
    )


def _get_data_pangkat(tahun=None):
    try:
        results = (
            db.session.query(Pegawai, MasterGolongan)
            .join(MasterGolongan, Pegawai.golongan_id == MasterGolongan.id)
            .filter(
                Pegawai.tmt_pangkat.isnot(None),
                Pegawai.tmt_pangkat != date(1900, 1, 1),
                Pegawai.is_keluar.is_(False),
                Pegawai.status_aktif_pegawai.is_(True),
            )
            .order_by(Pegawai.tmt_pangkat.asc())
            .all()
        )

        if tahun is None:
            tahun = jakarta_today().year
        x_tgl_jalan_kgb = date(tahun, 1, 1)

        data = []
        for pegawai, golongan in results:
            tmt = _parse_tanggal(pegawai.tmt_pangkat)
            if tmt is None:
                continue

            rentang = _hitung_rentang(tmt, x_tgl_jalan_kgb)
            parts = rentang.replace('t', '').replace('b', '').replace('h', '').split(',')
            thn_pangkat = int(parts[0].strip()) if len(parts) > 0 else 0
            bln_pangkat = int(parts[1].strip()) if len(parts) > 1 else 0

            if thn_pangkat > 3 or (thn_pangkat == 3 and bln_pangkat >= 6):
                data.append({
                    'no': 0,
                    'nip': pegawai.nip,
                    'nama': pegawai.nama,
                    'tmt_pangkat': tmt.strftime('%Y.%m.%d'),
                    'gol': golongan.kode_gol if golongan else '-',
                    'rentang': rentang,
                })

        data.sort(key=lambda x: x['tmt_pangkat'])
        for i, row in enumerate(data, 1):
            row['no'] = i
        return data
    except Exception:
        current_app.logger.exception('Terjadi kesalahan pada dashboard_1HomeController')
        return []


def _hitung_rentang(tmt_pangkat, sampai_tanggal):
    if not tmt_pangkat:
        return '-'
    tahun = sampai_tanggal.year - tmt_pangkat.year
    bulan = sampai_tanggal.month - tmt_pangkat.month
    hari = sampai_tanggal.day - tmt_pangkat.day

    if hari < 0:
        bulan -= 1
        bulan_sebelumnya = sampai_tanggal.month - 1 or 12
        tahun_bulan_sebelumnya = sampai_tanggal.year if sampai_tanggal.month > 1 else sampai_tanggal.year - 1
        hari += _hari_dalam_bulan(tahun_bulan_sebelumnya, bulan_sebelumnya)

    if bulan < 0:
        tahun -= 1
        bulan += 12

    return f'{tahun}t, {bulan}b, {hari}h'


def _hari_dalam_bulan(tahun, bulan):
    next_month = date(tahun + 1, 1, 1) if bulan == 12 else date(tahun, bulan + 1, 1)
    return (next_month - date(tahun, bulan, 1)).days


def dashboard_kgb():
    tahun = _parse_tahun_param()
    data_kgb = _get_data_kgb(tahun=tahun)
    return render_template(
        'pages/dashboard_1/Dashboard KGB.html',
        data_kgb=data_kgb,
        selected_year=tahun,
    )


def _get_data_kgb(tahun=None, siklus_tahun=2):
    try:
        results = Pegawai.query.filter(
            Pegawai.tmt_cpns.isnot(None),
            Pegawai.is_keluar.is_(False),
            Pegawai.status_aktif_pegawai.is_(True),
            Pegawai.golongan_id.isnot(None),
            Pegawai.gol_recruit.isnot(None),
            Pegawai.gol_recruit != '-',
        ).all()

        if tahun is None:
            tahun = jakarta_today().year
        today = jakarta_today()
        x_tgl_jalan_kgb = date(tahun, today.month, 1) if tahun == today.year else date(tahun, 1, 1)

        data = []
        for pegawai in results:
            tmt_cpns = _parse_tanggal(pegawai.tmt_cpns)
            tmt_pns = _parse_tanggal(pegawai.tmt_pns)
            if tmt_cpns is None:
                continue

            tgl_kgb_berikutnya = _hitung_tanggal_kgb_berikutnya(tmt_cpns, x_tgl_jalan_kgb, siklus_tahun)
            rentang = _hitung_rentang(x_tgl_jalan_kgb, tgl_kgb_berikutnya)
            parts = rentang.replace('t', '').replace('b', '').replace('h', '').split(',')
            thn_kgb = int(parts[0].strip()) if len(parts) > 0 else 0
            bln_kgb = int(parts[1].strip()) if len(parts) > 1 else 0

            if thn_kgb == 0 and bln_kgb <= 3:
                data.append({
                    'no': 0,
                    'nip': pegawai.nip,
                    'nama': pegawai.nama,
                    'tmt_cpns': tmt_cpns.strftime('%Y.%m.%d'),
                    'tmt_pns': tmt_pns.strftime('%Y.%m.%d') if tmt_pns else '-',
                    'gol_recruit': pegawai.gol_recruit or '-',
                    'tgl_kgb_berikutnya': tgl_kgb_berikutnya,
                    'rentang': rentang,
                })

        data.sort(key=lambda x: x['tgl_kgb_berikutnya'])
        for i, row in enumerate(data, 1):
            row['no'] = i
        return data
    except Exception:
        current_app.logger.exception('Terjadi kesalahan pada dashboard_1HomeController')
        return []


def _hitung_tanggal_kgb_berikutnya(tmt_pns, sampai_tanggal, siklus_tahun=2):
    tahun_berjalan = tmt_pns.year
    tanggal_kgb = tmt_pns
    while tanggal_kgb < sampai_tanggal:
        tahun_berjalan += siklus_tahun
        try:
            tanggal_kgb = tanggal_kgb.replace(year=tahun_berjalan)
        except ValueError:
            tanggal_kgb = tanggal_kgb.replace(year=tahun_berjalan, day=28)
    return tanggal_kgb


def dashboard_trt():
    return render_template('pages/dashboard_1/Dashboard TRT.html')


def api_dashboard_trt():
    """Ringkasan Tunjangan Kinerja / Potongan per pegawai berdasarkan bulan (YYYY-MM)."""
    from flask import jsonify
    from app.models.organisasi import MasterTunkinClass

    periode = (request.args.get('periode') or jakarta_today().strftime('%Y-%m')).strip()
    try:
        tahun, bulan = map(int, periode.split('-'))
        tgl_awal = date(tahun, bulan, 1)
        tgl_akhir = (date(tahun + 1, 1, 1) if bulan == 12 else date(tahun, bulan + 1, 1)) - timedelta(days=1)
    except ValueError:
        return jsonify({'success': False, 'message': 'Format periode harus YYYY-MM.', 'data': []}), 400

    class_map = {}
    for tc in (
        MasterTunkinClass.query.filter(MasterTunkinClass.tgl_mulai <= tgl_akhir)
        .order_by(MasterTunkinClass.tgl_mulai.desc())
        .all()
    ):
        class_map.setdefault(tc.class_level, float(tc.nominal_tunjangan or 0))

    abs_rows = (
        db.session.query(
            Absensi.pegawai_id,
            db.func.sum(Absensi.persen_pot_tlm).label('pot_tlm'),
            db.func.sum(Absensi.persen_pot_psw).label('pot_psw'),
            db.func.count(Absensi.id).label('jml_hari'),
        )
        .filter(Absensi.tgl_kerja.between(tgl_awal, tgl_akhir))
        .group_by(Absensi.pegawai_id)
        .all()
    )
    abs_map = {r.pegawai_id: r for r in abs_rows}

    pegawai_list = Pegawai.query.filter(
        Pegawai.is_keluar.is_(False),
        Pegawai.status_aktif_pegawai.is_(True),
    ).order_by(Pegawai.nama.asc()).all()

    data = []
    for i, peg in enumerate(pegawai_list, 1):
        tunkin = class_map.get(peg.class_level, 0.0)
        ab = abs_map.get(peg.id)
        pot_pct = round(float((ab.pot_tlm or 0) + (ab.pot_psw or 0)) if ab else 0.0, 2)
        pot_pct = min(100.0, pot_pct)
        nilai_pot = round(tunkin * (pot_pct / 100.0), 2)
        data.append({
            'no': i,
            'nip': peg.nip,
            'nama': peg.nama,
            'class_level': peg.class_level or '-',
            'jml_hari': int(ab.jml_hari) if ab else 0,
            'tunjangan': tunkin,
            'persen_pot': pot_pct,
            'nilai_pot': nilai_pot,
            'bersih': round(tunkin - nilai_pot, 2),
        })

    return jsonify({'success': True, 'periode': periode, 'data': data})
