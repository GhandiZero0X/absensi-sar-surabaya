"""0005: Operasional Piket Siaga, Tim Siaga, Jadwal Siaga, dan Otorisasi Siaga

Revision ID: 0005_siaga_oto
Revises: 0004_trx_absensi
Create Date: 2026-12-30
"""
from alembic import op
import sqlalchemy as sa


revision = '0005_siaga_oto'
down_revision = '0004_trx_absensi'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'master_fungsional_siaga',
        sa.Column('id', sa.SmallInteger(), autoincrement=True, nullable=False),
        sa.Column('kode_fungsional', sa.String(length=50), nullable=False),
        sa.Column('nama_fungsional', sa.String(length=80), nullable=False),
        sa.Column('inisial', sa.String(length=5), nullable=True),
        sa.Column('urut_fungsional', sa.Integer(), nullable=False, server_default=sa.text('0')),
        sa.Column('flag', sa.String(length=50), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('kode_fungsional'),
    )

    op.create_table(
        'tim_siaga',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('guid_tim', sa.String(length=36), nullable=False),
        sa.Column('unit_kerja_id', sa.Integer(), nullable=False),
        sa.Column('no_urut_tim', sa.Integer(), nullable=False, server_default=sa.text('1')),
        sa.Column('nama_tim', sa.String(length=80), nullable=False),
        sa.Column('fungsional_tim', sa.String(length=50), nullable=False),
        sa.Column('bulan_periode', sa.SmallInteger(), nullable=False),
        sa.Column('tahun_periode', sa.SmallInteger(), nullable=False),
        sa.Column('kode_shift', sa.String(length=15), nullable=False),
        sa.Column('is_aktif', sa.Boolean(), nullable=False, server_default=sa.text('1')),
        sa.Column('updated_by', sa.String(length=30), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['unit_kerja_id'], ['unit_kerja.id'], onupdate='CASCADE', ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('guid_tim'),
    )
    op.create_index('ix_tim_siaga_bulan_periode', 'tim_siaga', ['bulan_periode'], unique=False)
    op.create_index('ix_tim_siaga_is_aktif', 'tim_siaga', ['is_aktif'], unique=False)
    op.create_index('ix_tim_siaga_tahun_periode', 'tim_siaga', ['tahun_periode'], unique=False)
    op.create_index('ix_tim_siaga_unit_kerja_id', 'tim_siaga', ['unit_kerja_id'], unique=False)

    op.create_table(
        'tim_siaga_anggota',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('tim_siaga_id', sa.BigInteger(), nullable=False),
        sa.Column('pegawai_id', sa.BigInteger(), nullable=False),
        sa.Column('fungsional', sa.String(length=50), nullable=False),
        sa.Column('no_urut', sa.Integer(), nullable=False, server_default=sa.text('1')),
        sa.Column('is_aktif', sa.Boolean(), nullable=False, server_default=sa.text('1')),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['pegawai_id'], ['pegawai.id'], onupdate='CASCADE', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['tim_siaga_id'], ['tim_siaga.id'], onupdate='CASCADE', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('tim_siaga_id', 'pegawai_id', name='uq_tim_anggota_pegawai'),
    )
    op.create_index('ix_tim_siaga_anggota_is_aktif', 'tim_siaga_anggota', ['is_aktif'], unique=False)
    op.create_index('ix_tim_siaga_anggota_pegawai_id', 'tim_siaga_anggota', ['pegawai_id'], unique=False)
    op.create_index('ix_tim_siaga_anggota_tim_siaga_id', 'tim_siaga_anggota', ['tim_siaga_id'], unique=False)

    op.create_table(
        'jadwal_siaga',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('tim_siaga_id', sa.BigInteger(), nullable=True),
        sa.Column('unit_kerja_id', sa.Integer(), nullable=False),
        sa.Column('pegawai_id', sa.BigInteger(), nullable=False),
        sa.Column('pegawai_pengganti_id', sa.BigInteger(), nullable=True),
        sa.Column('tgl_siaga', sa.Date(), nullable=False),
        sa.Column('kode_shift', sa.String(length=15), nullable=False),
        sa.Column('fungsional', sa.String(length=50), nullable=False),
        sa.Column('hadir_shift_1', sa.Boolean(), nullable=False, server_default=sa.text('0')),
        sa.Column('hadir_shift_2', sa.Boolean(), nullable=False, server_default=sa.text('0')),
        sa.Column('status_code', sa.SmallInteger(), nullable=False, server_default=sa.text('1')),
        sa.Column('perihal', sa.String(length=200), nullable=True),
        sa.Column('catatan', sa.String(length=255), nullable=True),
        sa.Column('alasan_perubahan', sa.String(length=255), nullable=True),
        sa.Column('tgl_closing', sa.Date(), nullable=True),
        sa.Column('updated_by', sa.String(length=30), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['pegawai_id'], ['pegawai.id'], onupdate='CASCADE', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['pegawai_pengganti_id'], ['pegawai.id'], onupdate='CASCADE', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['tim_siaga_id'], ['tim_siaga.id'], onupdate='CASCADE', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['unit_kerja_id'], ['unit_kerja.id'], onupdate='CASCADE', ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_jadwal_siaga_pegawai_id', 'jadwal_siaga', ['pegawai_id'], unique=False)
    op.create_index('ix_jadwal_siaga_status_code', 'jadwal_siaga', ['status_code'], unique=False)
    op.create_index('ix_jadwal_siaga_tgl_siaga', 'jadwal_siaga', ['tgl_siaga'], unique=False)
    op.create_index('ix_jadwal_siaga_tim_siaga_id', 'jadwal_siaga', ['tim_siaga_id'], unique=False)
    op.create_index('ix_jadwal_siaga_unit_kerja_id', 'jadwal_siaga', ['unit_kerja_id'], unique=False)

    op.create_table(
        'otorisasi_siaga',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('guid_oto', sa.String(length=36), nullable=False),
        sa.Column('unit_kerja_id', sa.Integer(), nullable=True),
        sa.Column('trx', sa.String(length=50), nullable=False),
        sa.Column('bulan', sa.SmallInteger(), nullable=False),
        sa.Column('tahun', sa.SmallInteger(), nullable=False),
        sa.Column('level_oto', sa.SmallInteger(), nullable=False, server_default=sa.text('1')),
        sa.Column('status_act', sa.SmallInteger(), nullable=False, server_default=sa.text('0')),
        sa.Column('approver_nip', sa.String(length=30), nullable=True),
        sa.Column('jabatan_approver', sa.String(length=150), nullable=True),
        sa.Column('perihal', sa.String(length=200), nullable=True),
        sa.Column('keterangan', sa.String(length=255), nullable=True),
        sa.Column('tgl_pengajuan', sa.DateTime(), nullable=True),
        sa.Column('tgl_keputusan', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['unit_kerja_id'], ['unit_kerja.id'], onupdate='CASCADE', ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_otorisasi_siaga_bulan', 'otorisasi_siaga', ['bulan'], unique=False)
    op.create_index('ix_otorisasi_siaga_guid_oto', 'otorisasi_siaga', ['guid_oto'], unique=False)
    op.create_index('ix_otorisasi_siaga_level_oto', 'otorisasi_siaga', ['level_oto'], unique=False)
    op.create_index('ix_otorisasi_siaga_status_act', 'otorisasi_siaga', ['status_act'], unique=False)
    op.create_index('ix_otorisasi_siaga_tahun', 'otorisasi_siaga', ['tahun'], unique=False)
    op.create_index('ix_otorisasi_siaga_unit_kerja_id', 'otorisasi_siaga', ['unit_kerja_id'], unique=False)


def downgrade():
    op.drop_table('otorisasi_siaga')
    op.drop_table('jadwal_siaga')
    op.drop_table('tim_siaga_anggota')
    op.drop_table('tim_siaga')
    op.drop_table('master_fungsional_siaga')
