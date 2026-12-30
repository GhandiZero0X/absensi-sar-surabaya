"""0006: Kinerja (Butir Kegiatan, SKP, Buku Harian), Media Informasi, Kritik Saran, dan App Settings

Revision ID: 0006_kinerja_media
Revises: 0005_siaga_oto
Create Date: 2026-12-30
"""
from alembic import op
import sqlalchemy as sa


revision = '0006_kinerja_media'
down_revision = '0005_siaga_oto'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'master_butir_kegiatan',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('kode_item', sa.String(length=50), nullable=False),
        sa.Column('jabatan_id', sa.Integer(), nullable=True),
        sa.Column('deskripsi', sa.Text(), nullable=False),
        sa.Column('unsur', sa.Enum('Utama', 'Tambahan', 'Penunjang', name='unsur_kegiatan_enum'), nullable=False),
        sa.Column('angka_kredit', sa.Numeric(precision=8, scale=4), nullable=False, server_default=sa.text('0')),
        sa.Column('target_qty', sa.Numeric(precision=10, scale=2), nullable=False, server_default=sa.text('0')),
        sa.Column('satuan_qty', sa.String(length=50), nullable=True),
        sa.Column('target_mutu', sa.Numeric(precision=5, scale=2), nullable=False, server_default=sa.text('100')),
        sa.Column('target_waktu_bulan', sa.SmallInteger(), nullable=True),
        sa.Column('biaya', sa.Numeric(precision=15, scale=2), nullable=False, server_default=sa.text('0')),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['jabatan_id'], ['jabatan.id'], onupdate='CASCADE', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('kode_item', 'jabatan_id', name='uq_butir_kode_jabatan'),
    )
    op.create_index('ix_master_butir_kegiatan_jabatan_id', 'master_butir_kegiatan', ['jabatan_id'], unique=False)

    op.create_table(
        'skp_pegawai',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('pegawai_id', sa.BigInteger(), nullable=False),
        sa.Column('penilai_id', sa.BigInteger(), nullable=True),
        sa.Column('butir_kegiatan_id', sa.BigInteger(), nullable=True),
        sa.Column('tahun', sa.SmallInteger(), nullable=False),
        sa.Column('tgl_mulai', sa.Date(), nullable=False),
        sa.Column('deskripsi', sa.Text(), nullable=False),
        sa.Column('target_ak', sa.Numeric(precision=8, scale=4), nullable=False, server_default=sa.text('0')),
        sa.Column('target_qty', sa.Numeric(precision=10, scale=2), nullable=False, server_default=sa.text('0')),
        sa.Column('satuan_qty', sa.String(length=50), nullable=True),
        sa.Column('target_mutu', sa.Numeric(precision=5, scale=2), nullable=False, server_default=sa.text('100')),
        sa.Column('status', sa.Enum('draft', 'submitted', 'approved', 'rejected', name='status_skp_enum'), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['butir_kegiatan_id'], ['master_butir_kegiatan.id'], onupdate='CASCADE', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['pegawai_id'], ['pegawai.id'], onupdate='CASCADE', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['penilai_id'], ['pegawai.id'], onupdate='CASCADE', ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_skp_pegawai_pegawai_id', 'skp_pegawai', ['pegawai_id'], unique=False)
    op.create_index('ix_skp_pegawai_status', 'skp_pegawai', ['status'], unique=False)
    op.create_index('ix_skp_pegawai_tahun', 'skp_pegawai', ['tahun'], unique=False)

    op.create_table(
        'buku_harian',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('pegawai_id', sa.BigInteger(), nullable=False),
        sa.Column('skp_id', sa.BigInteger(), nullable=True),
        sa.Column('butir_kegiatan_id', sa.BigInteger(), nullable=True),
        sa.Column('tgl_kegiatan', sa.Date(), nullable=False),
        sa.Column('unsur', sa.Enum('Utama', 'Tambahan', 'Penunjang', name='unsur_buku_harian_enum'), nullable=False),
        sa.Column('deskripsi', sa.Text(), nullable=False),
        sa.Column('qty', sa.Numeric(precision=10, scale=2), nullable=False, server_default=sa.text('1')),
        sa.Column('satuan_qty', sa.String(length=50), nullable=True),
        sa.Column('angka_kredit', sa.Numeric(precision=8, scale=4), nullable=False, server_default=sa.text('0')),
        sa.Column('lampiran_path', sa.String(length=255), nullable=True),
        sa.Column('status_approval', sa.Enum('draft', 'pending', 'approved', 'rejected', name='status_buku_harian_enum'), nullable=False),
        sa.Column('catatan_atasan', sa.String(length=255), nullable=True),
        sa.Column('approved_by_id', sa.BigInteger(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['approved_by_id'], ['pegawai.id'], onupdate='CASCADE', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['butir_kegiatan_id'], ['master_butir_kegiatan.id'], onupdate='CASCADE', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['pegawai_id'], ['pegawai.id'], onupdate='CASCADE', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['skp_id'], ['skp_pegawai.id'], onupdate='CASCADE', ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_buku_harian_pegawai_id', 'buku_harian', ['pegawai_id'], unique=False)
    op.create_index('ix_buku_harian_status_approval', 'buku_harian', ['status_approval'], unique=False)
    op.create_index('ix_buku_harian_tgl_kegiatan', 'buku_harian', ['tgl_kegiatan'], unique=False)

    op.create_table(
        'media_informasi',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('tipe', sa.Enum('pengumuman', 'slide_banner', 'forum', name='tipe_media_enum'), nullable=False),
        sa.Column('judul_file', sa.String(length=150), nullable=True),
        sa.Column('deskripsi', sa.Text(), nullable=False),
        sa.Column('pic', sa.String(length=150), nullable=True),
        sa.Column('alamat', sa.String(length=255), nullable=True),
        sa.Column('publish_start', sa.Date(), nullable=True),
        sa.Column('publish_end', sa.Date(), nullable=True),
        sa.Column('is_aktif', sa.Boolean(), nullable=False, server_default=sa.text('1')),
        sa.Column('created_by', sa.String(length=30), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_media_informasi_is_aktif', 'media_informasi', ['is_aktif'], unique=False)
    op.create_index('ix_media_informasi_publish_start', 'media_informasi', ['publish_start'], unique=False)
    op.create_index('ix_media_informasi_tipe', 'media_informasi', ['tipe'], unique=False)

    op.create_table(
        'kritik_saran',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('pegawai_id', sa.BigInteger(), nullable=True),
        sa.Column('nama_pengirim', sa.String(length=100), nullable=False),
        sa.Column('email', sa.String(length=120), nullable=True),
        sa.Column('instansi', sa.String(length=100), nullable=True),
        sa.Column('isi_saran', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['pegawai_id'], ['pegawai.id'], onupdate='CASCADE', ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )

    op.create_table(
        'app_settings',
        sa.Column('setting_key', sa.String(length=60), nullable=False),
        sa.Column('setting_value', sa.Text(), nullable=True),
        sa.Column('is_secret', sa.Boolean(), nullable=False, server_default=sa.text('0')),
        sa.Column('updated_by', sa.String(length=30), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('setting_key'),
    )


def downgrade():
    op.drop_table('app_settings')
    op.drop_table('kritik_saran')
    op.drop_table('media_informasi')
    op.drop_table('buku_harian')
    op.drop_table('skp_pegawai')
    op.drop_table('master_butir_kegiatan')
