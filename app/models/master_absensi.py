from app import db
from app.models.base import TimestampMixin


class Kalender(TimestampMixin, db.Model):
    """Master kalender hari kerja dan hari libur."""

    __tablename__ = 'kalender'

    tgl_kerja = db.Column(db.Date, primary_key=True)
    is_libur = db.Column(db.Boolean, nullable=False, default=False, index=True)
    keterangan = db.Column(db.String(150), nullable=True)
    updated_by = db.Column(db.String(30), nullable=True)

    @property
    def SHIFT_ID(self):
        return self.kode_shift

    @property
    def NAMA_SHIFT(self):
        return self.nama_shift

    def to_dict(self):
        return {
            'tgl_kerja': self.tgl_kerja.isoformat() if self.tgl_kerja else None,
            'is_libur': 'Y' if self.is_libur else 'N',
            'ket': self.keterangan or '',
            'update_by': self.updated_by,
        }


class MesinFingerprint(TimestampMixin, db.Model):
    """Master IP/host mesin fingerprint per unit kerja."""

    __tablename__ = 'mesin_fingerprint'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    unit_kerja_id = db.Column(
        db.Integer,
        db.ForeignKey('unit_kerja.id', onupdate='CASCADE', ondelete='RESTRICT'),
        nullable=False,
        index=True,
    )
    ip_host = db.Column(db.String(50), unique=True, nullable=False)
    nama_mesin = db.Column(db.String(100), nullable=True)
    is_aktif = db.Column(db.Boolean, nullable=False, default=True)

    unit_kerja = db.relationship('UnitKerja', backref='mesin_list', lazy=True)


class JamKerjaShift(TimestampMixin, db.Model):
    """Master jam kerja standar, shift piket siaga, dan window tarik finger."""

    __tablename__ = 'jam_kerja_shift'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    kode_shift = db.Column(db.String(15), nullable=False, index=True)
    nama_shift = db.Column(db.String(50), nullable=False)
    jenis_jadwal = db.Column(
        db.Enum('reguler', 'piket_siaga', name='jenis_jadwal_enum'),
        nullable=False,
        default='reguler',
        index=True,
    )
    jam_masuk = db.Column(db.Time, nullable=False)
    jam_pulang = db.Column(db.Time, nullable=False)
    lintas_hari = db.Column(db.Boolean, nullable=False, default=False)
    scan_in_start = db.Column(db.Time, nullable=True)
    scan_in_end = db.Column(db.Time, nullable=True)
    scan_out_start = db.Column(db.Time, nullable=True)
    scan_out_end = db.Column(db.Time, nullable=True)
    penggantian_tlm1 = db.Column(db.Boolean, nullable=False, default=True)
    tgl_mulai_berlaku = db.Column(db.Date, nullable=False, index=True)
    agenda = db.Column(db.String(100), nullable=True)
    is_aktif = db.Column(db.Boolean, nullable=False, default=True, index=True)
    updated_by = db.Column(db.String(30), nullable=True)

    @property
    def SHIFT_ID(self):
        return self.kode_shift

    @property
    def NAMA_SHIFT(self):
        return self.nama_shift

    def to_dict(self):
        return {
            'id': self.id,
            'jam_kerja_id': self.id,
            'shift_id': self.kode_shift,
            'kode_shift': self.kode_shift,
            'nama_shift': self.nama_shift,
            'jenis_jadwal': self.jenis_jadwal,
            'std_jam_in': self.jam_masuk.strftime('%H:%M') if self.jam_masuk else None,
            'std_jam_out': self.jam_pulang.strftime('%H:%M') if self.jam_pulang else None,
            'start_finger': self.scan_in_start.strftime('%H:%M') if self.scan_in_start else None,
            'end_finger': self.scan_in_end.strftime('%H:%M') if self.scan_in_end else None,
            'start_finger_out': self.scan_out_start.strftime('%H:%M') if self.scan_out_start else None,
            'end_finger_out': self.scan_out_end.strftime('%H:%M') if self.scan_out_end else None,
            'lintas_hari': self.lintas_hari,
            'penggantian_tlm1': 'Y' if self.penggantian_tlm1 else 'N',
            'tgl_mulai_berlaku': self.tgl_mulai_berlaku.isoformat() if self.tgl_mulai_berlaku else None,
            'agenda': self.agenda,
            'is_aktif': self.is_aktif,
        }


class AturanPotongan(TimestampMixin, db.Model):
    """Master aturan potongan TLM, PSW, ketidakhadiran, dan hukuman disiplin."""

    __tablename__ = 'aturan_potongan'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    kategori = db.Column(
        db.Enum('TLM', 'PSW', 'SAKIT', 'IJIN', 'CUTI', 'DINASLUAR', 'HUKUMAN', name='kategori_pot_enum'),
        nullable=False,
        index=True,
    )
    tingkat = db.Column(db.String(20), nullable=False, index=True)
    nama_potongan = db.Column(db.String(100), nullable=False)
    persen_pot = db.Column(db.Numeric(5, 2), nullable=False, default=0)
    range_awal = db.Column(db.Integer, nullable=False, default=0)
    range_akhir = db.Column(db.Integer, nullable=False, default=0)
    butuh_pendukung = db.Column(db.Boolean, nullable=False, default=True)
    tindakan = db.Column(db.String(255), nullable=True)
    durasi_pot = db.Column(db.Integer, nullable=False, default=0)
    satuan_durasi = db.Column(db.String(20), nullable=True)
    tgl_mulai = db.Column(db.Date, nullable=False, index=True)
    updated_by = db.Column(db.String(30), nullable=True)

    @property
    def SHIFT_ID(self):
        return self.kode_shift

    @property
    def NAMA_SHIFT(self):
        return self.nama_shift

    def to_dict(self):
        return {
            'id': self.id,
            'potongan_id': self.id,
            'kategori': self.kategori,
            'tingkat': self.tingkat,
            'nama_pot': self.nama_potongan,
            'persen_pot': float(self.persen_pot or 0),
            'range_awal': self.range_awal,
            'range_akhir': self.range_akhir,
            'is_pendukung': 'Y' if self.butuh_pendukung else 'N',
            'tindakan': self.tindakan,
            'durasi_pot': self.durasi_pot,
            'satuan_durasi': self.satuan_durasi,
            'tgl_mulai': self.tgl_mulai.isoformat() if self.tgl_mulai else None,
        }


class MasterTunjangan(TimestampMixin, db.Model):
    """Master nominal uang makan, uang siaga, dan tunjangan operasional."""

    __tablename__ = 'master_tunjangan'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    jenis_tunjangan = db.Column(db.String(50), nullable=False, index=True)
    activity = db.Column(db.String(50), nullable=True)
    nominal = db.Column(db.Numeric(15, 2), nullable=False)
    hari_kerja = db.Column(db.SmallInteger, nullable=True)
    fungsional = db.Column(db.String(50), nullable=True)
    kode_shift = db.Column(db.String(15), nullable=True)
    status_pegawai = db.Column(db.String(20), nullable=True)
    unit_kerja_id = db.Column(
        db.Integer,
        db.ForeignKey('unit_kerja.id', onupdate='CASCADE', ondelete='SET NULL'),
        nullable=True,
    )
    tgl_mulai = db.Column(db.Date, nullable=False, index=True)
    dok_referensi = db.Column(db.String(255), nullable=True)
    updated_by = db.Column(db.String(30), nullable=True)

    unit_kerja = db.relationship('UnitKerja', lazy=True)

    def to_dict(self):
        return {
            'id': self.id,
            'tunjangan_id': self.id,
            'jenis_tunjangan': self.jenis_tunjangan,
            'activity': self.activity,
            'nominal': float(self.nominal or 0),
            'hari_kerja': self.hari_kerja,
            'fungsional': self.fungsional,
            'shift': self.kode_shift,
            'status_peg': self.status_pegawai,
            'unit_kerja_id': self.unit_kerja_id,
            'tgl_mulai': self.tgl_mulai.isoformat() if self.tgl_mulai else None,
            'dokreff': self.dok_referensi,
        }
