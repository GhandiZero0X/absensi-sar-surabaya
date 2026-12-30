"""Controller Laporan & Rekap Dashboard 1 (HTTP adapter ke app.services.export_service)."""

from datetime import datetime
from flask import render_template, request
from sqlalchemy.orm import joinedload

from app.models.organisasi import Pegawai
from app.services.export_service import (
    build_detail_jam_lembur_umum,
    build_rekap_absensi_all,
    build_rekap_absensi_individu,
    build_rekap_absensi_log_finger,
    build_rekap_clock_exception,
    build_rekap_daftar_lembur_umum,
    build_rekap_ketidakhadiran_pegawai,
    build_rekap_pelanggaran_disiplin,
    build_rekap_tunjangan_kinerja,
    build_rekap_uang_makan,
    workbook_to_response,
)
from app.services.kepegawaian_service import get_active_unit_kerja_list


def _parse_unit_ids():
    unit_list = request.form.getlist('unit_kerja[]')
    if not unit_list:
        return None, ({'error': 'Unit kosong'}, 400)
    try:
        return [int(u) for u in unit_list], None
    except ValueError:
        return None, ({'error': 'Unit Kerja ID harus berupa angka'}, 400)


def _parse_date_pair():
    tgl_awal_str = request.form.get('tgl_awal', '')
    tgl_akhir_str = request.form.get('tgl_akhir', '')
    if not tgl_awal_str or not tgl_akhir_str:
        return None, None, ({'error': 'Unit kosong atau format tanggal salah'}, 400)
    try:
        return (
            datetime.strptime(tgl_awal_str, '%Y-%m-%d').date(),
            datetime.strptime(tgl_akhir_str, '%Y-%m-%d').date(),
            None,
        )
    except ValueError:
        return None, None, ({'error': 'Format tanggal tidak valid'}, 400)


# ==============================================================================
# LEMBUR UMUM
# ==============================================================================

def laporan_cetak_daftar_lembur_umum():
    return render_template(
        'pages/dashboard_1/Laporan Cetak Daftar Lembur Umum.html',
        unit_kerja_list=get_active_unit_kerja_list(),
    )


def export_rekap_daftar_lembur_umum():
    bulan_str = request.form.get('bulan', '')
    unit_ids, err = _parse_unit_ids()
    if err or not bulan_str:
        return err or ({'error': 'Unit atau bulan kosong'}, 400)
    wb, filename, build_err = build_rekap_daftar_lembur_umum(unit_ids, bulan_str)
    if build_err:
        return {'error': build_err}, 400
    return workbook_to_response(wb, filename)


def export_detail_jam_lembur_umum():
    bulan_str = request.form.get('bulan', '')
    unit_ids, err = _parse_unit_ids()
    if err or not bulan_str:
        return err or ({'error': 'Unit atau bulan kosong'}, 400)
    wb, filename, build_err = build_detail_jam_lembur_umum(unit_ids, bulan_str)
    if build_err:
        return {'error': build_err}, 400
    return workbook_to_response(wb, filename)


# ==============================================================================
# REKAP ABSENSI ALL & INDIVIDU
# ==============================================================================

def laporan_rekap_absensi_all():
    return render_template(
        'pages/dashboard_1/Laporan Rekap Absensi All.html',
        unit_kerja_list=get_active_unit_kerja_list(),
    )


def export_rekap_absensi_all():
    unit_ids, err = _parse_unit_ids()
    if err:
        return err
    tgl_awal, tgl_akhir, d_err = _parse_date_pair()
    if d_err:
        return d_err

    wb, filename, build_err = build_rekap_absensi_all(
        unit_ids,
        tgl_awal,
        tgl_akhir,
        request.form.get('nama_eselon3', ''),
        request.form.get('pangkat_eselon3', ''),
        request.form.get('petugas1', ''),
        request.form.get('petugas2', ''),
    )
    if build_err:
        return {'error': build_err}, 400
    return workbook_to_response(wb, filename)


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
    tgl_awal, tgl_akhir, d_err = _parse_date_pair()
    if not nip_list or d_err:
        return {'error': 'NIP atau tanggal kosong'}, 400

    wb, filename, build_err = build_rekap_absensi_individu(nip_list, tgl_awal, tgl_akhir)
    if build_err:
        return {'error': build_err}, 400
    return workbook_to_response(wb, filename)


# ==============================================================================
# LOG FINGER & CLOCK EXCEPTION
# ==============================================================================

def laporan_rekap_absensi_log_finger():
    return render_template(
        'pages/dashboard_1/Laporan Rekap Absensi Log Finger.html',
        unit_kerja_list=get_active_unit_kerja_list(),
    )


def export_rekap_absensi_log_finger():
    unit_ids, err = _parse_unit_ids()
    if err:
        return err
    tgl_awal_str = request.form.get('tgl_awal', '')
    tgl_akhir_str = request.form.get('tgl_akhir', '')
    if not tgl_awal_str or not tgl_akhir_str:
        return {'error': 'Unit kosong atau format tanggal salah'}, 400

    wb, filename, build_err = build_rekap_absensi_log_finger(unit_ids, tgl_awal_str, tgl_akhir_str)
    if build_err:
        return {'error': build_err}, 400
    return workbook_to_response(wb, filename)


def laporan_rekap_clock_exception():
    return render_template(
        'pages/dashboard_1/Laporan Rekap Clock Exception.html',
        unit_kerja_list=get_active_unit_kerja_list(),
    )


def export_rekap_clock_exception():
    unit_ids, err = _parse_unit_ids()
    if err:
        return err
    tgl_awal, tgl_akhir, d_err = _parse_date_pair()
    if d_err:
        return d_err

    wb, filename, build_err = build_rekap_clock_exception(unit_ids, tgl_awal, tgl_akhir)
    if build_err:
        return {'error': build_err}, 400
    return workbook_to_response(wb, filename)


# ==============================================================================
# KETIDAKHADIRAN, PELANGGARAN DISIPLIN, UANG MAKAN, TUNKIN
# ==============================================================================

def laporan_rekap_ketidakhadiran_pegawai():
    return render_template(
        'pages/dashboard_1/Laporan Rekap Ketidakhadiran Pegawai.html',
        unit_kerja_list=get_active_unit_kerja_list(),
    )


def export_rekap_ketidakhadiran_pegawai():
    unit_ids, err = _parse_unit_ids()
    if err:
        return err
    tgl_awal, tgl_akhir, d_err = _parse_date_pair()
    if d_err:
        return d_err
    jenis_list = request.form.getlist('jenis[]')

    wb, filename, build_err = build_rekap_ketidakhadiran_pegawai(unit_ids, jenis_list, tgl_awal, tgl_akhir)
    if build_err:
        return {'error': build_err}, 400
    return workbook_to_response(wb, filename)


def laporan_rekap_pelanggaran_disiplin():
    return render_template(
        'pages/dashboard_1/Laporan Rekap Pelanggaran Disiplin.html',
        unit_kerja_list=get_active_unit_kerja_list(),
    )


def export_rekap_pelanggaran_disiplin():
    unit_ids, err = _parse_unit_ids()
    if err:
        return err
    tgl_awal, tgl_akhir, d_err = _parse_date_pair()
    if d_err:
        return d_err

    wb, filename, build_err = build_rekap_pelanggaran_disiplin(unit_ids, tgl_awal, tgl_akhir)
    if build_err:
        return {'error': build_err}, 400
    return workbook_to_response(wb, filename)


def laporan_rekap_uang_makan():
    return render_template(
        'pages/dashboard_1/Laporan Rekap Uang Makan.html',
        unit_kerja_list=get_active_unit_kerja_list(),
    )


def export_rekap_uang_makan():
    bulan_str = request.form.get('bulan', '')
    unit_ids, err = _parse_unit_ids()
    if err or not bulan_str:
        return err or ({'error': 'Unit atau bulan kosong'}, 400)

    wb, filename, build_err = build_rekap_uang_makan(
        unit_ids,
        bulan_str,
        request.form.get('staf_kepegawaian', ''),
        request.form.get('kasubag_umum', ''),
    )
    if build_err:
        return {'error': build_err}, 400
    return workbook_to_response(wb, filename)


def laporan_rekap_tunjangan_kinerja():
    return render_template(
        'pages/dashboard_1/Laporan Rincian Pembayaran Tunjangan.html',
        unit_kerja_list=get_active_unit_kerja_list(),
    )


def export_rekap_tunjangan_kinerja():
    unit_ids, err = _parse_unit_ids()
    if err:
        return err
    tgl_awal, tgl_akhir, d_err = _parse_date_pair()
    if d_err:
        return d_err

    wb, filename, build_err = build_rekap_tunjangan_kinerja(unit_ids, tgl_awal, tgl_akhir)
    if build_err:
        return {'error': build_err}, 400
    return workbook_to_response(wb, filename)
