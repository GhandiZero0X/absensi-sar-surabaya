from datetime import date
from app import db
from app.models.organisasi import (
    UnitKerja,
    Jabatan,
    MasterGolongan,
    MasterTunkinClass,
)
from app.models.siaga import MasterFungsionalSiaga


def _get_or_create(model, defaults=None, **lookup):
    instance = model.query.filter_by(**lookup).first()
    if instance:
        return instance, False
    params = dict(lookup)
    if defaults:
        params.update(defaults)
    instance = model(**params)
    db.session.add(instance)
    db.session.flush()
    return instance, True


def seed_master_organisasi():
    """Seed unit kerja, golongan ASN, jabatan SAR, kelas tunkin, dan fungsional siaga."""
    unit_data = [
        ('1', 'SURABAYA', 'kantor_pusat', True, 1),
        ('2', 'JEMBER', 'pos_sar', False, 2),
        ('3', 'TRENGGALEK', 'pos_sar', False, 3),
        ('6', 'BANYUWANGI', 'pos_sar', False, 4),
        ('8', 'SUMENEP', 'pos_sar', False, 5),
        ('10', 'BOJONEGORO', 'pos_sar', False, 6),
        ('11', 'MALANG', 'pos_sar', False, 7),
        ('4', 'KN WIDURA', 'kapal_negara', True, 8),
    ]
    for kode, nama, kategori, is_pusat, urut in unit_data:
        _get_or_create(
            UnitKerja,
            kode_unit=kode,
            defaults={
                'nama_unit': nama,
                'kategori': kategori,
                'is_pusat': is_pusat,
                'urut_report': urut,
                'is_aktif': True,
            },
        )

    gol_data = [
        ('I/a', 'Juru Muda', 1, 16),
        ('I/b', 'Juru Muda Tk.I', 1, 15),
        ('I/c', 'Juru', 1, 14),
        ('I/d', 'Juru Tk.I', 1, 13),
        ('II/a', 'Pengatur Muda', 2, 12),
        ('II/b', 'Pengatur Muda Tk.I', 2, 11),
        ('II/c', 'Pengatur', 2, 10),
        ('II/d', 'Pengatur Tk.I', 2, 9),
        ('III/a', 'Penata Muda', 3, 8),
        ('III/b', 'Penata Muda Tk.I', 3, 7),
        ('III/c', 'Penata', 3, 6),
        ('III/d', 'Penata Tk.I', 3, 5),
        ('IV/a', 'Pembina', 4, 4),
        ('IV/b', 'Pembina Tk.I', 4, 3),
        ('IV/c', 'Pembina Utama Muda', 4, 2),
        ('IV/d', 'Pembina Utama Madya', 4, 1),
        ('IV/e', 'Pembina Utama', 4, 0),
    ]
    for kode, pangkat, grp, urut in gol_data:
        _get_or_create(
            MasterGolongan,
            kode_gol=kode,
            defaults={'pangkat': pangkat, 'group_gol': grp, 'urut_gol': urut},
        )

    # Parent jabatan dulu, baru child
    parent_jabatan = [
        ('10', None, 'Kepala Kantor', 'Kepala Kantor', 'Kepala Kantor Pencarian dan Pertolongan', 'STRUKTURAL', 1),
        ('1010', '10', 'Kasubag Umum', 'Subbagian Umum', 'Kepala Subbagian Umum', 'STRUKTURAL', 2),
        ('1020', '10', 'Kasi Ops dan Siaga', 'Seksi Operasi dan Siaga', 'Kepala Seksi Operasi dan Siaga Pencarian dan Pertolongan', 'STRUKTURAL', 3),
        ('1030', '10', 'Kasi Sumber Daya', 'Seksi Sumber Daya', 'Kepala Seksi Sumber Daya Pencarian dan Pertolongan', 'STRUKTURAL', 4),
    ]
    jabatan_map = {}
    for kode, p_kode, grp, sub_grp, nama, tipe, urut in parent_jabatan:
        parent_id = jabatan_map[p_kode].id if p_kode and p_kode in jabatan_map else None
        obj, _ = _get_or_create(
            Jabatan,
            kode_jabatan=kode,
            defaults={
                'parent_id': parent_id,
                'group_nama': grp,
                'sub_group_nama': sub_grp,
                'nama_jabatan': nama,
                'tipe_jabatan': tipe,
                'urut_jabatan': urut,
                'is_aktif': True,
            },
        )
        jabatan_map[kode] = obj

    child_jabatan = [
        ('10101511', '1010', 'Analis Kepegawaian', 'Analis Kepegawaian', 'Analis SDM Aparatur / Kepegawaian', 'FU', 10),
        ('10101311', '1010', 'Analis Keuangan', 'Analis Keuangan', 'Analis Pengelolaan Keuangan', 'FU', 11),
        ('10201311', '1020', 'Rescuer', 'Rescuer Ahli', 'Rescuer Mahir', 'FT', 20),
        ('10201313', '1020', 'Rescuer', 'Rescuer Terampil', 'Rescuer Terampil', 'FT', 21),
        ('10201111', '1020', 'Opr Kom', 'Operator Komunikasi', 'Pranata Pencarian dan Pertolongan (Komunikasi)', 'FT', 22),
        ('10302011', '1030', 'ABK', 'Anak Buah Kapal', 'Kelasi / Anak Buah Kapal Negara', 'FT', 23),
    ]
    for kode, p_kode, grp, sub_grp, nama, tipe, urut in child_jabatan:
        parent_id = jabatan_map[p_kode].id if p_kode in jabatan_map else None
        _get_or_create(
            Jabatan,
            kode_jabatan=kode,
            defaults={
                'parent_id': parent_id,
                'group_nama': grp,
                'sub_group_nama': sub_grp,
                'nama_jabatan': nama,
                'tipe_jabatan': tipe,
                'urut_jabatan': urut,
                'is_aktif': True,
            },
        )

    # Tunkin class mengacu PERBAN NO 4 TAHUN 2024
    tunkin_data = [
        (1, 2531250), (2, 2708250), (3, 2898000), (4, 2985000),
        (5, 3134250), (6, 3510400), (7, 3915950), (8, 4595150),
        (9, 5079200), (10, 5979200), (11, 8757600), (12, 9896000),
        (13, 10936000), (14, 17064000),
    ]
    tgl_perban = date(2024, 1, 1)
    for lvl, nominal in tunkin_data:
        _get_or_create(
            MasterTunkinClass,
            class_level=lvl,
            tgl_mulai=tgl_perban,
            defaults={
                'nominal_tunjangan': nominal,
                'dok_referensi': 'PERBAN NO 4 TAHUN 2024',
                'updated_by': 'system',
            },
        )

    fungsional_data = [
        ('KGR', 'KAGAHAR', 'G', 1, 'KGR'),
        ('PW', 'Perwira', 'P', 2, 'PW'),
        ('Kom', 'Komunikasi', 'K', 11, 'KOM'),
        ('Kom_(P)', 'Komunikasi Khusus Perempuan', 'KF', 12, 'KOM'),
        ('Medis', 'Medis', 'M', 13, 'MEDIS'),
        ('Humas', 'Hubungan Masyarakat', 'H', 15, 'HUMAS'),
        ('Rescuer', 'Rescuer', 'R', 17, 'RESCUER'),
        ('Rescuer_(P)', 'Rescuer Khusus Perempuan', 'RF', 18, 'RESCUER'),
        ('ABK', 'Anak Buah Kapal', 'A', 20, 'ABK'),
    ]
    for kode, nama, inisial, urut, flag in fungsional_data:
        _get_or_create(
            MasterFungsionalSiaga,
            kode_fungsional=kode,
            defaults={
                'nama_fungsional': nama,
                'inisial': inisial,
                'urut_fungsional': urut,
                'flag': flag,
            },
        )
