from app import db
from app.models.base import TimestampMixin


class MasterFungsionalSiaga(TimestampMixin, db.Model):
    """Master peran fungsional organisasi piket siaga SAR."""

    __tablename__ = 'master_fungsional_siaga'

    id = db.Column(db.SmallInteger, primary_key=True, autoincrement=True)
    kode_fungsional = db.Column(db.String(50), unique=True, nullable=False)
    nama_fungsional = db.Column(db.String(80), nullable=False)
    inisial = db.Column(db.String(5), nullable=True)
    urut_fungsional = db.Column(db.Integer, nullable=False, default=0)
    flag = db.Column(db.String(50), nullable=True)


class TimSiaga(TimestampMixin, db.Model):
    """Master regu/tim siaga per unit dan periode."""

    __tablename__ = 'tim_siaga'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    guid_tim = db.Column(db.String(36), unique=True, nullable=False)
    unit_kerja_id = db.Column(
        db.Integer,
        db.ForeignKey('unit_kerja.id', onupdate='CASCADE', ondelete='RESTRICT'),
        nullable=False,
        index=True,
    )
    no_urut_tim = db.Column(db.Integer, nullable=False, default=1)
    nama_tim = db.Column(db.String(80), nullable=False)
    fungsional_tim = db.Column(db.String(50), nullable=False)
    bulan_periode = db.Column(db.SmallInteger, nullable=False, index=True)
    tahun_periode = db.Column(db.SmallInteger, nullable=False, index=True)
    kode_shift = db.Column(db.String(15), nullable=False)
    is_aktif = db.Column(db.Boolean, nullable=False, default=True, index=True)
    updated_by = db.Column(db.String(30), nullable=True)

    unit_kerja = db.relationship('UnitKerja', backref='tim_siaga_list', lazy=True)


class TimSiagaAnggota(TimestampMixin, db.Model):
    """Anggota regu/tim siaga."""

    __tablename__ = 'tim_siaga_anggota'
    __table_args__ = (
        db.UniqueConstraint('tim_siaga_id', 'pegawai_id', name='uq_tim_anggota_pegawai'),
    )

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    tim_siaga_id = db.Column(
        db.BigInteger,
        db.ForeignKey('tim_siaga.id', onupdate='CASCADE', ondelete='CASCADE'),
        nullable=False,
        index=True,
    )
    pegawai_id = db.Column(
        db.BigInteger,
        db.ForeignKey('pegawai.id', onupdate='CASCADE', ondelete='CASCADE'),
        nullable=False,
        index=True,
    )
    fungsional = db.Column(db.String(50), nullable=False)
    no_urut = db.Column(db.Integer, nullable=False, default=1)
    is_aktif = db.Column(db.Boolean, nullable=False, default=True, index=True)

    tim_siaga = db.relationship('TimSiaga', backref='anggota_list', lazy=True)
    pegawai = db.relationship('Pegawai', backref='keanggotaan_siaga', lazy=True)


class JadwalSiaga(TimestampMixin, db.Model):
    """Jadwal harian, presensi piket siaga, dan riwayat penggantian personel."""

    __tablename__ = 'jadwal_siaga'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    tim_siaga_id = db.Column(
        db.BigInteger,
        db.ForeignKey('tim_siaga.id', onupdate='CASCADE', ondelete='SET NULL'),
        nullable=True,
        index=True,
    )
    unit_kerja_id = db.Column(
        db.Integer,
        db.ForeignKey('unit_kerja.id', onupdate='CASCADE', ondelete='RESTRICT'),
        nullable=False,
        index=True,
    )
    pegawai_id = db.Column(
        db.BigInteger,
        db.ForeignKey('pegawai.id', onupdate='CASCADE', ondelete='CASCADE'),
        nullable=False,
        index=True,
    )
    pegawai_pengganti_id = db.Column(
        db.BigInteger,
        db.ForeignKey('pegawai.id', onupdate='CASCADE', ondelete='SET NULL'),
        nullable=True,
    )
    tgl_siaga = db.Column(db.Date, nullable=False, index=True)
    kode_shift = db.Column(db.String(15), nullable=False)
    fungsional = db.Column(db.String(50), nullable=False)
    hadir_shift_1 = db.Column(db.Boolean, nullable=False, default=False)
    hadir_shift_2 = db.Column(db.Boolean, nullable=False, default=False)
    status_code = db.Column(db.SmallInteger, nullable=False, default=1, index=True)
    perihal = db.Column(db.String(200), nullable=True)
    catatan = db.Column(db.String(255), nullable=True)
    alasan_perubahan = db.Column(db.String(255), nullable=True)
    tgl_closing = db.Column(db.Date, nullable=True)
    updated_by = db.Column(db.String(30), nullable=True)

    tim_siaga = db.relationship('TimSiaga', backref='jadwal_list', lazy=True)
    unit_kerja = db.relationship('UnitKerja', lazy=True)
    pegawai = db.relationship('Pegawai', foreign_keys=[pegawai_id], lazy=True)
    pegawai_pengganti = db.relationship('Pegawai', foreign_keys=[pegawai_pengganti_id], lazy=True)


class OtorisasiSiaga(TimestampMixin, db.Model):
    """Header & riwayat persetujuan berjenjang (Kasi Operasi dan Kepala Kantor)."""

    __tablename__ = 'otorisasi_siaga'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    guid_oto = db.Column(db.String(36), nullable=False, index=True)
    unit_kerja_id = db.Column(
        db.Integer,
        db.ForeignKey('unit_kerja.id', onupdate='CASCADE', ondelete='SET NULL'),
        nullable=True,
        index=True,
    )
    trx = db.Column(db.String(50), nullable=False, default='Jadwal Piket Siaga')
    bulan = db.Column(db.SmallInteger, nullable=False, index=True)
    tahun = db.Column(db.SmallInteger, nullable=False, index=True)
    level_oto = db.Column(db.SmallInteger, nullable=False, default=1, index=True)
    status_act = db.Column(db.SmallInteger, nullable=False, default=0, index=True)
    approver_nip = db.Column(db.String(30), nullable=True)
    jabatan_approver = db.Column(db.String(150), nullable=True)
    perihal = db.Column(db.String(200), nullable=True)
    keterangan = db.Column(db.String(255), nullable=True)
    tgl_pengajuan = db.Column(db.DateTime, nullable=True)
    tgl_keputusan = db.Column(db.DateTime, nullable=True)

    unit_kerja = db.relationship('UnitKerja', lazy=True)
