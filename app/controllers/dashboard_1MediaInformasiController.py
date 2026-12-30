import os
import uuid
from datetime import date, datetime
from flask import render_template, request, jsonify, session, current_app, url_for
from werkzeug.utils import secure_filename
from app import db
from app.models.konten import MediaInformasi
from app.utils.security import get_current_actor, safe_error_response, validate_image_upload
from app.services.datetime_service import jakarta_today

ALLOWED_EXTENSIONS = {'jpg', 'jpeg', 'png', 'webp'}
SLIDE_UPLOAD_SUBFOLDER = 'static_home/img/slides'
TOTAL_HERO_SLOTS = 5


def media_informasi():
    return render_template('pages/dashboard_1/Media Informasi.html')


def media_informasi_detail():
    return render_template('pages/dashboard_1/Media Informasi Slide JPG.html')


def _allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def _serialize_media(row):
    return {
        'med_infor_id': row.id,
        'trx': row.tipe,
        'nama_file': row.judul_file,
        'deskripsi': row.deskripsi,
        'publish_date_start': row.publish_start.isoformat() if row.publish_start else None,
        'publish_date_end': row.publish_end.isoformat() if row.publish_end else None,
        'is_aktif': 'Y' if row.is_aktif else 'N',
        'pic': row.pic,
        'alamat': row.alamat,
        'update_by': row.created_by,
        'update_date': row.updated_at.isoformat() if row.updated_at else None,
    }


def save_media_informasi():
    data = request.get_json(silent=True) or {}
    deskripsi = (data.get('deskripsi') or '').strip()
    tgl_mulai = data.get('tgl_mulai')
    tgl_akhir = data.get('tgl_akhir')
    is_aktif_raw = (data.get('is_aktif') or '').strip().upper()

    if not deskripsi:
        return jsonify({'success': False, 'message': 'Deskripsi wajib diisi.'}), 400
    if is_aktif_raw not in ('Y', 'N'):
        return jsonify({'success': False, 'message': 'Isi Aktif harus Y atau N.'}), 400

    try:
        publish_start = datetime.strptime(tgl_mulai, '%Y-%m-%d').date() if tgl_mulai else None
        publish_end = datetime.strptime(tgl_akhir, '%Y-%m-%d').date() if tgl_akhir else None
    except ValueError:
        return jsonify({'success': False, 'message': 'Format tanggal tidak valid.'}), 400

    media = MediaInformasi(
        tipe='pengumuman',
        judul_file='none.jpg',
        deskripsi=deskripsi,
        publish_start=publish_start,
        publish_end=publish_end,
        is_aktif=(is_aktif_raw == 'Y'),
        pic=session.get('nama'),
        alamat='-',
        created_by=get_current_actor(),
    )

    try:
        db.session.add(media)
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal menyimpan pengumuman.', 500, exc=e, key='message')

    return jsonify({'success': True, 'message': 'Pengumuman berhasil disimpan.', 'data': _serialize_media(media)})


def save_media_informasi_slide():
    if 'file' not in request.files:
        return jsonify({'success': False, 'message': 'File wajib diupload.'}), 400

    file = request.files['file']
    is_valid, ext, error_msg = validate_image_upload(file, ALLOWED_EXTENSIONS)
    if not is_valid:
        return jsonify({'success': False, 'message': error_msg}), 400

    tgl_mulai = request.form.get('tgl_mulai')
    tgl_akhir = request.form.get('tgl_akhir')
    is_aktif_raw = (request.form.get('is_aktif') or '').strip().upper()
    if is_aktif_raw not in ('Y', 'N'):
        return jsonify({'success': False, 'message': 'Isi Aktif harus Y atau N.'}), 400

    try:
        publish_start = datetime.strptime(tgl_mulai, '%Y-%m-%d').date() if tgl_mulai else None
        publish_end = datetime.strptime(tgl_akhir, '%Y-%m-%d').date() if tgl_akhir else None
    except ValueError:
        return jsonify({'success': False, 'message': 'Format tanggal tidak valid.'}), 400

    cleaned_name = secure_filename(file.filename or '')
    if not cleaned_name or '.' not in cleaned_name:
        original_filename = f'slide.{ext}'
    else:
        original_filename = cleaned_name
    unique_filename = f'{uuid.uuid4().hex}.{ext}'

    upload_dir = os.path.join(current_app.static_folder, SLIDE_UPLOAD_SUBFOLDER)
    os.makedirs(upload_dir, exist_ok=True)
    file_path = os.path.join(upload_dir, unique_filename)

    try:
        file.save(file_path)
    except Exception as e:
        return safe_error_response('Gagal menyimpan file.', 500, exc=e, key='message')

    relative_path = f'{SLIDE_UPLOAD_SUBFOLDER}/{unique_filename}'
    media = MediaInformasi(
        tipe='slide_banner',
        judul_file=unique_filename,
        deskripsi=original_filename,
        publish_start=publish_start,
        publish_end=publish_end,
        is_aktif=(is_aktif_raw == 'Y'),
        pic=session.get('nama'),
        alamat=relative_path,
        created_by=get_current_actor(),
    )

    try:
        db.session.add(media)
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        if os.path.exists(file_path):
            os.remove(file_path)
        return safe_error_response('Gagal menyimpan metadata slide.', 500, exc=e, key='message')

    return jsonify({'success': True, 'message': 'Slide berhasil diupload.', 'data': _serialize_media(media)})


def get_latest_running_text():
    today = jakarta_today()
    media = (
        MediaInformasi.query.filter(
            MediaInformasi.tipe == 'pengumuman',
            MediaInformasi.is_aktif.is_(True),
            (MediaInformasi.publish_start.is_(None)) | (MediaInformasi.publish_start <= today),
            (MediaInformasi.publish_end.is_(None)) | (MediaInformasi.publish_end >= today),
        )
        .order_by(MediaInformasi.id.desc())
        .first()
    )
    return media.deskripsi if media else None


def get_media_informasi_list():
    results = (
        MediaInformasi.query.filter(MediaInformasi.tipe == 'pengumuman')
        .order_by(MediaInformasi.id.desc())
        .all()
    )
    data = [
        {
            'no': i,
            'med_infor_id': row.id,
            'deskripsi': row.deskripsi or '-',
            'tgl_mulai': row.publish_start.strftime('%Y-%m-%d') if row.publish_start else '',
            'tgl_akhir': row.publish_end.strftime('%Y-%m-%d') if row.publish_end else '',
            'upload': row.updated_at.strftime('%Y-%m-%d %H:%M') if row.updated_at else '-',
            'is_aktif': 'Y' if row.is_aktif else 'N',
        }
        for i, row in enumerate(results, 1)
    ]
    return jsonify({'success': True, 'data': data})


def get_media_informasi_by_id(med_infor_id):
    media = MediaInformasi.query.filter_by(id=med_infor_id, tipe='pengumuman').first()
    if not media:
        return jsonify({'success': False, 'message': 'Data tidak ditemukan.'}), 404

    return jsonify({
        'success': True,
        'data': {
            'med_infor_id': media.id,
            'deskripsi': media.deskripsi or '',
            'tgl_mulai': media.publish_start.strftime('%Y-%m-%d') if media.publish_start else '',
            'tgl_akhir': media.publish_end.strftime('%Y-%m-%d') if media.publish_end else '',
            'is_aktif': 'Y' if media.is_aktif else 'N',
        },
    })


def update_media_informasi(med_infor_id):
    media = MediaInformasi.query.filter_by(id=med_infor_id, tipe='pengumuman').first()
    if not media:
        return jsonify({'success': False, 'message': 'Data tidak ditemukan.'}), 404

    data = request.get_json(silent=True) or {}
    deskripsi = (data.get('deskripsi') or '').strip()
    tgl_mulai = data.get('tgl_mulai')
    tgl_akhir = data.get('tgl_akhir')
    is_aktif_raw = (data.get('is_aktif') or '').strip().upper()

    if not deskripsi:
        return jsonify({'success': False, 'message': 'Deskripsi wajib diisi.'}), 400
    if is_aktif_raw not in ('Y', 'N'):
        return jsonify({'success': False, 'message': 'Isi Aktif harus Y atau N.'}), 400

    try:
        publish_start = datetime.strptime(tgl_mulai, '%Y-%m-%d').date() if tgl_mulai else None
        publish_end = datetime.strptime(tgl_akhir, '%Y-%m-%d').date() if tgl_akhir else None
    except ValueError:
        return jsonify({'success': False, 'message': 'Format tanggal tidak valid.'}), 400

    media.deskripsi = deskripsi
    media.publish_start = publish_start
    media.publish_end = publish_end
    media.is_aktif = is_aktif_raw == 'Y'

    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        return jsonify({'success': False, 'message': 'Gagal memperbarui data.'}), 500

    return jsonify({'success': True, 'message': 'Pengumuman berhasil diperbarui.', 'data': _serialize_media(media)})


def nonaktifkan_media_informasi(med_infor_id):
    media = MediaInformasi.query.filter_by(id=med_infor_id, tipe='pengumuman').first()
    if not media:
        return jsonify({'success': False, 'message': 'Data tidak ditemukan.'}), 404

    media.is_aktif = False
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        return jsonify({'success': False, 'message': 'Gagal menonaktifkan data.'}), 500

    return jsonify({'success': True, 'message': 'Data berhasil dinonaktifkan.'})


def get_hero_images():
    today = jakarta_today()
    active_slides = (
        MediaInformasi.query.filter(
            MediaInformasi.tipe == 'slide_banner',
            MediaInformasi.is_aktif.is_(True),
            (MediaInformasi.publish_start.is_(None)) | (MediaInformasi.publish_start <= today),
            (MediaInformasi.publish_end.is_(None)) | (MediaInformasi.publish_end >= today),
        )
        .order_by(MediaInformasi.id.asc())
        .limit(TOTAL_HERO_SLOTS)
        .all()
    )

    hero_images = []
    for i in range(TOTAL_HERO_SLOTS):
        slot_number = i + 1
        if i < len(active_slides) and active_slides[i].alamat and active_slides[i].alamat != '-':
            hero_images.append({
                'slot': slot_number,
                'src': url_for('static', filename=active_slides[i].alamat),
                'is_default': False,
            })
        else:
            hero_images.append({
                'slot': slot_number,
                'src': url_for('static', filename=f'static_home/img/hero_{slot_number}.jpg'),
                'is_default': True,
            })
    return hero_images
