"""0003: Master Kalender, Mesin Fingerprint, Jam Kerja Shift, Aturan Potongan, dan Tunjangan

Revision ID: 0003_master_abs
Revises: 0002_auth_rbac
Create Date: 2026-12-30
"""
from alembic import op
import sqlalchemy as sa


revision = '0003_master_abs'
down_revision = '0002_auth_rbac'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'kalender',
        sa.Column('tgl_kerja', sa.Date(), nullable=False),
        sa.Column('is_libur', sa.Boolean(), nullable=False, server_default=sa.text('0')),
        sa.Column('keterangan', sa.String(length=150), nullable=True),
        sa.Column('updated_by', sa.String(length=30), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('tgl_kerja'),
    )
    op.create_index('ix_kalender_is_libur', 'kalender', ['is_libur'], unique=False)

    op.create_table(
        'mesin_fingerprint',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('unit_kerja_id', sa.Integer(), nullable=False),
        sa.Column('ip_host', sa.String(length=50), nullable=False),
        sa.Column('nama_mesin', sa.String(length=100), nullable=True),
        sa.Column('is_aktif', sa.Boolean(), nullable=False, server_default=sa.text('1')),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['unit_kerja_id'], ['unit_kerja.id'], onupdate='CASCADE', ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('ip_host'),
    )
    op.create_index('ix_mesin_fingerprint_unit_kerja_id', 'mesin_fingerprint', ['unit_kerja_id'], unique=False)

    op.create_table(
        'jam_kerja_shift',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('kode_shift', sa.String(length=15), nullable=False),
        sa.Column('nama_shift', sa.String(length=50), nullable=False),
        sa.Column('jenis_jadwal', sa.Enum('reguler', 'piket_siaga', name='jenis_jadwal_enum'), nullable=False),
        sa.Column('jam_masuk', sa.Time(), nullable=False),
        sa.Column('jam_pulang', sa.Time(), nullable=False),
        sa.Column('lintas_hari', sa.Boolean(), nullable=False, server_default=sa.text('0')),
        sa.Column('scan_in_start', sa.Time(), nullable=True),
        sa.Column('scan_in_end', sa.Time(), nullable=True),
        sa.Column('scan_out_start', sa.Time(), nullable=True),
        sa.Column('scan_out_end', sa.Time(), nullable=True),
        sa.Column('penggantian_tlm1', sa.Boolean(), nullable=False, server_default=sa.text('1')),
        sa.Column('tgl_mulai_berlaku', sa.Date(), nullable=False),
        sa.Column('agenda', sa.String(length=100), nullable=True),
        sa.Column('is_aktif', sa.Boolean(), nullable=False, server_default=sa.text('1')),
        sa.Column('updated_by', sa.String(length=30), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_jam_kerja_shift_is_aktif', 'jam_kerja_shift', ['is_aktif'], unique=False)
    op.create_index('ix_jam_kerja_shift_jenis_jadwal', 'jam_kerja_shift', ['jenis_jadwal'], unique=False)
    op.create_index('ix_jam_kerja_shift_kode_shift', 'jam_kerja_shift', ['kode_shift'], unique=False)
    op.create_index('ix_jam_kerja_shift_tgl_mulai_berlaku', 'jam_kerja_shift', ['tgl_mulai_berlaku'], unique=False)

    op.create_table(
        'aturan_potongan',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column(
            'kategori',
            sa.Enum('TLM', 'PSW', 'SAKIT', 'IJIN', 'CUTI', 'DINASLUAR', 'HUKUMAN', name='kategori_pot_enum'),
            nullable=False,
        ),
        sa.Column('tingkat', sa.String(length=20), nullable=False),
        sa.Column('nama_potongan', sa.String(length=100), nullable=False),
        sa.Column('persen_pot', sa.Numeric(precision=5, scale=2), nullable=False, server_default=sa.text('0')),
        sa.Column('range_awal', sa.Integer(), nullable=False, server_default=sa.text('0')),
        sa.Column('range_akhir', sa.Integer(), nullable=False, server_default=sa.text('0')),
        sa.Column('butuh_pendukung', sa.Boolean(), nullable=False, server_default=sa.text('1')),
        sa.Column('tindakan', sa.String(length=255), nullable=True),
        sa.Column('durasi_pot', sa.Integer(), nullable=False, server_default=sa.text('0')),
        sa.Column('satuan_durasi', sa.String(length=20), nullable=True),
        sa.Column('tgl_mulai', sa.Date(), nullable=False),
        sa.Column('updated_by', sa.String(length=30), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_aturan_potongan_kategori', 'aturan_potongan', ['kategori'], unique=False)
    op.create_index('ix_aturan_potongan_tgl_mulai', 'aturan_potongan', ['tgl_mulai'], unique=False)
    op.create_index('ix_aturan_potongan_tingkat', 'aturan_potongan', ['tingkat'], unique=False)

    op.create_table(
        'master_tunjangan',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('jenis_tunjangan', sa.String(length=50), nullable=False),
        sa.Column('activity', sa.String(length=50), nullable=True),
        sa.Column('nominal', sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column('hari_kerja', sa.SmallInteger(), nullable=True),
        sa.Column('fungsional', sa.String(length=50), nullable=True),
        sa.Column('kode_shift', sa.String(length=15), nullable=True),
        sa.Column('status_pegawai', sa.String(length=20), nullable=True),
        sa.Column('unit_kerja_id', sa.Integer(), nullable=True),
        sa.Column('tgl_mulai', sa.Date(), nullable=False),
        sa.Column('dok_referensi', sa.String(length=255), nullable=True),
        sa.Column('updated_by', sa.String(length=30), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['unit_kerja_id'], ['unit_kerja.id'], onupdate='CASCADE', ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_master_tunjangan_jenis_tunjangan', 'master_tunjangan', ['jenis_tunjangan'], unique=False)
    op.create_index('ix_master_tunjangan_tgl_mulai', 'master_tunjangan', ['tgl_mulai'], unique=False)


def downgrade():
    op.drop_table('master_tunjangan')
    op.drop_table('aturan_potongan')
    op.drop_table('jam_kerja_shift')
    op.drop_table('mesin_fingerprint')
    op.drop_table('kalender')
