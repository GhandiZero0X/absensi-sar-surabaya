from collections import defaultdict
from datetime import datetime, timedelta
from io import BytesIO
import pandas as pd
from flask import render_template, request, send_file
from openpyxl import Workbook
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from sqlalchemy.orm import joinedload

from app import db
from app.utils.security import sanitize_excel_cell


def _sanitize_workbook(wb):
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, str):
                    cell.value = sanitize_excel_cell(cell.value)

from app.models.absensi import Absensi, KetidakhadiranDinas, Lembur, LogFingerMentah
from app.models.master_absensi import AturanPotongan, Kalender, MasterTunjangan
from app.models.organisasi import MasterGolongan, MasterTunkinClass, Pegawai, UnitKerja


def _as_date(val):
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date()
    return val


def _unit_list_active():
    return UnitKerja.query.filter_by(is_aktif=True).order_by(
        UnitKerja.urut_report.asc(), UnitKerja.nama_unit.asc()
    ).all()


def _unit_names_str(unit_ids):
    return ', '.join(
        u.nama_unit for u in UnitKerja.query.filter(UnitKerja.id.in_(unit_ids)).all()
    )


def _try_add_logo(ws):
    try:
        img = XLImage('app/static/img/LogoSAR.png')
        img.width, img.height = 50, 50
        ws.add_image(img, 'A1')
    except Exception:
        try:
            img = XLImage('static/img/LogoSAR.png')
            img.width, img.height = 50, 50
            ws.add_image(img, 'A1')
        except Exception:
            pass


def _parse_bulan_range(bulan_str):
    tahun, bulan = map(int, bulan_str.split('-'))
    tgl_awal = datetime(tahun, bulan, 1).date()
    if bulan == 12:
        tgl_akhir = datetime(tahun + 1, 1, 1).date() - timedelta(days=1)
    else:
        tgl_akhir = datetime(tahun, bulan + 1, 1).date() - timedelta(days=1)
    return tgl_awal, tgl_akhir


# ==============================================================================
# LEMBUR UMUM
# ==============================================================================

def laporan_cetak_daftar_lembur_umum():
    return render_template(
        'pages/dashboard_1/Laporan Cetak Daftar Lembur Umum.html',
        unit_kerja_list=_unit_list_active(),
    )


def export_rekap_daftar_lembur_umum():
    unit_list = request.form.getlist('unit_kerja[]')
    bulan_str = request.form.get('bulan', '')
    if not unit_list or not bulan_str:
        return {'error': 'Unit atau bulan kosong'}, 400
    try:
        unit_ids = [int(u) for u in unit_list]
    except ValueError:
        return {'error': 'Unit Kerja ID harus berupa angka'}, 400

    tgl_awal, tgl_akhir = _parse_bulan_range(bulan_str)

    rows = (
        db.session.query(Lembur, Pegawai)
        .join(Pegawai, Lembur.pegawai_id == Pegawai.id)
        .options(joinedload(Pegawai.golongan_ref))
        .filter(Lembur.tgl_kerja.between(tgl_awal, tgl_akhir))
        .filter(Pegawai.unit_kerja_id.in_(unit_ids))
        .order_by(Pegawai.nama.asc(), Lembur.tgl_kerja.asc())
        .all()
    )
    if not rows:
        return {'error': 'Data tidak ada'}, 400

    pegawai_list = sorted({p for _, p in rows}, key=lambda x: x.nama)
    kal_rows = Kalender.query.filter(Kalender.tgl_kerja.between(tgl_awal, tgl_akhir)).all()
    kal_map = {k.tgl_kerja: k.is_libur for k in kal_rows}

    tunjangan_list = (
        MasterTunjangan.query.filter(
            MasterTunjangan.activity == 'Piket siaga',
            MasterTunjangan.jenis_tunjangan.in_(['U.Makan', 'U.Lembur']),
            MasterTunjangan.tgl_mulai <= tgl_akhir,
        )
        .order_by(MasterTunjangan.tgl_mulai.desc())
        .all()
    )
    uang_lembur = next((float(t.nominal) for t in tunjangan_list if t.jenis_tunjangan == 'U.Lembur'), 0.0)
    uang_makan = next((float(t.nominal) for t in tunjangan_list if t.jenis_tunjangan == 'U.Makan'), 0.0)

    n_tgl = (tgl_akhir - tgl_awal).days + 1
    wb = Workbook()
    ws = wb.active
    ws.title = "Daftar Lembur"
    ws.sheet_properties.tabColor = "FF7B00"
    ws.page_setup.orientation = 'landscape'
    ws.page_setup.paperSize = ws.PAPERSIZE_A4

    coltgl = 5 + n_tgl - 1
    col_total = coltgl + 9
    _try_add_logo(ws)

    thin = Side(style='thin')
    border = Border(top=thin, left=thin, right=thin, bottom=thin)

    ws.merge_cells(start_row=2, start_column=4, end_row=2, end_column=col_total)
    ws.cell(row=2, column=4, value='DAFTAR LEMBUR UMUM').font = Font(bold=True, size=14)
    ws.cell(row=2, column=4).alignment = Alignment(horizontal='center')

    ws.merge_cells(start_row=3, start_column=4, end_row=3, end_column=col_total)
    ws.cell(row=3, column=4, value=f"Periode {tgl_awal:%d.%m.%Y} s/d {tgl_akhir:%d.%m.%Y}")
    ws.cell(row=3, column=4).alignment = Alignment(horizontal='center')

    ws.merge_cells('B5:B7')
    ws.cell(row=5, column=2, value='No').border = border
    ws.cell(row=5, column=2).alignment = Alignment(horizontal='center', vertical='center')
    ws.merge_cells('C5:C7')
    ws.cell(row=5, column=3, value='Nama').border = border
    ws.cell(row=5, column=3).alignment = Alignment(horizontal='center', vertical='center')
    ws.merge_cells('D5:D7')
    ws.cell(row=5, column=4, value='Gol').border = border
    ws.cell(row=5, column=4).alignment = Alignment(horizontal='center', vertical='center')

    ws.merge_cells(start_row=5, start_column=5, end_row=5, end_column=coltgl)
    ws.cell(row=5, column=5, value='Jumlah Jam Kegiatan Lembur Pada Tanggal').border = border
    ws.cell(row=5, column=5).alignment = Alignment(horizontal='center')

    for i in range(n_tgl):
        col = 5 + i
        hari = tgl_awal + timedelta(days=i)
        cell = ws.cell(row=6, column=col, value=hari.day)
        cell.border = border
        cell.alignment = Alignment(horizontal='center')
        if kal_map.get(hari, hari.weekday() >= 5):
            cell.font = Font(color='FF0000')

    summary_cols = {
        coltgl + 1: 'Jumlah Jam\nHari Kerja',
        coltgl + 2: 'Jumlah Jam\nHari Libur',
        coltgl + 3: 'Jumlah\nMakan Libur',
        coltgl + 4: 'Lembur',
        coltgl + 5: 'Makan Libur',
        coltgl + 6: 'Jumlah Dari\nKolom',
        coltgl + 7: 'Potongan\nPPH',
        coltgl + 8: 'Jumlah\nBersih',
        coltgl + 9: 'Tanda\nTangan',
    }
    for col, val in summary_cols.items():
        ws.merge_cells(start_row=5, start_column=col, end_row=7, end_column=col)
        c = ws.cell(row=5, column=col, value=val)
        c.border = border
        c.font = Font(bold=True)
        c.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)

    ws.column_dimensions['B'].width = 5
    ws.column_dimensions['C'].width = 30
    ws.column_dimensions['D'].width = 10
    for i in range(5, coltgl + 1):
        ws.column_dimensions[get_column_letter(i)].width = 5
    for i in range(coltgl + 1, col_total + 1):
        ws.column_dimensions[get_column_letter(i)].width = 12

    row = 8
    for no, peg in enumerate(pegawai_list, 1):
        lembur_by_date = {l.tgl_kerja: l for l, p in rows if p.id == peg.id}
        for r in (row, row + 1):
            for c in range(2, col_total + 1):
                ws.cell(row=r, column=c).border = border

        ws.cell(row=row, column=2, value=no)
        ws.cell(row=row, column=3, value=peg.nama)
        ws.cell(row=row + 1, column=3, value=peg.nip)
        ws.cell(row=row, column=4, value=peg.golongan_ref.kode_gol if peg.golongan_ref else '')

        tot_hk = tot_hl = tot_makan = 0.0
        for i in range(n_tgl):
            tgl_iter = tgl_awal + timedelta(days=i)
            is_libur = kal_map.get(tgl_iter, tgl_iter.weekday() >= 5)
            l_rec = lembur_by_date.get(tgl_iter)
            jam_lembur = 0.0
            if l_rec:
                j_in = l_rec.jam_baku_in or l_rec.jam_in
                j_out = l_rec.jam_baku_out or l_rec.jam_out
                if j_in and j_out:
                    delta = (j_out - j_in).total_seconds() / 3600.0
                    if delta > 0:
                        jam_lembur = delta
            if jam_lembur > 0:
                ws.cell(row=row, column=5 + i, value=round(jam_lembur, 1))
                tot_makan += 1
            if is_libur:
                tot_hl += jam_lembur
            else:
                tot_hk += jam_lembur

        tot_lembur_rp = (tot_hk + tot_hl) * uang_lembur
        tot_makan_rp = tot_makan * uang_makan
        total_bersih = tot_lembur_rp + tot_makan_rp

        ws.cell(row=row, column=coltgl + 1, value=round(tot_hk, 1))
        ws.cell(row=row, column=coltgl + 2, value=round(tot_hl, 1))
        ws.cell(row=row, column=coltgl + 3, value=int(tot_makan))
        ws.cell(row=row, column=coltgl + 4, value=tot_lembur_rp).number_format = '#,##0'
        ws.cell(row=row, column=coltgl + 5, value=tot_makan_rp).number_format = '#,##0'
        ws.cell(row=row, column=coltgl + 6, value=total_bersih).number_format = '#,##0'
        ws.cell(row=row, column=coltgl + 7, value=0).number_format = '#,##0'
        ws.cell(row=row, column=coltgl + 8, value=total_bersih).number_format = '#,##0'
        ws.cell(row=row, column=coltgl + 9, value=no)
        row += 2

    buf = BytesIO()
    _sanitize_workbook(wb)
    wb.save(buf)
    buf.seek(0)
    return send_file(
        buf,
        as_attachment=True,
        download_name=f"Daftar_Lembur_{tgl_awal:%Y%m}.xlsx",
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


def export_detail_jam_lembur_umum():
    unit_list = request.form.getlist('unit_kerja[]')
    bulan_str = request.form.get('bulan', '')
    if not unit_list or not bulan_str:
        return {'error': 'Unit atau bulan kosong'}, 400
    try:
        unit_ids = [int(u) for u in unit_list]
    except ValueError:
        return {'error': 'Unit Kerja ID harus berupa angka'}, 400

    tgl_awal, tgl_akhir = _parse_bulan_range(bulan_str)
    rows = (
        db.session.query(Lembur, Pegawai)
        .join(Pegawai, Lembur.pegawai_id == Pegawai.id)
        .options(joinedload(Pegawai.golongan_ref))
        .filter(Lembur.tgl_kerja.between(tgl_awal, tgl_akhir))
        .filter(Pegawai.unit_kerja_id.in_(unit_ids))
        .order_by(Pegawai.nama.asc(), Lembur.tgl_kerja.asc())
        .all()
    )
    if not rows:
        return {'error': 'Data tidak ada'}, 400

    n_tgl = (tgl_akhir - tgl_awal).days + 1
    pegawai_list = sorted({p for _, p in rows}, key=lambda x: x.nama)

    wb = Workbook()
    ws = wb.active
    ws.title = "Detail Lembur"
    ws.sheet_properties.tabColor = "FF7B00"
    ws.page_setup.orientation = 'landscape'
    _try_add_logo(ws)

    thin = Side(style='thin')
    border = Border(top=thin, left=thin, right=thin, bottom=thin)
    col_total = 5 + n_tgl - 1

    ws.merge_cells(start_row=2, start_column=4, end_row=2, end_column=col_total)
    ws.cell(row=2, column=4, value='DAFTAR DETAIL LEMBUR UMUM').font = Font(bold=True, size=12)
    ws.cell(row=2, column=4).alignment = Alignment(horizontal='center')
    ws.merge_cells(start_row=3, start_column=4, end_row=3, end_column=col_total)
    ws.cell(row=3, column=4, value=f"Periode {tgl_awal:%d.%m.%Y} s/d {tgl_akhir:%d.%m.%Y}")
    ws.cell(row=3, column=4).alignment = Alignment(horizontal='center')

    for col, val in {2: 'No', 3: 'Nama', 4: 'Gol', 5: 'Jumlah Jam Kegiatan Lembur Pada Tanggal'}.items():
        if col == 5:
            ws.merge_cells(start_row=5, start_column=5, end_row=5, end_column=col_total)
        c = ws.cell(row=5, column=col, value=val)
        c.border = border
        c.font = Font(bold=True)
        c.alignment = Alignment(horizontal='center', vertical='center')

    for i in range(n_tgl):
        c = ws.cell(row=6, column=5 + i, value=(tgl_awal + timedelta(days=i)).day)
        c.border = border
        c.alignment = Alignment(horizontal='center')

    ws.column_dimensions['B'].width = 5
    ws.column_dimensions['C'].width = 30
    ws.column_dimensions['D'].width = 10
    for i in range(5, col_total + 1):
        ws.column_dimensions[get_column_letter(i)].width = 12

    row = 7
    for no, peg in enumerate(pegawai_list, 1):
        for c in range(2, col_total + 1):
            ws.cell(row=row, column=c).border = border
        ws.cell(row=row, column=2, value=no)
        ws.cell(row=row, column=3, value=f"{peg.nama}\n{peg.nip}").alignment = Alignment(wrap_text=True)
        ws.cell(row=row, column=4, value=peg.golongan_ref.kode_gol if peg.golongan_ref else '')

        lembur_by_date = {l.tgl_kerja: l for l, p in rows if p.id == peg.id}
        for i in range(n_tgl):
            tgl_iter = tgl_awal + timedelta(days=i)
            l_rec = lembur_by_date.get(tgl_iter)
            if l_rec:
                j_in = l_rec.jam_in.strftime('%H:%M') if l_rec.jam_in else '-'
                j_out = l_rec.jam_out.strftime('%H:%M') if l_rec.jam_out else '-'
                ws.cell(row=row, column=5 + i, value=f"{j_in}-{j_out}")
        row += 1

    buf = BytesIO()
    _sanitize_workbook(wb)
    wb.save(buf)
    buf.seek(0)
    return send_file(
        buf,
        as_attachment=True,
        download_name=f"Detail_Lembur_{tgl_awal:%Y%m}.xlsx",
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


# ==============================================================================
# REKAP ABSENSI ALL
# ==============================================================================

def laporan_rekap_absensi_all():
    return render_template('pages/dashboard_1/Laporan Rekap Absensi All.html', unit_kerja_list=_unit_list_active())


def export_rekap_absensi_all():
    unit_list = request.form.getlist('unit_kerja[]')
    tgl_awal_str = request.form.get('tgl_awal', '')
    tgl_akhir_str = request.form.get('tgl_akhir', '')
    if not unit_list or not tgl_awal_str or not tgl_akhir_str:
        return {'error': 'Unit kosong atau format tanggal salah'}, 400
    try:
        unit_ids = [int(u) for u in unit_list]
    except ValueError:
        return {'error': 'Unit Kerja ID harus berupa angka'}, 400

    tgl_awal = datetime.strptime(tgl_awal_str, '%Y-%m-%d').date()
    tgl_akhir = datetime.strptime(tgl_akhir_str, '%Y-%m-%d').date()
    today = datetime.now().date()
    if today < tgl_awal:
        return {'error': 'Tgl server lebih kecil dari tanggal awal periode'}, 400
    if today < tgl_akhir:
        tgl_akhir = today

    nama_eselon3 = request.form.get('nama_eselon3', '')
    pangkat_eselon3 = request.form.get('pangkat_eselon3', '')
    petugas1 = request.form.get('petugas1', '')
    petugas2 = request.form.get('petugas2', '')

    rows = (
        db.session.query(Absensi, Pegawai)
        .join(Pegawai, Absensi.pegawai_id == Pegawai.id)
        .join(Kalender, Absensi.tgl_kerja == Kalender.tgl_kerja)
        .filter(
            Absensi.tgl_kerja.between(tgl_awal, tgl_akhir),
            Kalender.is_libur.is_(False),
            Pegawai.unit_kerja_id.in_(unit_ids),
        )
        .all()
    )
    if not rows:
        return {'error': 'Record tidak ada atau kalender belum dibuat'}, 400

    grouped = defaultdict(list)
    peg_map = {}
    for a, p in rows:
        grouped[p.nip].append(a)
        peg_map[p.nip] = p

    total_hari_kerja = Kalender.query.filter(
        Kalender.tgl_kerja.between(tgl_awal, tgl_akhir),
        Kalender.is_libur.is_(False),
    ).count()

    hasil = []
    for nip, abs_list in grouped.items():
        p = peg_map[nip]
        hadir = sum(
            1 for a in abs_list
            if (a.transaksi_in or '').strip().upper() in ('LOGFP', 'MANUAL', 'IN NONFP', 'INJECT')
        )
        dl_cnt = sum(1 for a in abs_list if (a.transaksi_in or '').strip().upper() == 'DINASLUAR')
        sakit_dr = sum(1 for a in abs_list if (a.transaksi_in or '').strip().upper() == 'SAKIT' and bool(a.pendukung_in))
        sakit_no = sum(1 for a in abs_list if (a.transaksi_in or '').strip().upper() == 'SAKIT' and not a.pendukung_in)
        ijin_cnt = sum(1 for a in abs_list if (a.transaksi_in or '').strip().upper() == 'IJIN')
        alpa_cnt = sum(1 for a in abs_list if (a.transaksi_in or '').strip().upper() == 'ALPA')
        cuti_cnt = sum(1 for a in abs_list if (a.transaksi_in or '').strip().upper() == 'CUTI')
        pot_tlm = round(sum(float(a.persen_pot_tlm or 0) for a in abs_list), 2)
        pot_psw = round(sum(float(a.persen_pot_psw or 0) for a in abs_list), 2)
        pot_lain = round((sakit_no * 5.0) + (ijin_cnt * 5.0) + (alpa_cnt * 3.0), 2)
        pot_tot = round(pot_tlm + pot_psw + pot_lain, 2)
        hasil.append({
            'nip': nip,
            'nama': p.nama,
            'gol': p.golongan_ref.kode_gol if p.golongan_ref else '-',
            'tlm1': sum(1 for a in abs_list if a.tingkat_tlm == 'TLM-1'),
            'tlm2': sum(1 for a in abs_list if a.tingkat_tlm == 'TLM-2'),
            'tlm3': sum(1 for a in abs_list if a.tingkat_tlm == 'TLM-3'),
            'tlm4': sum(1 for a in abs_list if a.tingkat_tlm == 'TLM-4'),
            'psw1': sum(1 for a in abs_list if a.tingkat_psw == 'PSW-1'),
            'psw2': sum(1 for a in abs_list if a.tingkat_psw == 'PSW-2'),
            'psw3': sum(1 for a in abs_list if a.tingkat_psw == 'PSW-3'),
            'psw4': sum(1 for a in abs_list if a.tingkat_psw == 'PSW-4'),
            'cuti': cuti_cnt,
            'dl': dl_cnt,
            'sakit_dr': sakit_dr,
            'sakit_no': sakit_no,
            'ijin': ijin_cnt,
            'alpa': alpa_cnt,
            'hadir': hadir,
            'hari_kerja': total_hari_kerja,
            'pot_tlm': pot_tlm,
            'pot_psw': pot_psw,
            'pot_lain': pot_lain,
            'pot_tot': pot_tot,
        })

    wb = Workbook()
    ws = wb.active
    ws.title = "Daftar"
    ws.sheet_properties.tabColor = "FF7B00"
    _try_add_logo(ws)

    headers = [
        'No', 'Nama / NIP', 'Gol',
        'TLM 1', 'TLM 2', 'TLM 3', 'TLM 4',
        'PSW 1', 'PSW 2', 'PSW 3', 'PSW 4',
        'Cuti', 'DL', 'Sakit\n(dr)', 'Sakit\n(tnp dr)', 'Izin', 'Alpa',
        'Hadir', 'Hari\nKerja',
        'Pot TLM\n(%)', 'Pot PSW\n(%)', 'Pot Lain\n(%)', 'Total Pot\n(%)',
    ]
    last_col = 1 + len(headers)  # B..X (2..24) => 23 kolom
    ws.merge_cells(start_row=2, start_column=2, end_row=2, end_column=last_col)
    ws.cell(row=2, column=2, value='Laporan Rekap Daftar Hadir Pegawai').font = Font(bold=True, size=13)
    ws.cell(row=2, column=2).alignment = Alignment(horizontal='center')

    ws.merge_cells(start_row=3, start_column=2, end_row=3, end_column=last_col)
    ws.cell(row=3, column=2, value=f"Periode {tgl_awal:%d.%m.%Y} s/d {tgl_akhir:%d.%m.%Y}").alignment = Alignment(horizontal='center')

    ws.merge_cells(start_row=4, start_column=2, end_row=4, end_column=last_col)
    ws.cell(row=4, column=2, value=f"Unit : {_unit_names_str(unit_ids)}").alignment = Alignment(horizontal='center')

    thin = Side(style='thin')
    border = Border(top=thin, left=thin, right=thin, bottom=thin)

    header_row = 5
    for col, h in enumerate(headers, start=2):
        c = ws.cell(row=header_row, column=col, value=h)
        c.border = border
        c.font = Font(bold=True, size=9)
        c.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)

    ws.column_dimensions['B'].width = 5
    ws.column_dimensions['C'].width = 28
    ws.column_dimensions['D'].width = 8
    for col in range(5, last_col + 1):
        ws.column_dimensions[get_column_letter(col)].width = 9

    row = header_row + 1
    for i, r in enumerate(sorted(hasil, key=lambda x: x['nama']), start=1):
        vals = [
            i, f"{r['nama']}\n{r['nip']}", r['gol'],
            r['tlm1'] or 0, r['tlm2'] or 0, r['tlm3'] or 0, r['tlm4'] or 0,
            r['psw1'] or 0, r['psw2'] or 0, r['psw3'] or 0, r['psw4'] or 0,
            r['cuti'] or 0, r['dl'] or 0, r['sakit_dr'] or 0, r['sakit_no'] or 0, r['ijin'] or 0, r['alpa'] or 0,
            r['hadir'], r['hari_kerja'],
            r['pot_tlm'], r['pot_psw'], r['pot_lain'], r['pot_tot'],
        ]
        for col, v in enumerate(vals, start=2):
            c = ws.cell(row=row, column=col, value=v)
            c.border = border
            c.alignment = Alignment(horizontal='left' if col == 3 else 'center', vertical='center', wrap_text=(col == 3))
        row += 1

    row += 2
    ws.cell(row=row, column=3, value='Mengetahui,')
    ws.cell(row=row + 1, column=3, value='Pejabat Eselon III')
    ws.cell(row=row + 4, column=3, value=nama_eselon3).font = Font(underline='single')
    ws.cell(row=row + 5, column=3, value=pangkat_eselon3)

    sign_col = last_col - 5
    ws.cell(row=row, column=sign_col, value=f"Surabaya, {tgl_akhir:%d %B %Y}")
    ws.cell(row=row + 1, column=sign_col, value='Petugas Pengelola Daftar Hadir')
    ws.cell(row=row + 3, column=sign_col, value=f"1. {petugas1}")
    ws.cell(row=row + 5, column=sign_col, value=f"2. {petugas2}")

    buf = BytesIO()
    _sanitize_workbook(wb)
    wb.save(buf)
    buf.seek(0)
    return send_file(
        buf,
        as_attachment=True,
        download_name=f"Laporan_Rekap_Daftar_Hadir_Peg_{tgl_awal:%Y%m%d}_{tgl_akhir:%Y%m%d}.xlsx",
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


# ==============================================================================
# REKAP ABSENSI INDIVIDU
# ==============================================================================

def laporan_rekap_absensi_individu():
    return render_template('pages/dashboard_1/Laporan Rekap Absensi Individu.html')


def search_pegawai_by_name():
    keyword = request.args.get('keyword', '').strip()
    if len(keyword) < 2:
        return {'data': []}
    pegawai_list = (
        Pegawai.query.options(joinedload(Pegawai.jabatan_ref))
        .filter(Pegawai.nama.ilike(f'%{keyword}%'))
        .order_by(Pegawai.nama.asc())
        .limit(15)
        .all()
    )
    return {
        'data': [
            {
                'nip': p.nip,
                'nama': p.nama,
                'jabatan': p.jabatan_ref.nama_jabatan if p.jabatan_ref else '-',
            }
            for p in pegawai_list
        ]
    }


def export_rekap_absensi_individu():
    nip_list = request.form.getlist('nip[]')
    tgl_awal_str = request.form.get('tgl_awal', '')
    tgl_akhir_str = request.form.get('tgl_akhir', '')
    if not nip_list or not tgl_awal_str or not tgl_akhir_str:
        return {'error': 'NIP atau tanggal kosong'}, 400

    tgl_awal = datetime.strptime(tgl_awal_str, '%Y-%m-%d').date()
    tgl_akhir = datetime.strptime(tgl_akhir_str, '%Y-%m-%d').date()
    today = datetime.now().date()
    if today < tgl_awal:
        return {'error': 'Tgl server lebih kecil dari tanggal awal periode'}, 400
    if today < tgl_akhir:
        tgl_akhir = today

    kalender_rows = (
        Kalender.query.filter(Kalender.tgl_kerja.between(tgl_awal, tgl_akhir), Kalender.is_libur.is_(False))
        .order_by(Kalender.tgl_kerja.asc())
        .all()
    )
    if not kalender_rows:
        return {'error': 'Tidak ada hari kerja dalam periode tersebut'}, 400

    pegawai_rows = Pegawai.query.filter(Pegawai.nip.in_(nip_list)).order_by(Pegawai.nama.asc()).all()
    if not pegawai_rows:
        return {'error': 'Pegawai tidak ditemukan'}, 400

    peg_ids = [p.id for p in pegawai_rows]
    absensi_rows = (
        Absensi.query.filter(Absensi.tgl_kerja.between(tgl_awal, tgl_akhir), Absensi.pegawai_id.in_(peg_ids))
        .order_by(Absensi.tgl_kerja.asc())
        .all()
    )
    absensi_dict = defaultdict(dict)
    for a in absensi_rows:
        absensi_dict[a.pegawai_id][a.tgl_kerja] = a

    wb = Workbook()
    ws = wb.active
    ws.title = "Daftar Individu"
    ws.sheet_properties.tabColor = "FF7B00"
    ws.page_setup.orientation = 'landscape'
    ws.page_setup.paperSize = ws.PAPERSIZE_A4

    ws.merge_cells('D2:N2')
    ws['D2'] = 'Laporan Rekap Daftar Hadir Pegawai'
    ws['D2'].font = Font(bold=True, size=12)
    ws['D2'].alignment = Alignment(horizontal='center')
    ws.merge_cells('D3:N3')
    ws['D3'] = f"Periode {tgl_awal:%d.%m.%Y} s/d {tgl_akhir:%d.%m.%Y}"
    ws['D3'].alignment = Alignment(horizontal='center')

    thin = Side(style='thin')
    border = Border(top=thin, left=thin, right=thin, bottom=thin)
    headers = [
        'No.', 'Tanggal', 'TLM\n(menit)', 'Kategori\nTLM', 'PSW\n(menit)',
        'Kategori\nPSW', 'Cuti\n(hari)', 'Dinas\nLuar', 'Sakit\nDokter',
        'Sakit\ntnp dr', 'Tdk Hadir\ndgn Izin', 'Tdk Hadir\nTanpa Ket', 'Keterangan',
    ]
    header_row = 5
    for col, h in enumerate(headers, start=2):
        c = ws.cell(row=header_row, column=col, value=h)
        c.border = border
        c.font = Font(bold=True, size=9)
        c.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)

    widths = {'B': 5, 'C': 11, 'D': 9, 'E': 9, 'F': 9, 'G': 9, 'H': 9, 'I': 9, 'J': 9, 'K': 9, 'L': 9, 'M': 9, 'N': 25}
    for col_l, w in widths.items():
        ws.column_dimensions[col_l].width = w

    row = header_row + 1
    for pegawai in pegawai_rows:
        ws.merge_cells(start_row=row, start_column=2, end_row=row, end_column=14)
        ws.cell(row=row, column=2, value=pegawai.nama).font = Font(bold=True)
        for col in range(2, 15):
            ws.cell(row=row, column=col).border = border
        row += 1

        for no, kl in enumerate(kalender_rows, 1):
            for col in range(2, 15):
                ws.cell(row=row, column=col).border = border
            ws.cell(row=row, column=2, value=no).alignment = Alignment(horizontal='right')
            ws.cell(row=row, column=3, value=kl.tgl_kerja.strftime('%d-%m-%Y')).alignment = Alignment(horizontal='left')

            ab = absensi_dict.get(pegawai.id, {}).get(kl.tgl_kerja)
            if ab:
                ws.cell(row=row, column=4, value=ab.awal_tlm_menit or 0).alignment = Alignment(horizontal='right')
                ws.cell(row=row, column=5, value=ab.tingkat_tlm or '').alignment = Alignment(horizontal='center')
                ws.cell(row=row, column=6, value=ab.total_psw_menit or 0).alignment = Alignment(horizontal='right')
                ws.cell(row=row, column=7, value=ab.tingkat_psw or '').alignment = Alignment(horizontal='center')
                ws.cell(row=row, column=14, value=ab.ket_in or '').alignment = Alignment(horizontal='left', wrap_text=True)

                trx = (ab.transaksi_in or '').upper()
                pendukung = bool(ab.pendukung_in)
                if trx == 'CUTI':
                    ws.cell(row=row, column=8, value=1)
                elif trx == 'DINASLUAR':
                    ws.cell(row=row, column=9, value=1)
                elif trx == 'SAKIT':
                    ws.cell(row=row, column=10 if pendukung else 11, value=1)
                elif trx in ('ALPA', 'IJIN'):
                    ws.cell(row=row, column=12 if pendukung else 13, value=1)
            else:
                ws.cell(row=row, column=13, value=1)

            for col in range(8, 14):
                ws.cell(row=row, column=col).alignment = Alignment(horizontal='right')
            row += 1
        row += 1

    buf = BytesIO()
    _sanitize_workbook(wb)
    wb.save(buf)
    buf.seek(0)
    return send_file(
        buf,
        as_attachment=True,
        download_name=f"Rekap_Absensi_Individu_{tgl_awal:%Y%m%d}_{tgl_akhir:%Y%m%d}.xlsx",
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


# ==============================================================================
# LOG FINGER & CLOCK EXCEPTION
# ==============================================================================

def laporan_rekap_absensi_log_finger():
    return render_template('pages/dashboard_1/Laporan Rekap Absensi Log Finger.html', unit_kerja_list=_unit_list_active())


def export_rekap_absensi_log_finger():
    unit_list = request.form.getlist('unit_kerja[]')
    tgl_awal_str = request.form.get('tgl_awal', '')
    tgl_akhir_str = request.form.get('tgl_akhir', '')
    if not unit_list or not tgl_awal_str or not tgl_akhir_str:
        return {'error': 'Unit kosong atau format tanggal salah'}, 400
    try:
        unit_ids = [int(u) for u in unit_list]
    except ValueError:
        return {'error': 'Unit Kerja ID harus berupa angka'}, 400

    tgl_awal = datetime.strptime(tgl_awal_str, '%Y-%m-%d')
    tgl_akhir = datetime.strptime(tgl_akhir_str, '%Y-%m-%d') + timedelta(days=1)

    rows = (
        db.session.query(LogFingerMentah, Pegawai, UnitKerja)
        .join(Pegawai, LogFingerMentah.pegawai_id == Pegawai.id)
        .join(UnitKerja, Pegawai.unit_kerja_id == UnitKerja.id)
        .filter(LogFingerMentah.waktu >= tgl_awal, LogFingerMentah.waktu < tgl_akhir)
        .filter(Pegawai.unit_kerja_id.in_(unit_ids))
        .order_by(Pegawai.nama.asc(), LogFingerMentah.waktu.asc())
        .all()
    )
    if not rows:
        return {'error': 'Record tidak ada'}, 400

    unit_names = _unit_names_str(unit_ids)
    wb = Workbook()
    ws = wb.active
    ws.title = "Log Finger"
    ws.sheet_properties.tabColor = "FF7B00"
    ws.page_setup.orientation = 'landscape'
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    _try_add_logo(ws)

    ws.merge_cells('D2:F2')
    ws['D2'] = 'Rekap Log Finger'
    ws['D2'].font = Font(bold=True, size=12)
    ws['D2'].alignment = Alignment(horizontal='center')
    ws.merge_cells('D3:F3')
    ws['D3'] = f"Periode {tgl_awal:%d.%m.%Y} s/d {(tgl_akhir - timedelta(days=1)):%d.%m.%Y}"
    ws['D3'].alignment = Alignment(horizontal='center')
    ws.merge_cells('D4:F4')
    ws['D4'] = f"Unit : {unit_names}"
    ws['D4'].alignment = Alignment(horizontal='center')

    thin = Side(style='thin')
    border = Border(top=thin, left=thin, right=thin, bottom=thin)
    for col, h in enumerate(['No.', 'Tanggal', 'Jam', 'Status', 'Device'], start=2):
        c = ws.cell(row=5, column=col, value=h)
        c.border = border
        c.font = Font(bold=True)
        c.alignment = Alignment(horizontal='center', vertical='center')

    for col_l, w in {'B': 5, 'C': 13, 'D': 10, 'E': 8, 'F': 30}.items():
        ws.column_dimensions[col_l].width = w

    row = 6
    prev_name = ''
    no = 0
    for tr, pg, uk in rows:
        current_name = f"{tr.finger_id} - {pg.nama}"
        if current_name != prev_name:
            ws.merge_cells(start_row=row, start_column=2, end_row=row, end_column=6)
            ws.cell(row=row, column=2, value=current_name).font = Font(bold=True, italic=True)
            for col in range(2, 7):
                ws.cell(row=row, column=col).border = border
            row += 1
            prev_name = current_name
            no = 0

        no += 1
        for col in range(2, 7):
            ws.cell(row=row, column=col).border = border
        ws.cell(row=row, column=2, value=no).alignment = Alignment(horizontal='center')
        ws.cell(row=row, column=3, value=tr.waktu.strftime('%d %b %Y') if tr.waktu else '')
        ws.cell(row=row, column=4, value=tr.waktu.strftime('%H:%M:%S') if tr.waktu else '').alignment = Alignment(horizontal='center')
        ws.cell(row=row, column=5, value=tr.status_scan or '').alignment = Alignment(horizontal='center')
        ws.cell(row=row, column=6, value=f"{tr.mesin_ip or '-'} @ {uk.nama_unit or '-'}")
        row += 1

    buf = BytesIO()
    _sanitize_workbook(wb)
    wb.save(buf)
    buf.seek(0)
    return send_file(
        buf,
        as_attachment=True,
        download_name=f"Rekap_Log_Finger_{tgl_awal:%Y%m%d}_{(tgl_akhir - timedelta(days=1)):%Y%m%d}.xlsx",
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


def laporan_rekap_clock_exception():
    return render_template('pages/dashboard_1/Laporan Rekap Clock Exception.html', unit_kerja_list=_unit_list_active())


def export_rekap_clock_exception():
    unit_list = request.form.getlist('unit_kerja[]')
    tgl_awal_str = request.form.get('tgl_awal', '')
    tgl_akhir_str = request.form.get('tgl_akhir', '')
    if not unit_list or not tgl_awal_str or not tgl_akhir_str:
        return {'error': 'Unit kosong atau format tanggal salah'}, 400
    try:
        unit_ids = [int(u) for u in unit_list]
    except ValueError:
        return {'error': 'Unit Kerja ID harus berupa angka'}, 400

    tgl_awal = datetime.strptime(tgl_awal_str, '%Y-%m-%d').date()
    tgl_akhir = datetime.strptime(tgl_akhir_str, '%Y-%m-%d').date()

    kalender_rows = (
        Kalender.query.filter(Kalender.tgl_kerja.between(tgl_awal, tgl_akhir))
        .order_by(Kalender.tgl_kerja.asc())
        .all()
    )
    if not kalender_rows:
        d = tgl_awal
        while d <= tgl_akhir:
            kalender_rows.append(type('KalItem', (), {'tgl_kerja': d, 'is_libur': d.weekday() >= 5})())
            d += timedelta(days=1)

    n_tgl = len(kalender_rows)
    pegawai_list = (
        Pegawai.query.filter(Pegawai.unit_kerja_id.in_(unit_ids))
        .filter(
            db.or_(
                db.and_(db.or_(Pegawai.tgl_masuk.is_(None), Pegawai.tgl_masuk <= tgl_akhir), Pegawai.is_keluar.is_(False)),
                db.and_(Pegawai.is_keluar.is_(True), Pegawai.tgl_keluar >= tgl_awal),
            )
        )
        .order_by(Pegawai.nama.asc())
        .all()
    )
    if not pegawai_list:
        return {'error': 'Pegawai tidak ditemukan'}, 400

    peg_ids = [p.id for p in pegawai_list]
    abs_rows = Absensi.query.filter(
        Absensi.tgl_kerja.between(tgl_awal, tgl_akhir), Absensi.pegawai_id.in_(peg_ids)
    ).all()
    absensi_dict = defaultdict(dict)
    for a in abs_rows:
        absensi_dict[a.pegawai_id][a.tgl_kerja] = a

    unit_names = _unit_names_str(unit_ids)
    wb = Workbook()
    ws = wb.active
    ws.title = "Exception Clock"
    ws.sheet_properties.tabColor = "FF7B00"
    ws.page_setup.orientation = 'landscape'
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    _try_add_logo(ws)

    col_paraf = 4 + n_tgl
    ws.merge_cells(start_row=2, start_column=4, end_row=2, end_column=col_paraf)
    ws.cell(row=2, column=4, value='Rekap Exception Clock').font = Font(bold=True, size=12)
    ws.cell(row=2, column=4).alignment = Alignment(horizontal='center')
    ws.merge_cells(start_row=3, start_column=4, end_row=3, end_column=col_paraf)
    ws.cell(row=3, column=4, value=f"Periode {tgl_awal:%d.%m.%Y} s/d {tgl_akhir:%d.%m.%Y}")
    ws.cell(row=3, column=4).alignment = Alignment(horizontal='center')
    ws.merge_cells(start_row=4, start_column=4, end_row=4, end_column=col_paraf)
    ws.cell(row=4, column=4, value=f"Unit : {unit_names}").font = Font(bold=True)
    ws.cell(row=4, column=4).alignment = Alignment(horizontal='center')

    thin = Side(style='thin')
    border = Border(top=thin, left=thin, right=thin, bottom=thin)
    ws.merge_cells(start_row=5, start_column=2, end_row=6, end_column=2)
    ws.cell(row=5, column=2, value='No').border = border
    ws.merge_cells(start_row=5, start_column=3, end_row=6, end_column=3)
    ws.cell(row=5, column=3, value='Nama').border = border
    ws.merge_cells(start_row=5, start_column=4, end_row=5, end_column=col_paraf)
    ws.cell(row=5, column=4, value='Tanggal').border = border

    for i, kl in enumerate(kalender_rows):
        c = ws.cell(row=6, column=4 + i, value=f"{kl.tgl_kerja.day}\n{kl.tgl_kerja.strftime('%a').lower()}")
        c.border = border
        c.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        if kl.is_libur:
            c.font = Font(color='FF0000')

    ws.column_dimensions['B'].width = 5
    ws.column_dimensions['C'].width = 30
    for i in range(4, col_paraf + 1):
        ws.column_dimensions[get_column_letter(i)].width = 7

    row = 7
    fill_red = PatternFill(start_color='FF0000', end_color='FF0000', fill_type='solid')
    fill_green = PatternFill(start_color='00FF00', end_color='00FF00', fill_type='solid')
    fill_blue = PatternFill(start_color='0000FF', end_color='0000FF', fill_type='solid')
    fill_orange = PatternFill(start_color='FFA500', end_color='FFA500', fill_type='solid')

    for no, peg in enumerate(pegawai_list, 1):
        for c in range(2, col_paraf + 1):
            ws.cell(row=row, column=c).border = border
        ws.cell(row=row, column=2, value=no).alignment = Alignment(horizontal='center')
        ws.cell(row=row, column=3, value=peg.nama)

        for i, kl in enumerate(kalender_rows):
            ab = absensi_dict.get(peg.id, {}).get(kl.tgl_kerja)
            cell = ws.cell(row=row, column=4 + i)
            if ab:
                trx = (ab.transaksi_in or '').upper()
                jam_in = ab.jam_masuk.strftime('%H:%M') if ab.jam_masuk else ''
                jam_out = ab.jam_pulang.strftime('%H:%M') if ab.jam_pulang else ''
                if trx == 'WFH':
                    cell.value = 'WFH'
                elif trx == 'DINASLUAR':
                    cell.value = f"{jam_in}\n{jam_out}"
                    cell.font = Font(color='0000FF' if not ab.status_uang_makan else 'FFA500')
                elif trx == 'CUTI':
                    cell.value = '- CT -'
                    cell.font = Font(color='FFA500')
                elif trx == 'SAKIT':
                    cell.value = '- S -'
                    cell.font = Font(color='FFA500')
                elif trx == 'ALPA':
                    cell.value = 'i'
                    cell.font = Font(color='FFA500')
                elif ab.is_in_valid:
                    cell.value = f"{jam_in}\n{jam_out}"
            if kl.is_libur:
                cell.font = Font(color='FF0000')
        row += 1

    row += 2
    for fill, label in ((fill_red, 'HARI LIBUR'), (fill_green, 'SIAGA'),
                        (fill_blue, 'DL TIDAK TERPOTONG UANG MAKAN'), (fill_orange, 'TERPOTONG UANG MAKAN')):
        ws.cell(row=row, column=2).fill = fill
        ws.cell(row=row, column=3, value=label)
        row += 1

    buf = BytesIO()
    _sanitize_workbook(wb)
    wb.save(buf)
    buf.seek(0)
    return send_file(
        buf,
        as_attachment=True,
        download_name=f"Rekap_Exception_Clock_{tgl_awal:%Y%m%d}_{tgl_akhir:%Y%m%d}.xlsx",
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


# ==============================================================================
# KETIDAKHADIRAN, PELANGGARAN DISIPLIN, UANG MAKAN, TUNKIN
# ==============================================================================

def laporan_rekap_ketidakhadiran_pegawai():
    return render_template('pages/dashboard_1/Laporan Rekap Ketidakhadiran Pegawai.html', unit_kerja_list=_unit_list_active())


def export_rekap_ketidakhadiran_pegawai():
    unit_list = request.form.getlist('unit_kerja[]')
    jenis_list = request.form.getlist('jenis[]')
    tgl_awal_str = request.form.get('tgl_awal', '')
    tgl_akhir_str = request.form.get('tgl_akhir', '')
    if not unit_list or not tgl_awal_str or not tgl_akhir_str:
        return {'error': 'Unit kosong atau format tanggal salah'}, 400
    try:
        unit_ids = [int(u) for u in unit_list]
    except ValueError:
        return {'error': 'Unit Kerja ID harus berupa angka'}, 400

    tgl_awal = datetime.strptime(tgl_awal_str, '%Y-%m-%d').date()
    tgl_akhir = datetime.strptime(tgl_akhir_str, '%Y-%m-%d').date()

    query = (
        db.session.query(KetidakhadiranDinas, Pegawai, UnitKerja)
        .join(Pegawai, KetidakhadiranDinas.pegawai_id == Pegawai.id)
        .join(UnitKerja, Pegawai.unit_kerja_id == UnitKerja.id)
        .filter(
            KetidakhadiranDinas.tgl_awal <= tgl_akhir,
            KetidakhadiranDinas.tgl_akhir >= tgl_awal,
            Pegawai.unit_kerja_id.in_(unit_ids),
        )
    )
    if jenis_list:
        query = query.filter(KetidakhadiranDinas.kategori.in_(jenis_list))

    rows = query.order_by(KetidakhadiranDinas.tgl_awal.asc(), KetidakhadiranDinas.kategori.asc(), Pegawai.nama.asc()).all()
    if not rows:
        return {'error': 'Data tidak ada'}, 400

    unit_names = _unit_names_str(unit_ids)
    jenis_names = ', '.join(jenis_list) if jenis_list else 'Semua'

    wb = Workbook()
    ws = wb.active
    ws.title = "Rekap Sprin"
    ws.sheet_properties.tabColor = "FF7B00"
    _try_add_logo(ws)

    thin = Side(style='thin')
    border = Border(top=thin, left=thin, right=thin, bottom=thin)
    ws.merge_cells('D2:F2')
    ws.cell(row=2, column=4, value=f"Rekap {jenis_names}").font = Font(bold=True, size=12)
    ws.cell(row=2, column=4).alignment = Alignment(horizontal='center')
    ws.merge_cells('D3:F3')
    ws.cell(row=3, column=4, value=f"Periode {tgl_awal:%d.%m.%Y} s/d {tgl_akhir:%d.%m.%Y}")
    ws.cell(row=3, column=4).alignment = Alignment(horizontal='center')
    ws.merge_cells('D4:F4')
    ws.cell(row=4, column=4, value=f"Unit : {unit_names}").font = Font(bold=True)
    ws.cell(row=4, column=4).alignment = Alignment(horizontal='center')

    for col, val in {2: 'No', 3: 'Nama', 4: 'Tanggal', 5: 'Penempatan', 6: 'Keterangan'}.items():
        c = ws.cell(row=5, column=col, value=val)
        c.border = border
        c.font = Font(bold=True)
        c.alignment = Alignment(horizontal='center', vertical='center')

    for col_l, w in {'B': 5, 'C': 25, 'D': 14, 'E': 22, 'F': 26}.items():
        ws.column_dimensions[col_l].width = w

    for i, (dl, peg, _) in enumerate(rows, 1):
        for c in range(2, 7):
            ws.cell(row=5 + i, column=c).border = border
        kat = 'Ijin' if dl.kategori.upper() == 'ALPA' else dl.kategori
        tgl_a = dl.tgl_awal.strftime('%d.%b.%Y') if dl.tgl_awal else ''
        tgl_b = dl.tgl_akhir.strftime('%d.%b.%Y') if dl.tgl_akhir else ''
        ws.cell(row=5 + i, column=2, value=i).alignment = Alignment(horizontal='center', vertical='top')
        ws.cell(row=5 + i, column=3, value=f"{peg.nip}\n{peg.nama}").alignment = Alignment(vertical='top', wrap_text=True)
        ws.cell(row=5 + i, column=4, value=f"{tgl_a}\n{tgl_b}").alignment = Alignment(vertical='top', wrap_text=True)
        ws.cell(row=5 + i, column=5, value=dl.penempatan or '').alignment = Alignment(vertical='top', wrap_text=True)
        ws.cell(row=5 + i, column=6, value=f"({kat}) {dl.keterangan or ''}").alignment = Alignment(vertical='top', wrap_text=True)

    buf = BytesIO()
    _sanitize_workbook(wb)
    wb.save(buf)
    buf.seek(0)
    return send_file(
        buf,
        as_attachment=True,
        download_name=f"Rekap_Ketidakhadiran_{tgl_awal:%Y%m%d}_{tgl_akhir:%Y%m%d}.xlsx",
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


def laporan_rekap_pelanggaran_disiplin():
    return render_template('pages/dashboard_1/Laporan Rekap Pelanggaran Disiplin.html', unit_kerja_list=_unit_list_active())


def export_rekap_pelanggaran_disiplin():
    unit_list = request.form.getlist('unit_kerja[]')
    tgl_awal_str = request.form.get('tgl_awal', '')
    tgl_akhir_str = request.form.get('tgl_akhir', '')
    if not unit_list or not tgl_awal_str or not tgl_akhir_str:
        return {'error': 'Unit kosong atau format tanggal salah'}, 400
    try:
        unit_ids = [int(u) for u in unit_list]
    except ValueError:
        return {'error': 'Unit Kerja ID harus berupa angka'}, 400

    tgl_awal = datetime.strptime(tgl_awal_str, '%Y-%m-%d').date()
    tgl_akhir = datetime.strptime(tgl_akhir_str, '%Y-%m-%d').date()
    today = datetime.now().date()
    if today < tgl_awal:
        return {'error': 'Tgl server lebih kecil dari tanggal awal periode'}, 400
    if today < tgl_akhir:
        tgl_akhir = today

    kalender_rows = Kalender.query.filter(
        Kalender.tgl_kerja.between(tgl_awal, tgl_akhir), Kalender.is_libur.is_(False)
    ).all()
    default_tgl_kerja = len(kalender_rows)

    pegawai_list = (
        Pegawai.query.filter(Pegawai.unit_kerja_id.in_(unit_ids), Pegawai.is_vip.is_(False))
        .filter(db.or_(Pegawai.tgl_masuk.is_(None), Pegawai.tgl_masuk <= tgl_akhir))
        .filter(db.or_(Pegawai.is_keluar.is_(False), db.and_(Pegawai.is_keluar.is_(True), Pegawai.tgl_keluar >= tgl_awal)))
        .order_by(Pegawai.nama.asc())
        .all()
    )
    peg_ids = [p.id for p in pegawai_list]
    absensi_rows = (
        db.session.query(Absensi)
        .join(Kalender, Absensi.tgl_kerja == Kalender.tgl_kerja)
        .filter(
            Absensi.tgl_kerja.between(tgl_awal, tgl_akhir),
            Kalender.is_libur.is_(False),
            Absensi.pegawai_id.in_(peg_ids),
        )
        .all()
    )
    if not absensi_rows:
        return {'error': 'Record tidak ada atau kalender belum dibuat'}, 400

    abs_dict = defaultdict(list)
    for a in absensi_rows:
        abs_dict[a.pegawai_id].append(a)

    hasil = []
    for peg in pegawai_list:
        abs_list = abs_dict.get(peg.id, [])
        tot_tlm_a = sum(
            a.awal_tlm_menit or 0 for a in abs_list
            if a.tingkat_tlm in ('TLM-1', 'TLM-2', 'TLM-3', 'TLM-4') and not a.pendukung_in
            and (a.transaksi_in or '') in ('LogFP', 'Manual', '-', 'IN NonFP', 'LOGFP')
        )
        tot_psw_a = sum(
            abs(a.total_psw_menit or 0) for a in abs_list
            if a.tingkat_psw in ('PSW-1', 'PSW-2', 'PSW-3', 'PSW-4') and not a.pendukung_out
            and (a.transaksi_out or '') in ('LogFP', 'Manual', '-', 'OUT NonFP', 'LOGFP')
        )
        sakit_a = sum(
            1 for a in abs_list if (a.transaksi_in or '').strip().upper() == 'SAKIT' and not a.pendukung_in
        )
        xn_tgl_kerja = (
            len([k for k in kalender_rows if k.tgl_kerja > peg.tgl_masuk])
            if peg.tgl_masuk and peg.tgl_masuk > tgl_awal
            else default_tgl_kerja
        )
        alpa_a = sum(
            1 for a in abs_list if (a.transaksi_in or '').strip().upper() == 'ALPA' and not a.pendukung_in
        )
        tdk_masuk = max(alpa_a + (xn_tgl_kerja - len(abs_list)), 0)
        grand = tot_psw_a + tot_tlm_a + (sakit_a * 480) + (tdk_masuk * 480)

        if grand > 0:
            hasil.append({
                'nip': peg.nip, 'nama': peg.nama, 'grand_tot_menit': grand,
                'tot_tlm_a': tot_tlm_a, 'tot_psw_a': tot_psw_a, 'sakit_a': sakit_a, 'tdk_masuk': tdk_masuk,
                'tot_hr': grand // 480, 'tot_jam': (grand % 480) // 60, 'tot_menit': (grand % 480) % 60,
            })

    if not hasil:
        return {'error': 'Tidak ada pegawai yang melanggar disiplin absensi'}, 400

    hasil.sort(key=lambda x: x['grand_tot_menit'], reverse=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "Pelanggaran"
    ws.sheet_properties.tabColor = "FF7B00"
    _try_add_logo(ws)

    thin = Side(style='thin')
    border = Border(top=thin, left=thin, right=thin, bottom=thin)
    ws.merge_cells(start_row=2, start_column=4, end_row=2, end_column=10)
    ws.cell(row=2, column=4, value='Ranking Pelanggaran Disiplin Absensi').font = Font(bold=True, size=12)
    ws.cell(row=2, column=4).alignment = Alignment(horizontal='center')
    ws.merge_cells(start_row=3, start_column=4, end_row=3, end_column=10)
    ws.cell(row=3, column=4, value=f"Periode {tgl_awal:%d.%m.%Y} s/d {tgl_akhir:%d.%m.%Y}")
    ws.cell(row=3, column=4).alignment = Alignment(horizontal='center')
    ws.merge_cells(start_row=4, start_column=4, end_row=4, end_column=10)
    ws.cell(row=4, column=4, value=f"Unit : {_unit_names_str(unit_ids)}").font = Font(bold=True)
    ws.cell(row=4, column=4).alignment = Alignment(horizontal='center')

    ws.merge_cells('B5:B6')
    ws.cell(row=5, column=2, value='No').border = border
    ws.merge_cells('C5:C6')
    ws.cell(row=5, column=3, value='Nama').border = border
    ws.merge_cells('D5:G5')
    ws.cell(row=5, column=4, value='Tanpa Keterangan').border = border
    ws.merge_cells('H5:J5')
    ws.cell(row=5, column=8, value='Total').border = border

    for col, val in {
        4: 'TLM\n(menit)', 5: 'PSW\n(menit)', 6: 'Sakit\n(Hr Kerja)', 7: 'Ketidakhadiran\n(Hr Kerja)',
        8: 'Hr\nKerja', 9: 'Jam', 10: 'Menit',
    }.items():
        c = ws.cell(row=6, column=col, value=val)
        c.border = border
        c.font = Font(bold=True)
        c.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)

    ws.column_dimensions['B'].width = 5
    ws.column_dimensions['C'].width = 30
    for i, r in enumerate(hasil, 1):
        for c in range(2, 11):
            ws.cell(row=6 + i, column=c).border = border
        ws.cell(row=6 + i, column=2, value=i).alignment = Alignment(horizontal='center')
        ws.cell(row=6 + i, column=3, value=f"{r['nama']}\n{r['nip']}").alignment = Alignment(wrap_text=True)
        ws.cell(row=6 + i, column=4, value=r['tot_tlm_a'])
        ws.cell(row=6 + i, column=5, value=r['tot_psw_a'])
        ws.cell(row=6 + i, column=6, value=r['sakit_a'])
        ws.cell(row=6 + i, column=7, value=r['tdk_masuk'])
        ws.cell(row=6 + i, column=8, value=r['tot_hr'])
        ws.cell(row=6 + i, column=9, value=r['tot_jam'])
        ws.cell(row=6 + i, column=10, value=r['tot_menit'])

    buf = BytesIO()
    _sanitize_workbook(wb)
    wb.save(buf)
    buf.seek(0)
    return send_file(
        buf,
        as_attachment=True,
        download_name=f"Ranking_Pelanggaran_Disiplin_{tgl_awal:%Y%m%d}_{tgl_akhir:%Y%m%d}.xlsx",
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


def laporan_rekap_uang_makan():
    return render_template('pages/dashboard_1/Laporan Rekap Uang Makan.html', unit_kerja_list=_unit_list_active())


def export_rekap_uang_makan():
    unit_list = request.form.getlist('unit_kerja[]')
    bulan_str = request.form.get('bulan', '')
    staf_kepegawaian = request.form.get('staf_kepegawaian', '')
    kasubag_umum = request.form.get('kasubag_umum', '')
    if not unit_list or not bulan_str:
        return {'error': 'Unit atau bulan kosong'}, 400
    try:
        unit_ids = [int(u) for u in unit_list]
    except ValueError:
        return {'error': 'Unit Kerja ID harus berupa angka'}, 400

    tgl_awal, tgl_akhir = _parse_bulan_range(bulan_str)
    today = datetime.now().date()
    if today < tgl_awal:
        return {'error': 'Tgl server lebih kecil dari tanggal awal periode'}, 400
    if today < tgl_akhir:
        tgl_akhir = today

    kalender_rows = Kalender.query.filter(
        Kalender.tgl_kerja.between(tgl_awal, tgl_akhir), Kalender.is_libur.is_(False)
    ).all()
    default_tgl_kerja = len(kalender_rows)

    um_row = (
        MasterTunjangan.query.filter(
            MasterTunjangan.jenis_tunjangan == 'U.Makan',
            MasterTunjangan.tgl_mulai <= tgl_akhir,
        )
        .order_by(MasterTunjangan.tgl_mulai.desc())
        .first()
    )
    nominal_um = float(um_row.nominal) if um_row else 37000.0

    pegawai_list = (
        Pegawai.query.options(joinedload(Pegawai.golongan_ref))
        .filter(Pegawai.unit_kerja_id.in_(unit_ids))
        .filter(
            db.or_(
                db.and_(db.or_(Pegawai.tgl_masuk.is_(None), Pegawai.tgl_masuk <= tgl_akhir), Pegawai.is_keluar.is_(False)),
                db.and_(Pegawai.is_keluar.is_(True), Pegawai.tgl_keluar >= tgl_awal),
            )
        )
        .order_by(Pegawai.nama.asc())
        .all()
    )
    if not pegawai_list:
        return {'error': 'Pegawai tidak ditemukan'}, 400

    peg_ids = [p.id for p in pegawai_list]
    abs_rows = (
        Absensi.query.join(Kalender, Absensi.tgl_kerja == Kalender.tgl_kerja)
        .filter(
            Absensi.tgl_kerja.between(tgl_awal, tgl_akhir),
            Kalender.is_libur.is_(False),
            Absensi.pegawai_id.in_(peg_ids),
        )
        .all()
    )
    absensi_dict = defaultdict(list)
    for a in abs_rows:
        absensi_dict[a.pegawai_id].append(a)

    unit_names = _unit_names_str(unit_ids)
    wb = Workbook()
    ws = wb.active
    ws.title = "Uang Makan"
    ws.sheet_properties.tabColor = "FF7B00"
    ws.page_setup.orientation = 'landscape'
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    _try_add_logo(ws)

    thin = Side(style='thin')
    border = Border(top=thin, left=thin, right=thin, bottom=thin)
    green_fill = PatternFill(start_color='ADFF2F', end_color='ADFF2F', fill_type='solid')
    gray_fill = PatternFill(start_color='D3D3D3', end_color='D3D3D3', fill_type='solid')

    ws.merge_cells('D2:O2')
    ws.cell(row=2, column=4, value='REKAP UANG MAKAN').font = Font(bold=True, size=14)
    ws.cell(row=2, column=4).alignment = Alignment(horizontal='center')
    ws.merge_cells('D3:O3')
    ws.cell(row=3, column=4, value=f"PEGAWAI KANTOR PENCARIAN DAN PERTOLONGAN {unit_names}").font = Font(bold=True)
    ws.cell(row=3, column=4).alignment = Alignment(horizontal='center')

    ws.cell(row=5, column=14, value='Bulan').font = Font(bold=True)
    ws.cell(row=5, column=15, value=f": {tgl_awal:%B %Y}")
    ws.cell(row=6, column=14, value='Hari Kerja').font = Font(bold=True)
    ws.cell(row=6, column=15, value=f": {default_tgl_kerja}")

    ws.cell(row=7, column=2, value='No')
    ws.cell(row=7, column=3, value='Nama')
    ws.cell(row=7, column=4, value='Pangkat')
    ws.cell(row=7, column=5, value='NIP')
    ws.cell(row=7, column=6, value='Jenis Absensi')
    ws.merge_cells(start_row=7, start_column=6, end_row=7, end_column=10)
    ws.cell(row=7, column=11, value='JUMLAH HARI')
    ws.cell(row=7, column=13, value='JUMLAH UANG (Rp)')
    ws.cell(row=7, column=14, value='TANDA TANGAN')
    for col, lbl in ((6, 'DL'), (7, 'CT'), (8, 'i'), (9, 'S'), (10, 'TA')):
        ws.cell(row=8, column=col, value=lbl)
    ws.merge_cells('B7:B9')
    ws.merge_cells('C7:C9')
    ws.merge_cells('D7:D9')
    ws.merge_cells('E7:E9')
    ws.merge_cells('K7:L8')
    ws.merge_cells('M7:M9')
    ws.merge_cells('N7:O8')
    ws.merge_cells('K9:L9')
    ws.merge_cells('N9:O9')

    for r in range(7, 10):
        for c in range(2, 16):
            try:
                cell = ws.cell(row=r, column=c)
                cell.border = border
                cell.fill = green_fill
                cell.font = Font(bold=True, size=9)
                cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
            except AttributeError:
                pass

    ws.column_dimensions['B'].width = 5
    ws.column_dimensions['C'].width = 30
    ws.column_dimensions['D'].width = 20
    ws.column_dimensions['E'].width = 20
    for c in ['F', 'G', 'H', 'I', 'J', 'K', 'L']:
        ws.column_dimensions[c].width = 5
    ws.column_dimensions['M'].width = 15
    ws.column_dimensions['N'].width = 17
    ws.column_dimensions['O'].width = 17

    row = 10
    total_um = 0.0
    no = 1
    for peg in pegawai_list:
        abs_list = absensi_dict.get(peg.id, [])
        dl_count = sum(1 for a in abs_list if (a.transaksi_in or '').strip().upper() == 'DINASLUAR' and a.status_uang_makan)
        total_cuti = sum(1 for a in abs_list if (a.transaksi_in or '').strip().upper() == 'CUTI')
        sakit_all = sum(1 for a in abs_list if (a.transaksi_in or '').strip().upper() == 'SAKIT')
        alpa_ijin = sum(1 for a in abs_list if (a.transaksi_in or '').strip().upper() == 'ALPA' and a.pendukung_in)
        alpa_tanpa = sum(1 for a in abs_list if (a.transaksi_in or '').strip().upper() == 'ALPA' and not a.pendukung_in)

        xn_tgl_kerja = (
            len([k for k in kalender_rows if k.tgl_kerja > peg.tgl_masuk])
            if peg.tgl_masuk and peg.tgl_masuk > tgl_awal
            else default_tgl_kerja
        )
        ta = max(alpa_tanpa + (xn_tgl_kerja - len(abs_list)), 0)
        jumlah_hari = max(xn_tgl_kerja - (total_cuti + sakit_all + dl_count + ta + alpa_ijin), 0)
        um = jumlah_hari * nominal_um
        total_um += um

        for c in range(2, 16):
            ws.cell(row=row, column=c).border = border
        ws.cell(row=row, column=2, value=no).alignment = Alignment(horizontal='center')
        ws.cell(row=row, column=3, value=peg.nama)
        gol_str = f"{peg.golongan_ref.kode_gol} - {peg.golongan_ref.pangkat}" if peg.golongan_ref else '-'
        ws.cell(row=row, column=4, value=gol_str)
        ws.cell(row=row, column=5, value=peg.nip)
        if dl_count > 0:
            ws.cell(row=row, column=6, value=dl_count).alignment = Alignment(horizontal='center')
        if total_cuti > 0:
            ws.cell(row=row, column=7, value=total_cuti).alignment = Alignment(horizontal='center')
        if alpa_ijin > 0:
            ws.cell(row=row, column=8, value=alpa_ijin).alignment = Alignment(horizontal='center')
        if sakit_all > 0:
            ws.cell(row=row, column=9, value=sakit_all).alignment = Alignment(horizontal='center')
        if ta > 0:
            ws.cell(row=row, column=10, value=ta).alignment = Alignment(horizontal='center')
        ws.cell(row=row, column=11, value=jumlah_hari).alignment = Alignment(horizontal='center')
        ws.cell(row=row, column=12, value='hari').alignment = Alignment(horizontal='center')
        if um > 0:
            c = ws.cell(row=row, column=13, value=um)
            c.number_format = '#,##0'
        if no % 2 == 1:
            ws.merge_cells(start_row=row, start_column=14, end_row=row + 1, end_column=14)
            ws.merge_cells(start_row=row, start_column=15, end_row=row + 1, end_column=15)
            ws.cell(row=row, column=14, value=no).alignment = Alignment(vertical='top')
        no += 1
        row += 1

    if no % 2 == 0:
        row += 1
    for c in range(2, 16):
        ws.cell(row=row, column=c).border = border
        ws.cell(row=row, column=c).fill = gray_fill
    ws.merge_cells(start_row=row, start_column=2, end_row=row, end_column=3)
    ws.cell(row=row, column=2, value='TOTAL').font = Font(bold=True)
    ws.cell(row=row, column=2).alignment = Alignment(horizontal='center')
    ws.cell(row=row, column=12, value='Rp').font = Font(bold=True)
    ws.cell(row=row, column=13, value=total_um).number_format = '#,##0'

    row += 2
    ws.cell(row=row, column=13, value=f"Surabaya, {tgl_akhir:%B %Y}")
    ws.merge_cells(start_row=row, start_column=13, end_row=row, end_column=15)
    row += 1
    ws.merge_cells(start_row=row, start_column=6, end_row=row, end_column=9)
    ws.cell(row=row, column=6, value='Mengetahui,')
    ws.cell(row=row, column=13, value='Staf Kepegawaian')
    ws.merge_cells(start_row=row, start_column=13, end_row=row, end_column=15)
    row += 1
    ws.merge_cells(start_row=row, start_column=6, end_row=row, end_column=9)
    ws.cell(row=row, column=6, value='Kasubag Umum')
    row += 4
    ws.merge_cells(start_row=row, start_column=6, end_row=row, end_column=11)
    ws.cell(row=row, column=6, value=kasubag_umum).font = Font(underline='single')
    ws.merge_cells(start_row=row, start_column=13, end_row=row, end_column=15)
    ws.cell(row=row, column=13, value=staf_kepegawaian).font = Font(underline='single')

    buf = BytesIO()
    _sanitize_workbook(wb)
    wb.save(buf)
    buf.seek(0)
    return send_file(
        buf,
        as_attachment=True,
        download_name=f"Rekap_Uang_Makan_{tgl_awal:%Y%m}.xlsx",
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


def laporan_rekap_tunjangan_kinerja():
    return render_template('pages/dashboard_1/Laporan Rincian Pembayaran Tunjangan.html', unit_kerja_list=_unit_list_active())


def export_rekap_tunjangan_kinerja():
    unit_list = request.form.getlist('unit_kerja[]')
    tgl_awal_str = request.form.get('tgl_awal', '')
    tgl_akhir_str = request.form.get('tgl_akhir', '')
    if not unit_list or not tgl_awal_str or not tgl_akhir_str:
        return {'error': 'Unit kosong atau format tanggal salah'}, 400
    try:
        unit_ids = [int(u) for u in unit_list]
    except ValueError:
        return {'error': 'Unit Kerja ID harus berupa angka'}, 400

    tgl_awal = datetime.strptime(tgl_awal_str, '%Y-%m-%d').date()
    tgl_akhir = datetime.strptime(tgl_akhir_str, '%Y-%m-%d').date()
    today = datetime.now().date()
    if today < tgl_awal:
        return {'error': 'Tgl server lebih kecil dari tanggal awal periode'}, 400
    if today < tgl_akhir:
        tgl_akhir = today

    kal_map = {k.tgl_kerja: k.is_libur for k in Kalender.query.filter(Kalender.tgl_kerja.between(tgl_awal, tgl_akhir)).all()}

    pegawai_list = (
        Pegawai.query.filter(Pegawai.unit_kerja_id.in_(unit_ids))
        .filter(db.or_(Pegawai.tgl_masuk.is_(None), Pegawai.tgl_masuk <= tgl_akhir))
        .filter(db.or_(Pegawai.is_keluar.is_(False), db.and_(Pegawai.is_keluar.is_(True), Pegawai.tgl_keluar >= tgl_awal)))
        .order_by(Pegawai.nama.asc())
        .all()
    )
    if not pegawai_list:
        return {'error': 'Pegawai tidak ditemukan'}, 400

    peg_ids = [p.id for p in pegawai_list]
    abs_rows = (
        Absensi.query.join(Kalender, Absensi.tgl_kerja == Kalender.tgl_kerja)
        .filter(
            Absensi.tgl_kerja.between(tgl_awal, tgl_akhir),
            Kalender.is_libur.is_(False),
            Absensi.pegawai_id.in_(peg_ids),
        )
        .all()
    )
    absensi_dict = defaultdict(dict)
    for a in abs_rows:
        absensi_dict[a.pegawai_id][a.tgl_kerja] = a

    pot_list = AturanPotongan.query.filter(AturanPotongan.tgl_mulai <= tgl_akhir).all()
    pot_ta = next((float(p.persen_pot or 0) for p in pot_list if p.kategori == 'HUKUMAN' and p.tingkat == 'TA'), 3.0)
    pot_dl = next((float(p.persen_pot or 0) for p in pot_list if p.kategori == 'DINASLUAR'), 0.0)

    class_tunjangan = {}
    for c in MasterTunkinClass.query.filter(MasterTunkinClass.tgl_mulai <= tgl_akhir).order_by(
        MasterTunkinClass.tgl_mulai.desc()
    ).all():
        if c.class_level not in class_tunjangan:
            class_tunjangan[c.class_level] = float(c.nominal_tunjangan or 0)

    dl_rows = KetidakhadiranDinas.query.filter(
        KetidakhadiranDinas.kategori == 'DinasLuar',
        KetidakhadiranDinas.status_uang_makan.is_(True),
        KetidakhadiranDinas.tgl_awal <= tgl_akhir,
        KetidakhadiranDinas.tgl_akhir >= tgl_awal,
        KetidakhadiranDinas.pegawai_id.in_(peg_ids),
    ).all()
    dl_dict = defaultdict(list)
    for dl in dl_rows:
        dl_dict[dl.pegawai_id].append(dl)

    hasil = []
    for peg in pegawai_list:
        tunjangan = class_tunjangan.get(peg.class_level, 0.0)
        abs_lookup = absensi_dict.get(peg.id, {})
        persen_pot = 0.0
        d = peg.tgl_masuk if peg.tgl_masuk and peg.tgl_masuk > tgl_awal else tgl_awal
        while d <= tgl_akhir:
            is_libur = kal_map.get(d, d.weekday() >= 5)
            if not is_libur:
                a = abs_lookup.get(d)
                if a:
                    trx = (a.transaksi_in or '').strip().lower()
                    if trx in ('alpa', 'sakit', 'ijin'):
                        persen_pot += float(a.persen_pot_tlm or 0)
                    elif trx != 'dinasluar':
                        persen_pot += float(a.persen_pot_tlm or 0) + float(a.persen_pot_psw or 0)
                else:
                    persen_pot += pot_ta

                for dl in dl_dict.get(peg.id, []):
                    if dl.tgl_awal and dl.tgl_awal + timedelta(days=120) <= d <= (dl.tgl_akhir or d):
                        persen_pot += pot_dl
                        break
            d += timedelta(days=1)

        nilai_pot = tunjangan * (persen_pot / 100.0) if persen_pot > 0 else 0.0
        hasil.append({
            'nama': peg.nama, 'nip': peg.nip, 'status_peg': peg.status_kepegawaian,
            'jabatan': f"TMT: {peg.tmt_jabatan.strftime('%d/%m/%Y') if peg.tmt_jabatan else '-'}",
            'class_id': peg.class_level, 'tunjangan': tunjangan, 'persen_pot': round(persen_pot, 2),
            'nilai_pot': nilai_pot, 'jumlah_pot': nilai_pot, 'dibayarkan': tunjangan - nilai_pot,
        })

    unit_names = _unit_names_str(unit_ids)
    wb = Workbook()
    ws = wb.active
    ws.title = "Tunjangan"
    ws.sheet_properties.tabColor = "FF7B00"
    ws.page_setup.orientation = 'landscape'
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    _try_add_logo(ws)

    thin = Side(style='thin')
    border = Border(top=thin, left=thin, right=thin, bottom=thin)
    ws.merge_cells(start_row=2, start_column=4, end_row=2, end_column=12)
    ws.cell(row=2, column=4, value='Rincian Pembayaran Tunjangan').font = Font(bold=True, size=12)
    ws.cell(row=2, column=4).alignment = Alignment(horizontal='center')
    ws.merge_cells(start_row=3, start_column=4, end_row=3, end_column=12)
    ws.cell(row=3, column=4, value=f"Periode {tgl_awal:%d.%m.%Y} s.d {tgl_akhir:%d.%m.%Y}")
    ws.cell(row=3, column=4).alignment = Alignment(horizontal='center')
    ws.merge_cells(start_row=4, start_column=4, end_row=4, end_column=12)
    ws.cell(row=4, column=4, value=f"Unit : {unit_names}").font = Font(bold=True)
    ws.cell(row=4, column=4).alignment = Alignment(horizontal='center')

    headers = {
        2: 'No', 3: 'Nama', 4: 'NIP', 5: 'Status\nKepeg', 6: 'Jabatan\nTMT',
        7: 'Kelas\nJabatan', 8: 'Tunjangan\nKerja', 9: 'Persen\nPot.',
        10: 'Nilai\nPot.', 11: 'Jumlah\nPot.', 12: 'Jumlah\ndibayarkan',
    }
    for col, val in headers.items():
        c = ws.cell(row=5, column=col, value=val)
        c.border = border
        c.font = Font(bold=True)
        c.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)

    widths = {'B': 5, 'C': 30, 'D': 20, 'E': 8, 'F': 30, 'G': 8, 'H': 15, 'I': 8, 'J': 12, 'K': 12, 'L': 15}
    for col_l, w in widths.items():
        ws.column_dimensions[col_l].width = w

    grand_total = 0.0
    for i, r in enumerate(hasil, 1):
        for c in range(2, 13):
            ws.cell(row=5 + i, column=c).border = border
        ws.cell(row=5 + i, column=2, value=i).alignment = Alignment(horizontal='center')
        ws.cell(row=5 + i, column=3, value=r['nama'])
        ws.cell(row=5 + i, column=4, value=r['nip'])
        ws.cell(row=5 + i, column=5, value=r['status_peg'])
        ws.cell(row=5 + i, column=6, value=r['jabatan'])
        ws.cell(row=5 + i, column=7, value=r['class_id'] or '').alignment = Alignment(horizontal='center')
        if r['tunjangan'] > 0:
            ws.cell(row=5 + i, column=8, value=r['tunjangan']).number_format = '#,##0.00'
        if r['persen_pot'] > 0:
            ws.cell(row=5 + i, column=9, value=r['persen_pot']).number_format = '0.00'
        if r['nilai_pot'] > 0:
            ws.cell(row=5 + i, column=10, value=r['nilai_pot']).number_format = '#,##0.00'
        if r['jumlah_pot'] > 0:
            ws.cell(row=5 + i, column=11, value=r['jumlah_pot']).number_format = '#,##0.00'
        if r['dibayarkan'] > 0:
            ws.cell(row=5 + i, column=12, value=r['dibayarkan']).number_format = '#,##0.00'
        grand_total += r['dibayarkan']

    last_row = 5 + len(hasil) + 1
    for c in range(2, 13):
        ws.cell(row=last_row, column=c).border = border
    ws.merge_cells(start_row=last_row, start_column=2, end_row=last_row, end_column=11)
    ws.cell(row=last_row, column=2, value='Total').font = Font(bold=True)
    ws.cell(row=last_row, column=12, value=grand_total).number_format = '#,##0.00'

    buf = BytesIO()
    _sanitize_workbook(wb)
    wb.save(buf)
    buf.seek(0)
    return send_file(
        buf,
        as_attachment=True,
        download_name=f"Rincian_Pembayaran_Tunjangan_{tgl_awal:%Y%m%d}_{tgl_akhir:%Y%m%d}.xlsx",
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
