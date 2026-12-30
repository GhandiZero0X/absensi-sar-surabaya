"""0001: Master Organisasi, Jabatan, Golongan, Kelas Tunkin, Pegawai, dan Riwayat Kepegawaian

Revision ID: 0001_master_org
Revises:
Create Date: 2026-12-30
"""
from alembic import op
import sqlalchemy as sa


revision = '0001_master_org'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'unit_kerja',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('kode_unit', sa.String(length=20), nullable=False),
        sa.Column('nama_unit', sa.String(length=100), nullable=False),
        sa.Column('kategori', sa.Enum('kantor_pusat', 'pos_sar', 'kapal_negara', 'lainnya', name='unit_kategori_enum'), nullable=False),
        sa.Column('is_pusat', sa.Boolean(), nullable=False, server_default=sa.text('0')),
        sa.Column('urut_report', sa.SmallInteger(), nullable=False, server_default=sa.text('0')),
        sa.Column('is_aktif', sa.Boolean(), nullable=False, server_default=sa.text('1')),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('kode_unit'),
    )
    op.create_index('ix_unit_kerja_is_aktif', 'unit_kerja', ['is_aktif'], unique=False)

    op.create_table(
        'jabatan',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('kode_jabatan', sa.String(length=30), nullable=False),
        sa.Column('parent_id', sa.Integer(), nullable=True),
        sa.Column('group_nama', sa.String(length=100), nullable=True),
        sa.Column('sub_group_nama', sa.String(length=150), nullable=True),
        sa.Column('nama_jabatan', sa.String(length=150), nullable=False),
        sa.Column('tipe_jabatan', sa.Enum('FU', 'FT', 'STRUKTURAL', name='tipe_jabatan_enum'), nullable=False),
        sa.Column('urut_jabatan', sa.Integer(), nullable=False, server_default=sa.text('0')),
        sa.Column('is_aktif', sa.Boolean(), nullable=False, server_default=sa.text('1')),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['parent_id'], ['jabatan.id'], onupdate='CASCADE', ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('kode_jabatan'),
    )
    op.create_index('ix_jabatan_is_aktif', 'jabatan', ['is_aktif'], unique=False)

    op.create_table(
        'master_golongan',
        sa.Column('id', sa.SmallInteger(), autoincrement=True, nullable=False),
        sa.Column('kode_gol', sa.String(length=10), nullable=False),
        sa.Column('pangkat', sa.String(length=50), nullable=False),
        sa.Column('group_gol', sa.SmallInteger(), nullable=False, server_default=sa.text('1')),
        sa.Column('urut_gol', sa.SmallInteger(), nullable=False, server_default=sa.text('0')),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('kode_gol'),
    )

    op.create_table(
        'master_tunkin_class',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('class_level', sa.SmallInteger(), nullable=False),
        sa.Column('nominal_tunjangan', sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column('tgl_mulai', sa.Date(), nullable=False),
        sa.Column('dok_referensi', sa.String(length=255), nullable=True),
        sa.Column('updated_by', sa.String(length=50), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('class_level', 'tgl_mulai', name='uq_tunkin_class_tgl'),
    )
    op.create_index('ix_master_tunkin_class_class_level', 'master_tunkin_class', ['class_level'], unique=False)
    op.create_index('ix_master_tunkin_class_tgl_mulai', 'master_tunkin_class', ['tgl_mulai'], unique=False)

    op.create_table(
        'pegawai',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('nip', sa.String(length=30), nullable=False),
        sa.Column('finger_id', sa.String(length=20), nullable=True),
        sa.Column('nama', sa.String(length=100), nullable=False),
        sa.Column('unit_kerja_id', sa.Integer(), nullable=False),
        sa.Column('jabatan_id', sa.Integer(), nullable=True),
        sa.Column('golongan_id', sa.SmallInteger(), nullable=True),
        sa.Column('class_level', sa.SmallInteger(), nullable=True),
        sa.Column('eselon', sa.String(length=10), nullable=True),
        sa.Column('nip_atasan', sa.String(length=30), nullable=True),
        sa.Column(
            'status_kepegawaian',
            sa.Enum('PNS', 'CPNS', 'PPPK', 'PPPK_PW', 'PPNPN', 'HONORER', 'LAINNYA', name='status_pegawai_enum'),
            nullable=False,
        ),
        sa.Column('status_aktif_pegawai', sa.Boolean(), nullable=False, server_default=sa.text('1')),
        sa.Column('is_vip', sa.Boolean(), nullable=False, server_default=sa.text('0')),
        sa.Column('is_keluar', sa.Boolean(), nullable=False, server_default=sa.text('0')),
        sa.Column('tgl_keluar', sa.Date(), nullable=True),
        sa.Column('alasan_keluar', sa.String(length=255), nullable=True),
        sa.Column('no_telp', sa.String(length=30), nullable=True),
        sa.Column('email', sa.String(length=120), nullable=True),
        sa.Column('alamat', sa.Text(), nullable=True),
        sa.Column('kelurahan', sa.String(length=80), nullable=True),
        sa.Column('kecamatan', sa.String(length=80), nullable=True),
        sa.Column('kota', sa.String(length=80), nullable=True),
        sa.Column('jenis_kelamin', sa.Enum('L', 'P', name='jenis_kelamin_enum'), nullable=True),
        sa.Column('tempat_lahir', sa.String(length=100), nullable=True),
        sa.Column('tgl_lahir', sa.Date(), nullable=True),
        sa.Column('agama', sa.String(length=30), nullable=True),
        sa.Column('status_perkawinan', sa.String(length=30), nullable=True),
        sa.Column('no_ktp', sa.String(length=30), nullable=True),
        sa.Column('no_npwp', sa.String(length=30), nullable=True),
        sa.Column('hobi', sa.String(length=150), nullable=True),
        sa.Column('foto_path', sa.String(length=255), nullable=True),
        sa.Column('tgl_masuk', sa.Date(), nullable=True),
        sa.Column('tmt_cpns', sa.Date(), nullable=True),
        sa.Column('tmt_pns', sa.Date(), nullable=True),
        sa.Column('tmt_pangkat', sa.Date(), nullable=True),
        sa.Column('tmt_class', sa.Date(), nullable=True),
        sa.Column('tmt_jabatan', sa.Date(), nullable=True),
        sa.Column('gol_recruit', sa.String(length=10), nullable=True),
        sa.Column('updated_by', sa.String(length=30), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['golongan_id'], ['master_golongan.id'], onupdate='CASCADE', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['jabatan_id'], ['jabatan.id'], onupdate='CASCADE', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['unit_kerja_id'], ['unit_kerja.id'], onupdate='CASCADE', ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_pegawai_finger_id', 'pegawai', ['finger_id'], unique=True)
    op.create_index('ix_pegawai_golongan_id', 'pegawai', ['golongan_id'], unique=False)
    op.create_index('ix_pegawai_is_keluar', 'pegawai', ['is_keluar'], unique=False)
    op.create_index('ix_pegawai_jabatan_id', 'pegawai', ['jabatan_id'], unique=False)
    op.create_index('ix_pegawai_nama', 'pegawai', ['nama'], unique=False)
    op.create_index('ix_pegawai_nip', 'pegawai', ['nip'], unique=True)
    op.create_index('ix_pegawai_nip_atasan', 'pegawai', ['nip_atasan'], unique=False)
    op.create_index('ix_pegawai_status_aktif_pegawai', 'pegawai', ['status_aktif_pegawai'], unique=False)
    op.create_index('ix_pegawai_status_kepegawaian', 'pegawai', ['status_kepegawaian'], unique=False)
    op.create_index('ix_pegawai_unit_kerja_id', 'pegawai', ['unit_kerja_id'], unique=False)

    op.create_table(
        'riwayat_kepegawaian',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('pegawai_id', sa.BigInteger(), nullable=False),
        sa.Column(
            'jenis_riwayat',
            sa.Enum('mutasi_unit', 'promosi_jabatan', 'kenaikan_pangkat', name='jenis_riwayat_enum'),
            nullable=False,
        ),
        sa.Column('unit_kerja_id', sa.Integer(), nullable=True),
        sa.Column('jabatan_id', sa.Integer(), nullable=True),
        sa.Column('tgl_berlaku', sa.Date(), nullable=False),
        sa.Column('no_sk', sa.String(length=100), nullable=True),
        sa.Column('keterangan', sa.String(length=255), nullable=True),
        sa.Column('created_by', sa.String(length=30), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['jabatan_id'], ['jabatan.id'], onupdate='CASCADE', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['pegawai_id'], ['pegawai.id'], onupdate='CASCADE', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['unit_kerja_id'], ['unit_kerja.id'], onupdate='CASCADE', ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_riwayat_kepegawaian_pegawai_id', 'riwayat_kepegawaian', ['pegawai_id'], unique=False)
    op.create_index('ix_riwayat_kepegawaian_tgl_berlaku', 'riwayat_kepegawaian', ['tgl_berlaku'], unique=False)


def downgrade():
    op.drop_table('riwayat_kepegawaian')
    op.drop_table('pegawai')
    op.drop_table('master_tunkin_class')
    op.drop_table('master_golongan')
    op.drop_table('jabatan')
    op.drop_table('unit_kerja')
