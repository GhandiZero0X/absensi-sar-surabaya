"""0002: Autentikasi, RBAC (Roles, Users, UserRoles), dan Audit Logs

Revision ID: 0002_auth_rbac
Revises: 0001_master_org
Create Date: 2026-12-30
"""
from alembic import op
import sqlalchemy as sa


revision = '0002_auth_rbac'
down_revision = '0001_master_org'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'roles',
        sa.Column('id', sa.SmallInteger(), autoincrement=True, nullable=False),
        sa.Column('kode_role', sa.String(length=30), nullable=False),
        sa.Column('nama_role', sa.String(length=80), nullable=False),
        sa.Column('level', sa.SmallInteger(), nullable=False, server_default=sa.text('10')),
        sa.Column('deskripsi', sa.String(length=255), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('kode_role'),
    )

    op.create_table(
        'users',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('pegawai_id', sa.BigInteger(), nullable=True),
        sa.Column('username', sa.String(length=50), nullable=False),
        sa.Column('password_hash', sa.String(length=255), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.text('1')),
        sa.Column('last_login_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['pegawai_id'], ['pegawai.id'], onupdate='CASCADE', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('pegawai_id'),
    )
    op.create_index('ix_users_is_active', 'users', ['is_active'], unique=False)
    op.create_index('ix_users_username', 'users', ['username'], unique=True)

    op.create_table(
        'user_roles',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('role_id', sa.SmallInteger(), nullable=False),
        sa.Column('modul', sa.Enum('ALL', 'HRIS', 'SIAGA', 'KINERJA', 'EDOC', name='user_modul_enum'), nullable=False),
        sa.Column('unit_kerja_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['role_id'], ['roles.id'], onupdate='CASCADE', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['unit_kerja_id'], ['unit_kerja.id'], onupdate='CASCADE', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], onupdate='CASCADE', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'role_id', 'modul', name='uq_user_role_modul'),
    )

    op.create_table(
        'audit_logs',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=True),
        sa.Column('actor_nip', sa.String(length=30), nullable=True),
        sa.Column('modul', sa.String(length=30), nullable=False),
        sa.Column('aksi', sa.String(length=50), nullable=False),
        sa.Column('target_table', sa.String(length=60), nullable=True),
        sa.Column('target_id', sa.String(length=100), nullable=True),
        sa.Column('detail_json', sa.JSON(), nullable=True),
        sa.Column('ip_address', sa.String(length=45), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], onupdate='CASCADE', ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_audit_logs_actor_nip', 'audit_logs', ['actor_nip'], unique=False)
    op.create_index('ix_audit_logs_modul', 'audit_logs', ['modul'], unique=False)


def downgrade():
    op.drop_table('audit_logs')
    op.drop_table('user_roles')
    op.drop_table('users')
    op.drop_table('roles')
