from app import db
from app.models.base import TimestampMixin


class LogFingerMentah(TimestampMixin, db.Model):
    """Log mentah mesin fingerprint dan entri manual/injeksi."""

    __tablename__ = 'log_finger_mentah'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    pegawai_id = db.Column(
        db.BigInteger,
        db.ForeignKey('pegawai.id', onupdate='CASCADE', ondelete='SET NULL'),
        nullable=True,
        index=True,
    )
    finger_id = db.Column(db.String(20), nullable=False, index=True)
    waktu = db.Column(db.DateTime, nullable=False, index=True)
    status_scan = db.Column(
        db.Enum('IN', 'OUT', '0', '1', name='status_scan_enum'),
        nullable=False,
        default='IN',
    )
    mesin_ip = db.Column(db.String(100), nullable=True)
    sumber = db.Column(
        db.Enum('FINGER', 'MANUAL_NON_FINGER', 'INJECT', name='sumber_log_finger_enum'),
        nullable=False,
        default='FINGER',
        index=True,
    )
    keterangan = db.Column(db.String(255), nullable=True)
    ref_dokumen = db.Column(db.String(150), nullable=True)
    created_by = db.Column(db.String(30), nullable=True)

    pegawai = db.relationship('Pegawai', backref='log_finger_list', lazy=True)

    def to_dict(self):
        return {
            'id': self.id,
            'pegawai_id': self.pegawai_id,
            'finger_id': self.finger_id,
            'waktu': self.waktu.isoformat() if self.waktu else None,
            'status': self.status_scan,
            'mesin': self.mesin_ip,
            'transaksi': self.sumber,
            'ket': self.keterangan,
            'ref_inject': self.ref_dokumen,
            'update_in_by': self.created_by,
        }


class Absensi(TimestampMixin, db.Model):
    """Rekap absensi harian pegawai per tanggal kerja."""

    __tablename__ = 'absensi'
    __table_args__ = (
        db.UniqueConstraint('pegawai_id', 'tgl_kerja', name='uq_absensi_peg_tgl'),
    )

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    pegawai_id = db.Column(
        db.BigInteger,
        db.ForeignKey('pegawai.id', onupdate='CASCADE', ondelete='CASCADE'),
        nullable=False,
        index=True,
    )
    tgl_kerja = db.Column(
        db.Date,
        db.ForeignKey('kalender.tgl_kerja', onupdate='CASCADE', ondelete='RESTRICT'),
        nullable=False,
        index=True,
    )
    shift_id = db.Column(
        db.Integer,
        db.ForeignKey('jam_kerja_shift.id', onupdate='CASCADE', ondelete='SET NULL'),
        nullable=True,
    )
    potongan_tlm_id = db.Column(
        db.Integer,
        db.ForeignKey('aturan_potongan.id', onupdate='CASCADE', ondelete='SET NULL'),
        nullable=True,
    )
    potongan_psw_id = db.Column(
        db.Integer,
        db.ForeignKey('aturan_potongan.id', onupdate='CASCADE', ondelete='SET NULL'),
        nullable=True,
    )

    jam_masuk = db.Column(db.DateTime, nullable=True)
    jam_pulang = db.Column(db.DateTime, nullable=True)
    jam_baku_masuk = db.Column(db.DateTime, nullable=True)
    jam_baku_pulang = db.Column(db.DateTime, nullable=True)

    transaksi_in = db.Column(db.String(50), nullable=True, index=True)
    transaksi_out = db.Column(db.String(50), nullable=True)
    ket_in = db.Column(db.String(500), nullable=True)
    ket_out = db.Column(db.String(500), nullable=True)

    tingkat_tlm = db.Column(db.String(20), nullable=True)
    awal_tlm_menit = db.Column(db.Integer, nullable=False, default=0)
    total_tlm_menit = db.Column(db.Integer, nullable=False, default=0)
    persen_pot_tlm = db.Column(db.Numeric(5, 2), nullable=False, default=0)

    tingkat_psw = db.Column(db.String(20), nullable=True)
    total_psw_menit = db.Column(db.Integer, nullable=False, default=0)
    persen_pot_psw = db.Column(db.Numeric(5, 2), nullable=False, default=0)

    is_in_valid = db.Column(db.Boolean, nullable=False, default=False)
    is_out_valid = db.Column(db.Boolean, nullable=False, default=False)
    pendukung_in = db.Column(db.Boolean, nullable=False, default=False)
    pendukung_out = db.Column(db.Boolean, nullable=False, default=False)
    status_uang_makan = db.Column(db.Boolean, nullable=False, default=True)

    ref_transaksi_id = db.Column(db.String(100), nullable=True, index=True)
    updated_in_by = db.Column(db.String(30), nullable=True)
    updated_in_at = db.Column(db.DateTime, nullable=True)
    updated_out_by = db.Column(db.String(30), nullable=True)
    updated_out_at = db.Column(db.DateTime, nullable=True)

    pegawai = db.relationship('Pegawai', backref='absensi_list', lazy=True)
    kalender = db.relationship('Kalender', lazy=True)
    shift = db.relationship('JamKerjaShift', lazy=True)
    potongan_tlm = db.relationship('AturanPotongan', foreign_keys=[potongan_tlm_id], lazy=True)
    potongan_psw = db.relationship('AturanPotongan', foreign_keys=[potongan_psw_id], lazy=True)

    def to_dict(self):
        return {
            'absensi_id': self.id,
            'pegawai_id': self.pegawai_id,
            'nip': self.pegawai.nip if self.pegawai else None,
            'tgl_kerja': self.tgl_kerja.isoformat() if self.tgl_kerja else None,
            'tgl_jam_in': self.jam_masuk.isoformat() if self.jam_masuk else None,
            'tgl_jam_out': self.jam_pulang.isoformat() if self.jam_pulang else None,
            'transaksi_in': self.transaksi_in,
            'transaksi_out': self.transaksi_out,
            'tingkat_tlm': self.tingkat_tlm,
            'tingkat_psw': self.tingkat_psw,
            'total_tlm': self.total_tlm_menit,
            'total_psw': self.total_psw_menit,
            'persen_pot_tlm': float(self.persen_pot_tlm or 0),
            'persen_pot_psw': float(self.persen_pot_psw or 0),
            'pendukung_in': 'Y' if self.pendukung_in else 'N',
            'pendukung_out': 'Y' if self.pendukung_out else 'N',
        }


class Lembur(TimestampMixin, db.Model):
    """Transaksi lembur pegawai."""

    __tablename__ = 'lembur'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    pegawai_id = db.Column(
        db.BigInteger,
        db.ForeignKey('pegawai.id', onupdate='CASCADE', ondelete='CASCADE'),
        nullable=False,
        index=True,
    )
    tgl_kerja = db.Column(
        db.Date,
        db.ForeignKey('kalender.tgl_kerja', onupdate='CASCADE', ondelete='RESTRICT'),
        nullable=False,
        index=True,
    )
    jam_in = db.Column(db.DateTime, nullable=True)
    jam_out = db.Column(db.DateTime, nullable=True)
    jam_baku_in = db.Column(db.DateTime, nullable=True)
    jam_baku_out = db.Column(db.DateTime, nullable=True)
    no_surat = db.Column(db.String(250), nullable=True, index=True)
    keterangan = db.Column(db.String(255), nullable=True)
    updated_by = db.Column(db.String(30), nullable=True)

    pegawai = db.relationship('Pegawai', backref='lembur_list', lazy=True)

    def to_dict(self):
        return {
            'id': self.id,
            'pegawai_id': self.pegawai_id,
            'nip': self.pegawai.nip if self.pegawai else None,
            'tgl_kerja': self.tgl_kerja.isoformat() if self.tgl_kerja else None,
            'jam_in': self.jam_in.strftime('%H:%M:%S') if self.jam_in else None,
            'jam_out': self.jam_out.strftime('%H:%M:%S') if self.jam_out else None,
            'jam_baku_in': self.jam_baku_in.strftime('%H:%M:%S') if self.jam_baku_in else None,
            'jam_baku_out': self.jam_baku_out.strftime('%H:%M:%S') if self.jam_baku_out else None,
            'keterangan': self.keterangan,
            'no_surat': self.no_surat,
        }


class Sprin(TimestampMixin, db.Model):
    """Header Surat Perintah (Dinas Luar Umum, Operasi, Pelatihan/Potensi)."""

    __tablename__ = 'sprin'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    no_sprin = db.Column(db.String(100), unique=True, nullable=False)
    tipe_sprin = db.Column(
        db.Enum('DL', 'OPR', 'POT', name='tipe_sprin_enum'),
        nullable=False,
        default='DL',
        index=True,
    )
    klasifikasi_kode = db.Column(db.String(10), nullable=True)
    tgl_sprin = db.Column(db.Date, nullable=False)
    tgl_awal = db.Column(db.Date, nullable=False, index=True)
    tgl_akhir = db.Column(db.Date, nullable=False)
    perihal = db.Column(db.String(500), nullable=False)
    penempatan = db.Column(db.String(255), nullable=True)
    menimbang_json = db.Column(db.JSON, nullable=True)
    dasar_json = db.Column(db.JSON, nullable=True)
    untuk_json = db.Column(db.JSON, nullable=True)
    absensi_finger = db.Column(db.Boolean, nullable=False, default=False)
    status_uang_makan = db.Column(db.Boolean, nullable=False, default=True)
    nip_otorisator = db.Column(db.String(30), nullable=True)
    jabatan_otorisator = db.Column(db.String(150), nullable=True)
    lampiran_path = db.Column(db.String(255), nullable=True)
    created_by = db.Column(db.String(30), nullable=True)


class KetidakhadiranDinas(TimestampMixin, db.Model):
    """Data peserta dinas luar dan pengajuan cuti, sakit, izin, WFH, dan alpa."""

    __tablename__ = 'ketidakhadiran_dinas'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    pegawai_id = db.Column(
        db.BigInteger,
        db.ForeignKey('pegawai.id', onupdate='CASCADE', ondelete='CASCADE'),
        nullable=False,
        index=True,
    )
    sprin_id = db.Column(
        db.BigInteger,
        db.ForeignKey('sprin.id', onupdate='CASCADE', ondelete='CASCADE'),
        nullable=True,
        index=True,
    )
    kategori = db.Column(
        db.Enum('DinasLuar', 'Cuti', 'Sakit', 'Ijin', 'Alpa', 'WFH', name='kategori_ketidakhadiran_enum'),
        nullable=False,
        index=True,
    )
    sub_jenis = db.Column(db.String(50), nullable=True)
    tgl_awal = db.Column(db.Date, nullable=False, index=True)
    tgl_akhir = db.Column(db.Date, nullable=False)
    penempatan = db.Column(db.String(255), nullable=True)
    keterangan = db.Column(db.String(500), nullable=True)
    no_surat = db.Column(db.String(250), nullable=True, index=True)
    lampiran_path = db.Column(db.String(255), nullable=True)
    pendukung_valid = db.Column(db.Boolean, nullable=False, default=False)
    status_uang_makan = db.Column(db.Boolean, nullable=False, default=True)
    status_approval = db.Column(
        db.Enum('pending', 'approved', 'rejected', name='status_approval_dinas_enum'),
        nullable=False,
        default='approved',
        index=True,
    )
    updated_by = db.Column(db.String(30), nullable=True)

    pegawai = db.relationship('Pegawai', backref='ketidakhadiran_list', lazy=True)
    sprin = db.relationship('Sprin', backref='peserta_list', lazy=True)
