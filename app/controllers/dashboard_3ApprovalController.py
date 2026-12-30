# controllers/dashboard_3ApprovalController.py
from flask import jsonify, render_template, request, session
from app import db
from app.controllers.dashboard_3HomeController import get_active_pegawai
from app.models.kinerja import BukuHarian, SkpPegawai
from app.models.organisasi import Pegawai
from app.utils.security import safe_error_response


def approval_approved():
    """Render halaman Approval - Has Been Approved."""
    peg, _ = get_active_pegawai()
    return render_template('pages/dashboard_3/Approval_Approved.html', pegawai=peg)


def approved_request():
    """Render halaman Approval - Need Approval."""
    peg, _ = get_active_pegawai()
    return render_template('pages/dashboard_3/Approved_Request.html', pegawai=peg)


def _subordinate_ids():
    roles = {str(r).strip().lower() for r in (session.get('roles') or [])}
    if 'superadmin' in roles:
        return None  # semua pegawai
    peg, _ = get_active_pegawai()
    if not peg:
        return []
    subs = Pegawai.query.filter_by(nip_atasan=peg.nip).all()
    return [s.id for s in subs]


def api_kinerja_approval_pending():
    """Daftar Buku Harian (pending) & SKP (submitted) bawahan yang menunggu persetujuan."""
    try:
        sub_ids = _subordinate_ids()
        if sub_ids is not None and not sub_ids:
            return jsonify({'success': True, 'data': []})

        bh_q = db.session.query(BukuHarian, Pegawai).join(Pegawai, BukuHarian.pegawai_id == Pegawai.id).filter(
            BukuHarian.status_approval == 'pending'
        )
        skp_q = db.session.query(SkpPegawai, Pegawai).join(Pegawai, SkpPegawai.pegawai_id == Pegawai.id).filter(
            SkpPegawai.status == 'submitted'
        )
        if sub_ids is not None:
            bh_q = bh_q.filter(BukuHarian.pegawai_id.in_(sub_ids))
            skp_q = skp_q.filter(SkpPegawai.pegawai_id.in_(sub_ids))

        items = []
        for bh, p in bh_q.order_by(BukuHarian.tgl_kegiatan.desc()).limit(100).all():
            items.append({
                'type': 'buku_harian',
                'id': bh.id,
                'nip': p.nip,
                'nama': p.nama,
                'tanggal': bh.tgl_kegiatan.isoformat() if bh.tgl_kegiatan else '',
                'kategori': f'Buku Harian ({bh.unsur})',
                'deskripsi': bh.deskripsi,
                'detail': f'{float(bh.qty or 0)} {bh.satuan_qty or ""} | AK: {float(bh.angka_kredit or 0)}',
                'status': bh.status_approval,
            })
        for skp, p in skp_q.order_by(SkpPegawai.tahun.desc(), SkpPegawai.id.desc()).limit(100).all():
            items.append({
                'type': 'skp',
                'id': skp.id,
                'nip': p.nip,
                'nama': p.nama,
                'tanggal': skp.tgl_mulai.isoformat() if skp.tgl_mulai else str(skp.tahun),
                'kategori': f'SKP {skp.tahun}',
                'deskripsi': skp.deskripsi,
                'detail': f'Target {float(skp.target_qty or 0)} {skp.satuan_qty or ""} | Mutu {float(skp.target_mutu or 0)}%',
                'status': skp.status,
            })
        return jsonify({'success': True, 'data': items})
    except Exception as e:
        return safe_error_response('Gagal memuat daftar permintaan persetujuan.', 500, exc=e, extra={'data': []})


def api_kinerja_approval_decide():
    """Setujui atau tolak Buku Harian / SKP bawahan sesuai hierarki."""
    try:
        data = request.get_json(silent=True) or {}
        item_type = (data.get('type') or '').strip().lower()
        item_id = data.get('id')
        action = (data.get('action') or '').strip().lower()
        catatan = (data.get('catatan') or '').strip()

        if item_type not in ('buku_harian', 'skp') or action not in ('approved', 'rejected') or not str(item_id or '').isdigit():
            return jsonify({'success': False, 'error': 'Parameter persetujuan tidak valid.'}), 400

        sub_ids = _subordinate_ids()
        peg_approver, _ = get_active_pegawai()

        if item_type == 'buku_harian':
            rec = db.session.get(BukuHarian, int(item_id))
            if not rec:
                return jsonify({'success': False, 'error': 'Data buku harian tidak ditemukan.'}), 404
            if sub_ids is not None and rec.pegawai_id not in sub_ids:
                return jsonify({'success': False, 'error': 'Anda bukan atasan langsung dari pegawai ini.'}), 403
            rec.status_approval = action
            rec.catatan_atasan = catatan or None
            rec.approved_by_id = peg_approver.id if peg_approver else None
        else:
            rec = db.session.get(SkpPegawai, int(item_id))
            if not rec:
                return jsonify({'success': False, 'error': 'Data SKP tidak ditemukan.'}), 404
            if sub_ids is not None and rec.pegawai_id not in sub_ids:
                return jsonify({'success': False, 'error': 'Anda bukan penilai dari pegawai ini.'}), 403
            rec.status = action
            if peg_approver:
                rec.penilai_id = peg_approver.id

        db.session.commit()
        return jsonify({'success': True, 'message': f'Pengajuan berhasil di-{action}.'})
    except Exception as e:
        db.session.rollback()
        return safe_error_response('Gagal memproses persetujuan.', 500, exc=e)


def api_kinerja_approval_history():
    """Daftar Buku Harian & SKP yang sudah diputuskan (approved/rejected)."""
    try:
        sub_ids = _subordinate_ids()
        if sub_ids is not None and not sub_ids:
            return jsonify({'success': True, 'data': []})

        bh_q = db.session.query(BukuHarian, Pegawai).join(Pegawai, BukuHarian.pegawai_id == Pegawai.id).filter(
            BukuHarian.status_approval.in_(['approved', 'rejected'])
        )
        skp_q = db.session.query(SkpPegawai, Pegawai).join(Pegawai, SkpPegawai.pegawai_id == Pegawai.id).filter(
            SkpPegawai.status.in_(['approved', 'rejected'])
        )
        if sub_ids is not None:
            bh_q = bh_q.filter(BukuHarian.pegawai_id.in_(sub_ids))
            skp_q = skp_q.filter(SkpPegawai.pegawai_id.in_(sub_ids))

        items = []
        for bh, p in bh_q.order_by(BukuHarian.updated_at.desc()).limit(100).all():
            items.append({
                'type': 'buku_harian',
                'id': bh.id,
                'nip': p.nip,
                'nama': p.nama,
                'tanggal': bh.tgl_kegiatan.isoformat() if bh.tgl_kegiatan else '',
                'kategori': f'Buku Harian ({bh.unsur})',
                'deskripsi': bh.deskripsi,
                'catatan': bh.catatan_atasan or '-',
                'status': bh.status_approval,
            })
        for skp, p in skp_q.order_by(SkpPegawai.updated_at.desc()).limit(100).all():
            items.append({
                'type': 'skp',
                'id': skp.id,
                'nip': p.nip,
                'nama': p.nama,
                'tanggal': skp.tgl_mulai.isoformat() if skp.tgl_mulai else str(skp.tahun),
                'kategori': f'SKP {skp.tahun}',
                'deskripsi': skp.deskripsi,
                'catatan': '-',
                'status': skp.status,
            })
        return jsonify({'success': True, 'data': items})
    except Exception as e:
        return safe_error_response('Gagal memuat riwayat persetujuan.', 500, exc=e, extra={'data': []})
