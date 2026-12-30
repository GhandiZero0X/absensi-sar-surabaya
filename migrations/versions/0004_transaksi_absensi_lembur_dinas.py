"""0004: Transaksi Absensi, Log Finger Mentah, Lembur, Sprin, dan Ketidakhadiran/Dinas

Revision ID: 0004_trx_absensi
Revises: 0003_master_abs
Create Date: 2026-12-30
"""
from alembic import op
import sqlalchemy as sa


revision = '0004_trx_absensi'
down_revision = '0003_master_abs'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'log_finger_mentah',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('pegawai_id', sa.BigInteger(), nullable=True),
        sa.Column('finger_id', sa.String(length=20), nullable=False),
        sa.Column('waktu', sa.DateTime(), nullable=False),
        sa.Column('status_scan', sa.Enum('IN', 'OUT', '0', '1', name='status_scan_enum'), nullable=False),
        sa.Column('mesin_ip', sa.String(length=100), nullable=True),
        sa.Column('sumber', sa.Enum('FINGER', 'MANUAL_NON_FINGER', 'INJECT', name='sumber_log_finger_enum'), nullable=False),
        sa.Column('keterangan', sa.String(length=255), nullable=True),
        sa.Column('ref_dokumen', sa.String(length=150), nullable=True),
        sa.Column('created_by', sa.String(length=30), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['pegawai_id'], ['pegawai.id'], onupdate='CASCADE', ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_log_finger_mentah_finger_id', 'log_finger_mentah', ['finger_id'], unique=False)
    op.create_index('ix_log_finger_mentah_pegawai_id', 'log_finger_mentah', ['pegawai_id'], unique=False)
    op.create_index('ix_log_finger_mentah_sumber', 'log_finger_mentah', ['sumber'], unique=False)
    op.create_index('ix_log_finger_mentah_waktu', 'log_finger_mentah', ['waktu'], unique=False)

    op.create_table(
        'absensi',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('pegawai_id', sa.BigInteger(), nullable=False),
        sa.Column('tgl_kerja', sa.Date(), nullable=False),
        sa.Column('shift_id', sa.Integer(), nullable=True),
        sa.Column('potongan_tlm_id', sa.Integer(), nullable=True),
        sa.Column('potongan_psw_id', sa.Integer(), nullable=True),
        sa.Column('jam_masuk', sa.DateTime(), nullable=True),
        sa.Column('jam_pulang', sa.DateTime(), nullable=True),
        sa.Column('jam_baku_masuk', sa.DateTime(), nullable=True),
        sa.Column('jam_baku_pulang', sa.DateTime(), nullable=True),
        sa.Column('transaksi_in', sa.String(length=50), nullable=True),
        sa.Column('transaksi_out', sa.String(length=50), nullable=True),
        sa.Column('ket_in', sa.String(length=500), nullable=True),
        sa.Column('ket_out', sa.String(length=500), nullable=True),
        sa.Column('tingkat_tlm', sa.String(length=20), nullable=True),
        sa.Column('awal_tlm_menit', sa.Integer(), nullable=False, server_default=sa.text('0')),
        sa.Column('total_tlm_menit', sa.Integer(), nullable=False, server_default=sa.text('0')),
        sa.Column('persen_pot_tlm', sa.Numeric(precision=5, scale=2), nullable=False, server_default=sa.text('0')),
        sa.Column('tingkat_psw', sa.String(length=20), nullable=True),
        sa.Column('total_psw_menit', sa.Integer(), nullable=False, server_default=sa.text('0')),
        sa.Column('persen_pot_psw', sa.Numeric(precision=5, scale=2), nullable=False, server_default=sa.text('0')),
        sa.Column('is_in_valid', sa.Boolean(), nullable=False, server_default=sa.text('0')),
        sa.Column('is_out_valid', sa.Boolean(), nullable=False, server_default=sa.text('0')),
        sa.Column('pendukung_in', sa.Boolean(), nullable=False, server_default=sa.text('0')),
        sa.Column('pendukung_out', sa.Boolean(), nullable=False, server_default=sa.text('0')),
        sa.Column('status_uang_makan', sa.Boolean(), nullable=False, server_default=sa.text('1')),
        sa.Column('ref_transaksi_id', sa.String(length=100), nullable=True),
        sa.Column('updated_in_by', sa.String(length=30), nullable=True),
        sa.Column('updated_in_at', sa.DateTime(), nullable=True),
        sa.Column('updated_out_by', sa.String(length=30), nullable=True),
        sa.Column('updated_out_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['pegawai_id'], ['pegawai.id'], onupdate='CASCADE', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['potongan_psw_id'], ['aturan_potongan.id'], onupdate='CASCADE', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['potongan_tlm_id'], ['aturan_potongan.id'], onupdate='CASCADE', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['shift_id'], ['jam_kerja_shift.id'], onupdate='CASCADE', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['tgl_kerja'], ['kalender.tgl_kerja'], onupdate='CASCADE', ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('pegawai_id', 'tgl_kerja', name='uq_absensi_peg_tgl'),
    )
    op.create_index('ix_absensi_pegawai_id', 'absensi', ['pegawai_id'], unique=False)
    op.create_index('ix_absensi_ref_transaksi_id', 'absensi', ['ref_transaksi_id'], unique=False)
    op.create_index('ix_absensi_tgl_kerja', 'absensi', ['tgl_kerja'], unique=False)
    op.create_index('ix_absensi_transaksi_in', 'absensi', ['transaksi_in'], unique=False)

    op.create_table(
        'lembur',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('pegawai_id', sa.BigInteger(), nullable=False),
        sa.Column('tgl_kerja', sa.Date(), nullable=False),
        sa.Column('jam_in', sa.DateTime(), nullable=True),
        sa.Column('jam_out', sa.DateTime(), nullable=True),
        sa.Column('jam_baku_in', sa.DateTime(), nullable=True),
        sa.Column('jam_baku_out', sa.DateTime(), nullable=True),
        sa.Column('no_surat', sa.String(length=250), nullable=True),
        sa.Column('keterangan', sa.String(length=255), nullable=True),
        sa.Column('updated_by', sa.String(length=30), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['pegawai_id'], ['pegawai.id'], onupdate='CASCADE', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['tgl_kerja'], ['kalender.tgl_kerja'], onupdate='CASCADE', ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_lembur_no_surat', 'lembur', ['no_surat'], unique=False)
    op.create_index('ix_lembur_pegawai_id', 'lembur', ['pegawai_id'], unique=False)
    op.create_index('ix_lembur_tgl_kerja', 'lembur', ['tgl_kerja'], unique=False)

    op.create_table(
        'sprin',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('no_sprin', sa.String(length=100), nullable=False),
        sa.Column('tipe_sprin', sa.Enum('DL', 'OPR', 'POT', name='tipe_sprin_enum'), nullable=False),
        sa.Column('klasifikasi_kode', sa.String(length=10), nullable=True),
        sa.Column('tgl_sprin', sa.Date(), nullable=False),
        sa.Column('tgl_awal', sa.Date(), nullable=False),
        sa.Column('tgl_akhir', sa.Date(), nullable=False),
        sa.Column('perihal', sa.String(length=500), nullable=False),
        sa.Column('penempatan', sa.String(length=255), nullable=True),
        sa.Column('menimbang_json', sa.JSON(), nullable=True),
        sa.Column('dasar_json', sa.JSON(), nullable=True),
        sa.Column('untuk_json', sa.JSON(), nullable=True),
        sa.Column('absensi_finger', sa.Boolean(), nullable=False, server_default=sa.text('0')),
        sa.Column('status_uang_makan', sa.Boolean(), nullable=False, server_default=sa.text('1')),
        sa.Column('nip_otorisator', sa.String(length=30), nullable=True),
        sa.Column('jabatan_otorisator', sa.String(length=150), nullable=True),
        sa.Column('lampiran_path', sa.String(length=255), nullable=True),
        sa.Column('created_by', sa.String(length=30), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('no_sprin'),
    )
    op.create_index('ix_sprin_tgl_awal', 'sprin', ['tgl_awal'], unique=False)
    op.create_index('ix_sprin_tipe_sprin', 'sprin', ['tipe_sprin'], unique=False)

    op.create_table(
        'ketidakhadiran_dinas',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('pegawai_id', sa.BigInteger(), nullable=False),
        sa.Column('sprin_id', sa.BigInteger(), nullable=True),
        sa.Column(
            'kategori',
            sa.Enum('DinasLuar', 'Cuti', 'Sakit', 'Ijin', 'Alpa', 'WFH', name='kategori_ketidakhadiran_enum'),
            nullable=False,
        ),
        sa.Column('sub_jenis', sa.String(length=50), nullable=True),
        sa.Column('tgl_awal', sa.Date(), nullable=False),
        sa.Column('tgl_akhir', sa.Date(), nullable=False),
        sa.Column('penempatan', sa.String(length=255), nullable=True),
        sa.Column('keterangan', sa.String(length=500), nullable=True),
        sa.Column('no_surat', sa.String(length=250), nullable=True),
        sa.Column('lampiran_path', sa.String(length=255), nullable=True),
        sa.Column('pendukung_valid', sa.Boolean(), nullable=False, server_default=sa.text('0')),
        sa.Column('status_uang_makan', sa.Boolean(), nullable=False, server_default=sa.text('1')),
        sa.Column(
            'status_approval',
            sa.Enum('pending', 'approved', 'rejected', name='status_approval_dinas_enum'),
            nullable=False,
        ),
        sa.Column('updated_by', sa.String(length=30), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['pegawai_id'], ['pegawai.id'], onupdate='CASCADE', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['sprin_id'], ['sprin.id'], onupdate='CASCADE', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_ketidakhadiran_dinas_kategori', 'ketidakhadiran_dinas', ['kategori'], unique=False)
    op.create_index('ix_ketidakhadiran_dinas_no_surat', 'ketidakhadiran_dinas', ['no_surat'], unique=False)
    op.create_index('ix_ketidakhadiran_dinas_pegawai_id', 'ketidakhadiran_dinas', ['pegawai_id'], unique=False)
    op.create_index('ix_ketidakhadiran_dinas_sprin_id', 'ketidakhadiran_dinas', ['sprin_id'], unique=False)
    op.create_index('ix_ketidakhadiran_dinas_status_approval', 'ketidakhadiran_dinas', ['status_approval'], unique=False)
    op.create_index('ix_ketidakhadiran_dinas_tgl_awal', 'ketidakhadiran_dinas', ['tgl_awal'], unique=False)


def downgrade():
    op.drop_table('ketidakhadiran_dinas')
    op.drop_table('sprin')
    op.drop_table('lembur')
    op.drop_table('absensi')
    op.drop_table('log_finger_mentah')
