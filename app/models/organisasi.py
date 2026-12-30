from app import db
from app.models.base import TimestampMixin


class UnitKerja(TimestampMixin, db.Model):
    """Master kantor pusat, pos SAR, dan kapal negara."""

    __tablename__ = 'unit_kerja'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    kode_unit = db.Column(db.String(20), unique=True, nullable=False)
    nama_unit = db.Column(db.String(100), nullable=False)
    kategori = db.Column(
        db.Enum('kantor_pusat', 'pos_sar', 'kapal_negara', 'lainnya', name='unit_kategori_enum'),
        nullable=False,
        default='pos_sar',
    )
    is_pusat = db.Column(db.Boolean, nullable=False, default=False)
    urut_report = db.Column(db.SmallInteger, nullable=False, default=0)
    is_aktif = db.Column(db.Boolean, nullable=False, default=True, index=True)

    @property
    def UNIT_KERJA_ID(self):
        return self.id

    @property
    def NAMA_UNIT_KERJA(self):
        return self.nama_unit

    def to_dict(self):
        return {
            'id': self.id,
            'unit_kerja_id': self.id,
            'kode_unit': self.kode_unit,
            'nama_unit_kerja': self.nama_unit,
            'nama_unit': self.nama_unit,
            'kategori': self.kategori,
            'is_pusat': 1 if self.is_pusat else 2,
            'urut_report': self.urut_report,
            'is_aktif': self.is_aktif,
        }


class Jabatan(TimestampMixin, db.Model):
    """Master jabatan struktural, fungsional, dan hierarki kelompok jabatan."""

    __tablename__ = 'jabatan'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    kode_jabatan = db.Column(db.String(30), unique=True, nullable=False)
    parent_id = db.Column(
        db.Integer,
        db.ForeignKey('jabatan.id', onupdate='CASCADE', ondelete='SET NULL'),
        nullable=True,
    )
    group_nama = db.Column(db.String(100), nullable=True)
    sub_group_nama = db.Column(db.String(150), nullable=True)
    nama_jabatan = db.Column(db.String(150), nullable=False)
    tipe_jabatan = db.Column(
        db.Enum('FU', 'FT', 'STRUKTURAL', name='tipe_jabatan_enum'),
        nullable=False,
        default='FU',
    )
    urut_jabatan = db.Column(db.Integer, nullable=False, default=0)
    is_aktif = db.Column(db.Boolean, nullable=False, default=True, index=True)

    parent = db.relationship('Jabatan', remote_side=[id], backref='children', lazy=True)

    @property
    def JABATAN_ID(self):
        return self.id

    @property
    def NAMA_JABATAN(self):
        return self.nama_jabatan

    def to_dict(self):
        return {
            'id': self.id,
            'jabatan_id': self.id,
            'kode_jabatan': self.kode_jabatan,
            'parent_id': self.parent_id,
            'group_nama': self.group_nama,
            'sub_group_nama': self.sub_group_nama,
            'nama_jabatan': self.nama_jabatan,
            'tipe_jabatan': self.tipe_jabatan,
            'urut_jabatan': self.urut_jabatan,
            'is_use': 1 if self.is_aktif else 0,
            'is_aktif': self.is_aktif,
        }


class MasterGolongan(TimestampMixin, db.Model):
    """Master pangkat dan golongan ASN."""

    __tablename__ = 'master_golongan'

    id = db.Column(db.SmallInteger, primary_key=True, autoincrement=True)
    kode_gol = db.Column(db.String(10), unique=True, nullable=False)
    pangkat = db.Column(db.String(50), nullable=False)
    group_gol = db.Column(db.SmallInteger, nullable=False, default=1)
    urut_gol = db.Column(db.SmallInteger, nullable=False, default=0)

    @property
    def GOL_ID(self):
        return self.id

    @property
    def NAMA_GOL(self):
        return self.kode_gol

    @property
    def PANGKAT_GOL(self):
        return self.pangkat

    def to_dict(self):
        return {
            'id': self.id,
            'gol_id': self.id,
            'nama_gol': self.kode_gol,
            'pangkat_gol': self.pangkat,
            'group_gol': self.group_gol,
            'urut_gol': self.urut_gol,
        }


class MasterTunkinClass(TimestampMixin, db.Model):
    """Master kelas jabatan dan nominal tunjangan kinerja historis."""

    __tablename__ = 'master_tunkin_class'
    __table_args__ = (
        db.UniqueConstraint('class_level', 'tgl_mulai', name='uq_tunkin_class_tgl'),
    )

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    class_level = db.Column(db.SmallInteger, nullable=False, index=True)
    nominal_tunjangan = db.Column(db.Numeric(15, 2), nullable=False)
    tgl_mulai = db.Column(db.Date, nullable=False, index=True)
    dok_referensi = db.Column(db.String(255), nullable=True)
    updated_by = db.Column(db.String(50), nullable=True)

    @property
    def CLASS_ID(self):
        return self.class_level

    def to_dict(self):
        return {
            'id': self.id,
            'class_id': self.class_level,
            'class_level': self.class_level,
            'tunjangan': float(self.nominal_tunjangan) if self.nominal_tunjangan is not None else 0.0,
            'tgl_mulai': self.tgl_mulai.isoformat() if self.tgl_mulai else None,
            'dokreff': self.dok_referensi or '-',
            'update_by': self.updated_by,
        }


class Pegawai(TimestampMixin, db.Model):
    """Data induk pegawai Kantor SAR Surabaya."""

    __tablename__ = 'pegawai'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    nip = db.Column(db.String(30), unique=True, nullable=False, index=True)
    finger_id = db.Column(db.String(20), unique=True, nullable=True, index=True)
    nama = db.Column(db.String(100), nullable=False, index=True)

    unit_kerja_id = db.Column(
        db.Integer,
        db.ForeignKey('unit_kerja.id', onupdate='CASCADE', ondelete='RESTRICT'),
        nullable=False,
        index=True,
    )
    jabatan_id = db.Column(
        db.Integer,
        db.ForeignKey('jabatan.id', onupdate='CASCADE', ondelete='SET NULL'),
        nullable=True,
        index=True,
    )
    golongan_id = db.Column(
        db.SmallInteger,
        db.ForeignKey('master_golongan.id', onupdate='CASCADE', ondelete='SET NULL'),
        nullable=True,
        index=True,
    )
    class_level = db.Column(db.SmallInteger, nullable=True)
    eselon = db.Column(db.String(10), nullable=True)
    nip_atasan = db.Column(db.String(30), nullable=True, index=True)

    status_kepegawaian = db.Column(
        db.Enum('PNS', 'CPNS', 'PPPK', 'PPPK_PW', 'PPNPN', 'HONORER', 'LAINNYA', name='status_pegawai_enum'),
        nullable=False,
        default='PNS',
        index=True,
    )
    status_aktif_pegawai = db.Column(db.Boolean, nullable=False, default=True, index=True)
    is_vip = db.Column(db.Boolean, nullable=False, default=False)
    is_keluar = db.Column(db.Boolean, nullable=False, default=False, index=True)
    tgl_keluar = db.Column(db.Date, nullable=True)
    alasan_keluar = db.Column(db.String(255), nullable=True)

    no_telp = db.Column(db.String(30), nullable=True)
    email = db.Column(db.String(120), nullable=True)
    alamat = db.Column(db.Text, nullable=True)
    kelurahan = db.Column(db.String(80), nullable=True)
    kecamatan = db.Column(db.String(80), nullable=True)
    kota = db.Column(db.String(80), nullable=True)
    jenis_kelamin = db.Column(db.Enum('L', 'P', name='jenis_kelamin_enum'), nullable=True)
    tempat_lahir = db.Column(db.String(100), nullable=True)
    tgl_lahir = db.Column(db.Date, nullable=True)
    agama = db.Column(db.String(30), nullable=True)
    status_perkawinan = db.Column(db.String(30), nullable=True)
    no_ktp = db.Column(db.String(30), nullable=True)
    no_npwp = db.Column(db.String(30), nullable=True)
    hobi = db.Column(db.String(150), nullable=True)
    foto_path = db.Column(db.String(255), nullable=True)

    tgl_masuk = db.Column(db.Date, nullable=True)
    tmt_cpns = db.Column(db.Date, nullable=True)
    tmt_pns = db.Column(db.Date, nullable=True)
    tmt_pangkat = db.Column(db.Date, nullable=True)
    tmt_class = db.Column(db.Date, nullable=True)
    tmt_jabatan = db.Column(db.Date, nullable=True)
    gol_recruit = db.Column(db.String(10), nullable=True)
    updated_by = db.Column(db.String(30), nullable=True)

    unit_kerja = db.relationship('UnitKerja', backref='pegawai_list', lazy=True)
    jabatan_ref = db.relationship('Jabatan', backref='pegawai_list', lazy=True)
    golongan_ref = db.relationship('MasterGolongan', backref='pegawai_list', lazy=True)

    @property
    def NIP(self):
        return self.nip

    @property
    def NAMA(self):
        return self.nama

    def to_dict(self):
        return {
            'id': self.id,
            'nip': self.nip,
            'finger_id': self.finger_id or '',
            'absensi_id': self.finger_id or '',
            'nama': self.nama,
            'unit_kerja_id': self.unit_kerja_id,
            'nama_unit_kerja': self.unit_kerja.nama_unit if self.unit_kerja else '-',
            'jabatan_id': self.jabatan_id,
            'jabatan': self.jabatan_ref.nama_jabatan if self.jabatan_ref else '-',
            'gol_id': self.golongan_id,
            'gol': self.golongan_ref.kode_gol if self.golongan_ref else '-',
            'pangkat': self.golongan_ref.pangkat if self.golongan_ref else '-',
            'class_id': self.class_level,
            'eselon': self.eselon or '-',
            'status_kepegawaian': self.status_kepegawaian,
            'status_peg': 1 if self.status_aktif_pegawai else 0,
            'is_vip': 1 if self.is_vip else 0,
            'is_keluar': 'Y' if self.is_keluar else 'N',
            'no_telp': self.no_telp or '',
            'mail': self.email or '',
            'email': self.email or '',
            'alamat': self.alamat or '',
            'kelurahan': self.kelurahan or '',
            'kecamatan': self.kecamatan or '',
            'kota': self.kota or '',
            'jenis_kel': self.jenis_kelamin or '',
            'tempat_lahir': self.tempat_lahir or '',
            'tgl_lahir': self.tgl_lahir.isoformat() if self.tgl_lahir else '',
            'agama': self.agama or '',
            'status_perkawinan': self.status_perkawinan or '',
            'no_ktp': self.no_ktp or '',
            'no_npwp': self.no_npwp or '',
            'hobi': self.hobi or '',
            'foto_path': self.foto_path or '',
            'nip_atasan': self.nip_atasan or '',
            'tgl_masuk': self.tgl_masuk.isoformat() if self.tgl_masuk else '',
            'tmt_cpns': self.tmt_cpns.isoformat() if self.tmt_cpns else '',
            'tmt_pns': self.tmt_pns.isoformat() if self.tmt_pns else '',
            'tmt_pangkat': self.tmt_pangkat.isoformat() if self.tmt_pangkat else '',
            'tmt_class': self.tmt_class.isoformat() if self.tmt_class else '',
            'tmt_jabatan': self.tmt_jabatan.isoformat() if self.tmt_jabatan else '',
            'gol_recruit': self.gol_recruit or '',
            'tgl_keluar': self.tgl_keluar.isoformat() if self.tgl_keluar else '',
            'alasan_keluar': self.alasan_keluar or '',
        }


class RiwayatKepegawaian(TimestampMixin, db.Model):
    """Riwayat mutasi unit, promosi jabatan, dan kenaikan pangkat."""

    __tablename__ = 'riwayat_kepegawaian'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    pegawai_id = db.Column(
        db.BigInteger,
        db.ForeignKey('pegawai.id', onupdate='CASCADE', ondelete='CASCADE'),
        nullable=False,
        index=True,
    )
    jenis_riwayat = db.Column(
        db.Enum('mutasi_unit', 'promosi_jabatan', 'kenaikan_pangkat', name='jenis_riwayat_enum'),
        nullable=False,
        default='mutasi_unit',
    )
    unit_kerja_id = db.Column(
        db.Integer,
        db.ForeignKey('unit_kerja.id', onupdate='CASCADE', ondelete='SET NULL'),
        nullable=True,
    )
    jabatan_id = db.Column(
        db.Integer,
        db.ForeignKey('jabatan.id', onupdate='CASCADE', ondelete='SET NULL'),
        nullable=True,
    )
    tgl_berlaku = db.Column(db.Date, nullable=False, index=True)
    no_sk = db.Column(db.String(100), nullable=True)
    keterangan = db.Column(db.String(255), nullable=True)
    created_by = db.Column(db.String(30), nullable=True)

    pegawai = db.relationship('Pegawai', backref='riwayat_list', lazy=True)
    unit_kerja = db.relationship('UnitKerja', lazy=True)
    jabatan = db.relationship('Jabatan', lazy=True)
