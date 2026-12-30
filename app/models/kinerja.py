from app import db
from app.models.base import TimestampMixin


class MasterButirKegiatan(TimestampMixin, db.Model):
    """Katalog master butir kegiatan SKP dan DUPAK per jabatan."""

    __tablename__ = 'master_butir_kegiatan'
    __table_args__ = (
        db.UniqueConstraint('kode_item', 'jabatan_id', name='uq_butir_kode_jabatan'),
    )

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    kode_item = db.Column(db.String(50), nullable=False)
    jabatan_id = db.Column(
        db.Integer,
        db.ForeignKey('jabatan.id', onupdate='CASCADE', ondelete='CASCADE'),
        nullable=True,
        index=True,
    )
    deskripsi = db.Column(db.Text, nullable=False)
    unsur = db.Column(
        db.Enum('Utama', 'Tambahan', 'Penunjang', name='unsur_kegiatan_enum'),
        nullable=False,
        default='Utama',
    )
    angka_kredit = db.Column(db.Numeric(8, 4), nullable=False, default=0)
    target_qty = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    satuan_qty = db.Column(db.String(50), nullable=True)
    target_mutu = db.Column(db.Numeric(5, 2), nullable=False, default=100)
    target_waktu_bulan = db.Column(db.SmallInteger, nullable=True)
    biaya = db.Column(db.Numeric(15, 2), nullable=False, default=0)

    jabatan = db.relationship('Jabatan', backref='butir_kegiatan_list', lazy=True)


class SkpPegawai(TimestampMixin, db.Model):
    """Target SKP tahunan pegawai."""

    __tablename__ = 'skp_pegawai'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    pegawai_id = db.Column(
        db.BigInteger,
        db.ForeignKey('pegawai.id', onupdate='CASCADE', ondelete='CASCADE'),
        nullable=False,
        index=True,
    )
    penilai_id = db.Column(
        db.BigInteger,
        db.ForeignKey('pegawai.id', onupdate='CASCADE', ondelete='SET NULL'),
        nullable=True,
    )
    butir_kegiatan_id = db.Column(
        db.BigInteger,
        db.ForeignKey('master_butir_kegiatan.id', onupdate='CASCADE', ondelete='SET NULL'),
        nullable=True,
    )
    tahun = db.Column(db.SmallInteger, nullable=False, index=True)
    tgl_mulai = db.Column(db.Date, nullable=False)
    deskripsi = db.Column(db.Text, nullable=False)
    target_ak = db.Column(db.Numeric(8, 4), nullable=False, default=0)
    target_qty = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    satuan_qty = db.Column(db.String(50), nullable=True)
    target_mutu = db.Column(db.Numeric(5, 2), nullable=False, default=100)
    status = db.Column(
        db.Enum('draft', 'submitted', 'approved', 'rejected', name='status_skp_enum'),
        nullable=False,
        default='draft',
        index=True,
    )

    pegawai = db.relationship('Pegawai', foreign_keys=[pegawai_id], lazy=True)
    penilai = db.relationship('Pegawai', foreign_keys=[penilai_id], lazy=True)
    butir_kegiatan = db.relationship('MasterButirKegiatan', lazy=True)


class BukuHarian(TimestampMixin, db.Model):
    """Catatan aktivitas kerja harian pegawai."""

    __tablename__ = 'buku_harian'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    pegawai_id = db.Column(
        db.BigInteger,
        db.ForeignKey('pegawai.id', onupdate='CASCADE', ondelete='CASCADE'),
        nullable=False,
        index=True,
    )
    skp_id = db.Column(
        db.BigInteger,
        db.ForeignKey('skp_pegawai.id', onupdate='CASCADE', ondelete='SET NULL'),
        nullable=True,
    )
    butir_kegiatan_id = db.Column(
        db.BigInteger,
        db.ForeignKey('master_butir_kegiatan.id', onupdate='CASCADE', ondelete='SET NULL'),
        nullable=True,
    )
    tgl_kegiatan = db.Column(db.Date, nullable=False, index=True)
    unsur = db.Column(
        db.Enum('Utama', 'Tambahan', 'Penunjang', name='unsur_buku_harian_enum'),
        nullable=False,
        default='Utama',
    )
    deskripsi = db.Column(db.Text, nullable=False)
    qty = db.Column(db.Numeric(10, 2), nullable=False, default=1)
    satuan_qty = db.Column(db.String(50), nullable=True)
    angka_kredit = db.Column(db.Numeric(8, 4), nullable=False, default=0)
    lampiran_path = db.Column(db.String(255), nullable=True)
    status_approval = db.Column(
        db.Enum('draft', 'pending', 'approved', 'rejected', name='status_buku_harian_enum'),
        nullable=False,
        default='pending',
        index=True,
    )
    catatan_atasan = db.Column(db.String(255), nullable=True)
    approved_by_id = db.Column(
        db.BigInteger,
        db.ForeignKey('pegawai.id', onupdate='CASCADE', ondelete='SET NULL'),
        nullable=True,
    )

    pegawai = db.relationship('Pegawai', foreign_keys=[pegawai_id], lazy=True)
    skp = db.relationship('SkpPegawai', lazy=True)
    approved_by = db.relationship('Pegawai', foreign_keys=[approved_by_id], lazy=True)
