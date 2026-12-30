# app/__init__.py
import click
from flask import Flask, jsonify, request
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_wtf.csrf import CSRFProtect, CSRFError
from config import Config

db = SQLAlchemy()
migrate = Migrate()
csrf = CSRFProtect()

# Import semua model di level module agar SQLAlchemy & Alembic mendeteksi seluruh tabel
import app.models  # noqa: E402, F401


def _register_cli_commands(app):
    """Daftarkan perintah Flask CLI untuk seeder dan reset database lokal."""

    @app.cli.command('seed')
    def seed_command():
        """Jalankan seluruh seeder secara idempoten."""
        from app.seeds import seed_all

        seed_all()
        click.echo('Seeder database berhasil dijalankan.')

    @app.cli.command('fresh-db')
    @click.option('--yes', is_flag=True, help='Konfirmasi drop seluruh tabel sebelum migrasi ulang.')
    def fresh_db_command(yes):
        """Drop semua tabel, jalankan migrasi dari nol, lalu jalankan seeder."""
        from flask_migrate import upgrade
        from sqlalchemy import text
        from app.seeds import seed_all

        if not yes:
            click.confirm(
                'Ini akan menghapus seluruh tabel di database target dan menjalankan ulang migrasi + seeder. Lanjutkan?',
                abort=True,
            )

        db.session.execute(text('SET FOREIGN_KEY_CHECKS = 0'))
        rows = db.session.execute(text('SHOW TABLES')).fetchall()
        for (tbl,) in rows:
            db.session.execute(text(f'DROP TABLE IF EXISTS `{tbl}`'))
        db.session.execute(text('SET FOREIGN_KEY_CHECKS = 1'))
        db.session.commit()

        upgrade()
        seed_all()
        click.echo('Fresh migration dan seeder selesai dijalankan.')


def create_app():
    app = Flask(
        __name__,
        template_folder='templates',
        static_folder='static',
    )
    app.config.from_object(Config)

    db.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)

    @app.errorhandler(CSRFError)
    def handle_csrf_error(error):
        wants_json = (
            request.path.startswith('/api/')
            or request.is_json
            or request.headers.get('X-Requested-With') == 'XMLHttpRequest'
            or request.method in ('POST', 'PUT', 'PATCH', 'DELETE')
        )
        msg = 'Token CSRF tidak valid atau telah kedaluwarsa. Muat ulang halaman lalu coba kembali.'
        if wants_json:
            return jsonify({'success': False, 'error': msg, 'message': msg}), 400
        return msg, 400

    from app.routes.routes import main
    app.register_blueprint(main)

    @app.context_processor
    def inject_shell_context():
        from flask import session
        from app.models.organisasi import UnitKerja

        unit_name = session.get('unit_kerja')
        if not unit_name and session.get('unit_kerja_id'):
            uk = db.session.get(UnitKerja, session.get('unit_kerja_id'))
            if uk:
                unit_name = uk.nama_unit
                session['unit_kerja'] = unit_name
        return {
            'shell_unit_kerja': unit_name or 'Kantor SAR Surabaya',
            'shell_jabatan': session.get('jabatan') or '-',
            'shell_nama': session.get('nama') or 'Tamu',
            'shell_nip': session.get('nip') or '-',
            'shell_roles': session.get('roles') or [],
        }

    _register_cli_commands(app)

    return app
