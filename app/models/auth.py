from app import db
from app.models.base import TimestampMixin


class Role(TimestampMixin, db.Model):
    """Master peran akses pengguna."""

    __tablename__ = 'roles'

    id = db.Column(db.SmallInteger, primary_key=True, autoincrement=True)
    kode_role = db.Column(db.String(30), unique=True, nullable=False)
    nama_role = db.Column(db.String(80), nullable=False)
    level = db.Column(db.SmallInteger, nullable=False, default=10)
    deskripsi = db.Column(db.String(255), nullable=True)

    def to_dict(self):
        return {
            'id': self.id,
            'kode_role': self.kode_role,
            'nama_role': self.nama_role,
            'level': self.level,
            'deskripsi': self.deskripsi,
        }


class User(TimestampMixin, db.Model):
    """Akun autentikasi terpisah dari tabel HR pegawai."""

    __tablename__ = 'users'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    pegawai_id = db.Column(
        db.BigInteger,
        db.ForeignKey('pegawai.id', onupdate='CASCADE', ondelete='CASCADE'),
        unique=True,
        nullable=True,
    )
    username = db.Column(db.String(50), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True, index=True)
    last_login_at = db.Column(db.DateTime, nullable=True)

    pegawai = db.relationship(
        'Pegawai',
        backref=db.backref('user_account', uselist=False),
        lazy=True,
    )

    def to_dict(self):
        return {
            'id': self.id,
            'pegawai_id': self.pegawai_id,
            'username': self.username,
            'is_active': self.is_active,
            'last_login_at': self.last_login_at.isoformat() if self.last_login_at else None,
        }


class UserRole(TimestampMixin, db.Model):
    """Relasi user ke role serta cakupan modul dan unit kerja."""

    __tablename__ = 'user_roles'
    __table_args__ = (
        db.UniqueConstraint('user_id', 'role_id', 'modul', name='uq_user_role_modul'),
    )

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    user_id = db.Column(
        db.BigInteger,
        db.ForeignKey('users.id', onupdate='CASCADE', ondelete='CASCADE'),
        nullable=False,
    )
    role_id = db.Column(
        db.SmallInteger,
        db.ForeignKey('roles.id', onupdate='CASCADE', ondelete='CASCADE'),
        nullable=False,
    )
    modul = db.Column(
        db.Enum('ALL', 'HRIS', 'SIAGA', 'KINERJA', 'EDOC', name='user_modul_enum'),
        nullable=False,
        default='ALL',
    )
    unit_kerja_id = db.Column(
        db.Integer,
        db.ForeignKey('unit_kerja.id', onupdate='CASCADE', ondelete='SET NULL'),
        nullable=True,
    )

    user = db.relationship('User', backref='user_roles', lazy=True)
    role = db.relationship('Role', backref='user_roles', lazy=True)
    unit_kerja = db.relationship('UnitKerja', lazy=True)


class AuditLog(TimestampMixin, db.Model):
    """Log aktivitas dan jejak audit sistem terpusat."""

    __tablename__ = 'audit_logs'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    user_id = db.Column(
        db.BigInteger,
        db.ForeignKey('users.id', onupdate='CASCADE', ondelete='SET NULL'),
        nullable=True,
    )
    actor_nip = db.Column(db.String(30), nullable=True, index=True)
    modul = db.Column(db.String(30), nullable=False, index=True)
    aksi = db.Column(db.String(50), nullable=False)
    target_table = db.Column(db.String(60), nullable=True)
    target_id = db.Column(db.String(100), nullable=True)
    detail_json = db.Column(db.JSON, nullable=True)
    ip_address = db.Column(db.String(45), nullable=True)
