import io
from datetime import datetime
import xlsxwriter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from flask import render_template, request, jsonify, send_file, session
from app import db
from app.models.organisasi import Pegawai
from app.models.siaga import OtorisasiSiaga, JadwalSiaga
from app.utils.security import get_current_actor, sanitize_excel_cell, safe_error_response
from app.services.datetime_service import jakarta_now


def _check_otorisasi_export_role(tipe):
    roles = {str(r).strip().lower() for r in (session.get('roles') or [])}
    if 'superadmin' in roles:
        return True
    if tipe == 'kasiops':
        return 'kasi_operasi' in roles
    return 'kakansar' in roles


def _query_otorisasi(level_oto, is_sudah=False, field1='', value1='', field2='', value2=''):
    allowed_fields = {
        'Perihal': OtorisasiSiaga.perihal,
        'Keterangan': OtorisasiSiaga.keterangan,
        'Jabatan': OtorisasiSiaga.jabatan_approver,
    }
    query = db.session.query(OtorisasiSiaga, Pegawai).outerjoin(
        Pegawai, OtorisasiSiaga.approver_nip == Pegawai.nip
    ).filter(
        OtorisasiSiaga.level_oto == level_oto,
        OtorisasiSiaga.trx == 'Jadwal Piket Siaga',
    )
    if is_sudah:
        query = query.filter(OtorisasiSiaga.status_act >= 0)
        if field1 in allowed_fields and value1:
            query = query.filter(allowed_fields[field1].ilike(f'%{value1}%'))
        if field2 in allowed_fields and value2:
            query = query.filter(allowed_fields[field2].ilike(f'%{value2}%'))
        query = query.order_by(OtorisasiSiaga.tahun.desc(), OtorisasiSiaga.bulan.desc(), OtorisasiSiaga.updated_at.desc())
    else:
        query = query.filter(OtorisasiSiaga.status_act == -1).order_by(OtorisasiSiaga.tgl_pengajuan.desc())

    return query.limit(500).all()


def get_otorisasi_kasiops_belum_data():
    return [
        {
            'no': i,
            'perihal': o.perihal or '-',
            'personil': p.nama if p else '-',
            'jabatan': o.jabatan_approver or '-',
            'keterangan': o.keterangan or '-',
            'act': o.status_act,
        }
        for i, (o, p) in enumerate(_query_otorisasi(1, False), 1)
    ]


def get_otorisasi_kasiops_sudah_data():
    return [
        {
            'no': i,
            'perihal': o.perihal or '-',
            'personil': p.nama if p else '-',
            'jabatan': o.jabatan_approver or '-',
            'keterangan': o.keterangan or '-',
            'act': o.status_act,
        }
        for i, (o, p) in enumerate(_query_otorisasi(1, True), 1)
    ]


def get_otorisasi_kakansar_belum_data():
    return [
        {
            'no': i,
            'perihal': o.perihal or '-',
            'personil': p.nama if p else '-',
            'jabatan': o.jabatan_approver or '-',
            'keterangan': o.keterangan or '-',
            'act': o.status_act,
        }
        for i, (o, p) in enumerate(_query_otorisasi(2, False), 1)
    ]


def get_otorisasi_kakansar_sudah_data():
    return [
        {
            'no': i,
            'perihal': o.perihal or '-',
            'personil': p.nama if p else '-',
            'jabatan': o.jabatan_approver or '-',
            'keterangan': o.keterangan or '-',
            'act': o.status_act,
        }
        for i, (o, p) in enumerate(_query_otorisasi(2, True), 1)
    ]


def export_otorisasi_excel():
    try:
        tipe = request.args.get('tipe', 'kasiops')
        if not _check_otorisasi_export_role(tipe):
            return jsonify({'success': False, 'error': 'Anda tidak memiliki hak akses untuk export ini.'}), 403
        status = request.args.get('status', 'belum')
        if tipe == 'kasiops':
            results = get_otorisasi_kasiops_belum_data() if status == 'belum' else get_otorisasi_kasiops_sudah_data()
        else:
            results = get_otorisasi_kakansar_belum_data() if status == 'belum' else get_otorisasi_kakansar_sudah_data()

        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        worksheet = workbook.add_worksheet('Otorisasi')
        header_fmt = workbook.add_format({'bold': True, 'bg_color': '#EB6831', 'font_color': 'white', 'border': 1, 'align': 'center'})
        cell_fmt = workbook.add_format({'border': 1, 'align': 'left', 'text_wrap': True})
        center_fmt = workbook.add_format({'border': 1, 'align': 'center'})

        worksheet.set_column('A:A', 5)
        worksheet.set_column('B:B', 25)
        worksheet.set_column('C:C', 25)
        worksheet.set_column('D:D', 20)
        worksheet.set_column('E:E', 30)
        worksheet.set_column('F:F', 12)

        headers = ['No', 'Perihal', 'Personil', 'Jabatan', 'Keterangan', 'Status']
        for col, h in enumerate(headers):
            worksheet.write(0, col, h, header_fmt)

        for row, item in enumerate(results, 1):
            act = item.get('act', -1)
            status_text = 'Release' if act == 3 else ('Reject' if act == 0 else 'Pending')
            worksheet.write(row, 0, item.get('no', row), center_fmt)
            worksheet.write(row, 1, sanitize_excel_cell(item.get('perihal', '-')), cell_fmt)
            worksheet.write(row, 2, sanitize_excel_cell(item.get('personil', '-')), cell_fmt)
            worksheet.write(row, 3, sanitize_excel_cell(item.get('jabatan', '-')), cell_fmt)
            worksheet.write(row, 4, sanitize_excel_cell(item.get('keterangan', '-')), cell_fmt)
            worksheet.write(row, 5, status_text, center_fmt)

        workbook.close()
        output.seek(0)
        return send_file(
            output,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            as_attachment=True,
            download_name=f'Otorisasi_{tipe}_{status}_{jakarta_now().strftime("%Y%m%d_%H%M%S")}.xlsx',
        )
    except Exception as e:
        return safe_error_response('Gagal export Excel.', 500, exc=e)


def export_otorisasi_pdf():
    try:
        tipe = request.args.get('tipe', 'kasiops')
        if not _check_otorisasi_export_role(tipe):
            return jsonify({'success': False, 'error': 'Anda tidak memiliki hak akses untuk export ini.'}), 403
        status = request.args.get('status', 'belum')
        if tipe == 'kasiops':
            results = get_otorisasi_kasiops_belum_data() if status == 'belum' else get_otorisasi_kasiops_sudah_data()
            title = f'Daftar Pengajuan {"Belum" if status == "belum" else "Sudah"} Persetujuan (Kasi Ops)'
        else:
            results = get_otorisasi_kakansar_belum_data() if status == 'belum' else get_otorisasi_kakansar_sudah_data()
            title = f'Daftar Pengajuan {"Belum" if status == "belum" else "Sudah"} Persetujuan (Kepala Kantor)'

        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=landscape(A4), rightMargin=30, leftMargin=30, topMargin=30, bottomMargin=30)
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle('CustomTitle', parent=styles['Heading1'], fontSize=14, spaceAfter=20, alignment=1)

        table_data = [['No', 'Perihal', 'Personil', 'Jabatan', 'Keterangan', 'Status']]
        for item in results:
            act = item.get('act', -1)
            status_text = 'Release' if act == 3 else ('Reject' if act == 0 else 'Pending')
            table_data.append([
                str(item.get('no', '')),
                item.get('perihal', '-'),
                item.get('personil', '-'),
                item.get('jabatan', '-'),
                item.get('keterangan', '-'),
                status_text,
            ])

        table = Table(table_data, colWidths=[30, 180, 150, 120, 200, 80], repeatRows=1)
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#EB6831')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 9),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('FONTSIZE', (0, 1), (-1, -1), 8),
        ]))
        doc.build([Paragraph(title, title_style), Spacer(1, 10), table])
        buffer.seek(0)
        return send_file(
            buffer,
            mimetype='application/pdf',
            as_attachment=True,
            download_name=f'Otorisasi_{tipe}_{status}_{jakarta_now().strftime("%Y%m%d_%H%M%S")}.pdf',
        )
    except Exception as e:
        return safe_error_response('Gagal export PDF.', 500, exc=e)


def otorisasi_persetujuan_kepala_kantor():
    return render_template('pages/dashboard_2/Otorisasi_Persetujuan_Kepala_Kantor.html')


def api_otorisasi_kakansar_belum():
    try:
        rows = _query_otorisasi(2, False)
        return jsonify({
            'success': True,
            'data': [
                {
                    'no': i,
                    'guid_oto': o.guid_oto,
                    'perihal': o.perihal or '-',
                    'keterangan': o.keterangan or '-',
                    'jabatan': o.jabatan_approver or '-',
                    'personil': p.nama if p else '-',
                    'bulan': o.bulan,
                    'tahun': o.tahun,
                }
                for i, (o, p) in enumerate(rows, 1)
            ],
        })
    except Exception:
        return jsonify({'success': False, 'error': 'Gagal memuat data', 'data': []})


def api_otorisasi_kakansar_approve():
    try:
        data = request.get_json(silent=True) or {}
        guid_oto = str(data.get('guid_oto', '')).strip()
        act = str(data.get('act', '')).strip()
        keterangan = str(data.get('keterangan', '')).strip()

        if not guid_oto or act not in ('0', '3'):
            return jsonify({'success': False, 'error': 'Parameter tidak valid'})

        oto = OtorisasiSiaga.query.filter_by(guid_oto=guid_oto, level_oto=2).first()
        if not oto:
            return jsonify({'success': False, 'error': 'Data tidak ditemukan'})

        oto.status_act = int(act)
        oto.keterangan = keterangan
        oto.approver_nip = get_current_actor()
        oto.tgl_keputusan = jakarta_now()

        if act == '0' and oto.unit_kerja_id:
            JadwalSiaga.query.filter(
                JadwalSiaga.unit_kerja_id == oto.unit_kerja_id,
                db.func.month(JadwalSiaga.tgl_siaga) == oto.bulan,
                db.func.year(JadwalSiaga.tgl_siaga) == oto.tahun,
            ).update({'status_code': 0}, synchronize_session=False)
        elif act == '3':
            if not OtorisasiSiaga.query.filter_by(guid_oto=guid_oto, level_oto=3).first():
                db.session.add(
                    OtorisasiSiaga(
                        guid_oto=guid_oto,
                        unit_kerja_id=oto.unit_kerja_id,
                        trx=oto.trx,
                        bulan=oto.bulan,
                        tahun=oto.tahun,
                        level_oto=3,
                        status_act=-1,
                        approver_nip=get_current_actor(),
                        jabatan_approver='Admin',
                        perihal=oto.perihal,
                        keterangan='-',
                    )
                )

        db.session.commit()
        return jsonify({'success': True, 'message': 'Data berhasil diproses'})
    except Exception:
        db.session.rollback()
        return jsonify({'success': False, 'error': 'Gagal memproses otorisasi'})


def api_otorisasi_kakansar_sudah():
    try:
        rows = _query_otorisasi(
            2,
            True,
            request.args.get('field1', ''),
            request.args.get('value1', '').strip(),
            request.args.get('field2', ''),
            request.args.get('value2', '').strip(),
        )
        data = []
        for i, (oto, peg) in enumerate(rows, 1):
            locked = bool(OtorisasiSiaga.query.filter_by(guid_oto=oto.guid_oto, level_oto=3, status_act=3).first())
            data.append({
                'no': i,
                'guid_oto': oto.guid_oto,
                'perihal': oto.perihal or '-',
                'keterangan': oto.keterangan or '-',
                'jabatan': oto.jabatan_approver or '-',
                'personil': peg.nama if peg else '-',
                'act': oto.status_act,
                'act_text': 'Release' if oto.status_act == 3 else ('Reject' if oto.status_act == 0 else '-'),
                'is_locked': locked,
            })
        return jsonify({'success': True, 'data': data})
    except Exception:
        return jsonify({'success': False, 'error': 'Gagal memuat data', 'data': []})


def api_otorisasi_kakansar_undo():
    try:
        data = request.get_json(silent=True) or {}
        guid_oto = str(data.get('guid_oto', '')).strip()
        if not guid_oto:
            return jsonify({'success': False, 'error': 'GUID Otorisasi tidak boleh kosong'})
        if OtorisasiSiaga.query.filter_by(guid_oto=guid_oto, level_oto=3, status_act=3).first():
            return jsonify({'success': False, 'error': 'Tidak bisa dibatalkan, proses level berikutnya sudah selesai'})

        oto = OtorisasiSiaga.query.filter_by(guid_oto=guid_oto, level_oto=2).first()
        if not oto:
            return jsonify({'success': False, 'error': 'Data tidak ditemukan'})
        oto.status_act = -1
        oto.tgl_keputusan = None
        db.session.commit()
        return jsonify({'success': True, 'message': 'Keputusan berhasil dibatalkan'})
    except Exception:
        db.session.rollback()
        return jsonify({'success': False, 'error': 'Gagal membatalkan keputusan'})


def api_otorisasi_kakansar_filter_fields():
    return jsonify({
        'success': True,
        'data': [
            {'field_id': 'Perihal', 'field_name': 'Perihal'},
            {'field_id': 'Keterangan', 'field_name': 'Keterangan'},
            {'field_id': 'Jabatan', 'field_name': 'Jabatan'},
        ],
    })


def otorisasi_persetujuan_kepala_seksi_operasi():
    return render_template('pages/dashboard_2/Otorisasi_Persetujuan_Kepala_Seksi_Operasi.html')


def api_otorisasi_kasiops_belum():
    try:
        rows = _query_otorisasi(1, False)
        return jsonify({
            'success': True,
            'data': [
                {
                    'no': i,
                    'guid_oto': o.guid_oto,
                    'perihal': o.perihal or '-',
                    'keterangan': o.keterangan or '-',
                    'jabatan': o.jabatan_approver or '-',
                    'personil': p.nama if p else '-',
                    'bulan': o.bulan,
                    'tahun': o.tahun,
                }
                for i, (o, p) in enumerate(rows, 1)
            ],
        })
    except Exception:
        return jsonify({'success': False, 'error': 'Gagal memuat data', 'data': []})


def api_otorisasi_kasiops_approve():
    try:
        data = request.get_json(silent=True) or {}
        guid_oto = str(data.get('guid_oto', '')).strip()
        act = str(data.get('act', '')).strip()
        keterangan = str(data.get('keterangan', '')).strip()

        if not guid_oto or act not in ('0', '3'):
            return jsonify({'success': False, 'error': 'Parameter tidak valid'})

        oto = OtorisasiSiaga.query.filter_by(guid_oto=guid_oto, level_oto=1).first()
        if not oto:
            return jsonify({'success': False, 'error': 'Data tidak ditemukan'})

        oto.status_act = int(act)
        oto.keterangan = keterangan
        oto.approver_nip = get_current_actor()
        oto.tgl_keputusan = jakarta_now()

        if act == '3':
            oto_l2 = OtorisasiSiaga.query.filter_by(guid_oto=guid_oto, level_oto=2).first()
            if oto_l2:
                oto_l2.status_act = -1

        db.session.commit()
        return jsonify({'success': True, 'message': 'Data berhasil diproses'})
    except Exception:
        db.session.rollback()
        return jsonify({'success': False, 'error': 'Gagal memproses otorisasi'})


def api_otorisasi_kasiops_sudah():
    try:
        rows = _query_otorisasi(
            1,
            True,
            request.args.get('field1', ''),
            request.args.get('value1', '').strip(),
            request.args.get('field2', ''),
            request.args.get('value2', '').strip(),
        )
        data = []
        for i, (oto, peg) in enumerate(rows, 1):
            oto_l2 = OtorisasiSiaga.query.filter_by(guid_oto=oto.guid_oto, level_oto=2).first()
            is_locked = bool(oto_l2 and oto_l2.status_act is not None and oto_l2.status_act > -1)
            data.append({
                'no': i,
                'guid_oto': oto.guid_oto,
                'perihal': oto.perihal or '-',
                'keterangan': oto.keterangan or '-',
                'jabatan': oto.jabatan_approver or '-',
                'personil': peg.nama if peg else '-',
                'act': oto.status_act,
                'act_text': 'Release' if oto.status_act == 3 else ('Reject' if oto.status_act == 0 else '-'),
                'is_locked': is_locked,
            })
        return jsonify({'success': True, 'data': data})
    except Exception:
        return jsonify({'success': False, 'error': 'Gagal memuat data', 'data': []})


def api_otorisasi_kasiops_undo():
    try:
        data = request.get_json(silent=True) or {}
        guid_oto = str(data.get('guid_oto', '')).strip()
        if not guid_oto:
            return jsonify({'success': False, 'error': 'GUID Otorisasi tidak boleh kosong'})

        oto_l2 = OtorisasiSiaga.query.filter_by(guid_oto=guid_oto, level_oto=2).first()
        if oto_l2 and oto_l2.status_act is not None and oto_l2.status_act > -1:
            return jsonify({'success': False, 'error': 'Tidak bisa dibatalkan, Kakansar sudah memutuskan'})

        oto = OtorisasiSiaga.query.filter_by(guid_oto=guid_oto, level_oto=1).first()
        if not oto:
            return jsonify({'success': False, 'error': 'Data tidak ditemukan'})
        oto.status_act = -1
        oto.tgl_keputusan = None
        db.session.commit()
        return jsonify({'success': True, 'message': 'Keputusan berhasil dibatalkan'})
    except Exception:
        db.session.rollback()
        return jsonify({'success': False, 'error': 'Gagal membatalkan keputusan'})


def api_otorisasi_kasiops_filter_fields():
    return api_otorisasi_kakansar_filter_fields()
