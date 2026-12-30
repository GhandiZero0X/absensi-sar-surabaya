from app import db
from app.models.base import TimestampMixin


class MediaInformasi(TimestampMixin, db.Model):
    """Pengumuman running text, slide banner beranda, dan forum media informasi."""

    __tablename__ = 'media_informasi'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    tipe = db.Column(
        db.Enum('pengumuman', 'slide_banner', 'forum', name='tipe_media_enum'),
        nullable=False,
        default='pengumuman',
        index=True,
    )
    judul_file = db.Column(db.String(150), nullable=True)
    deskripsi = db.Column(db.Text, nullable=False)
    pic = db.Column(db.String(150), nullable=True)
    alamat = db.Column(db.String(255), nullable=True)
    publish_start = db.Column(db.Date, nullable=True, index=True)
    publish_end = db.Column(db.Date, nullable=True)
    is_aktif = db.Column(db.Boolean, nullable=False, default=True, index=True)
    created_by = db.Column(db.String(30), nullable=True)


class KritikSaran(TimestampMixin, db.Model):
    """Masukan, kritik, dan saran dari pegawai maupun publik."""

    __tablename__ = 'kritik_saran'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    pegawai_id = db.Column(
        db.BigInteger,
        db.ForeignKey('pegawai.id', onupdate='CASCADE', ondelete='SET NULL'),
        nullable=True,
    )
    nama_pengirim = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), nullable=True)
    instansi = db.Column(db.String(100), nullable=True)
    isi_saran = db.Column(db.Text, nullable=False)

    pegawai = db.relationship('Pegawai', lazy=True)


class AppSetting(TimestampMixin, db.Model):
    """Pengaturan aplikasi (tanggal closing absensi, host SMTP, dll.)."""

    __tablename__ = 'app_settings'

    setting_key = db.Column(db.String(60), primary_key=True)
    setting_value = db.Column(db.Text, nullable=True)
    is_secret = db.Column(db.Boolean, nullable=False, default=False)
    updated_by = db.Column(db.String(30), nullable=True)
