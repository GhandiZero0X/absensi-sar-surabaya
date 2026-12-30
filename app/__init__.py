# app/__init__.py
import click
from flask import Flask, jsonify, render_template, request
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_wtf.csrf import CSRFProtect, CSRFError
from config import Config

db = SQLAlchemy()
migrate = Migrate()
csrf = CSRFProtect()

# Import semua model di level module agar SQLAlchemy & Alembic mendeteksi seluruh tabel
import app.models  # noqa: E402, F401


def _wants_json_error():
    """Tentukan apakah respons error harus dikembalikan dalam format JSON."""
    if request.path.startswith('/api/'):
        return True
    if request.is_json or request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return True
    best = request.accept_mimetypes.best_match(['application/json', 'text/html'])
    return (
        best == 'application/json'
        and request.accept_mimetypes[best] > request.accept_mimetypes['text/html']
    )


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
            _wants_json_error()
            or request.method in ('POST', 'PUT', 'PATCH', 'DELETE')
        )
        msg = 'Token CSRF tidak valid atau telah kedaluwarsa. Muat ulang halaman lalu coba kembali.'
        if wants_json:
            return jsonify({'success': False, 'code': 400, 'error': msg, 'message': msg}), 400
        return render_template('errors/403.html', error_message=msg), 400

    @app.errorhandler(403)
    def handle_403_error(error):
        default_msg = 'Anda tidak memiliki hak akses untuk fitur atau halaman ini.'
        desc = getattr(error, 'description', None)
        msg = desc if isinstance(desc, str) and desc and not desc.startswith('You don\'t have the permission') else default_msg
        if _wants_json_error():
            return jsonify({'success': False, 'code': 403, 'error': msg, 'message': msg}), 403
        return render_template('errors/403.html', error_message=msg), 403

    @app.errorhandler(404)
    def handle_404_error(error):
        msg = 'Endpoint atau sumber daya yang diminta tidak ditemukan.'
        if _wants_json_error():
            return jsonify({
                'success': False,
                'code': 404,
                'error': msg,
                'message': msg,
                'path': request.path,
            }), 404
        return render_template('errors/404.html', requested_path=request.path), 404

    @app.errorhandler(500)
    def handle_500_error(error):
        try:
            db.session.rollback()
        except Exception:
            pass
        app.logger.exception('Unhandled 500 error on %s %s', request.method, request.path, exc_info=error)
        msg = 'Terjadi kesalahan internal pada server.'
        if _wants_json_error():
            return jsonify({'success': False, 'code': 500, 'error': msg, 'message': msg}), 500
        return render_template('errors/500.html'), 500

    from app.routes.routes import main
    app.register_blueprint(main)

    @app.context_processor
    def inject_shell_context():
        from flask import session
        from app.models.organisasi import UnitKerja

        unit_name = session.get('unit_kerja')
        if not unit_name and session.get('unit_kerja_id'):
            try:
                uk = db.session.get(UnitKerja, session.get('unit_kerja_id'))
                if uk:
                    unit_name = uk.nama_unit
                    session['unit_kerja'] = unit_name
            except Exception:
                db.session.rollback()
        return {
            'shell_unit_kerja': unit_name or 'Kantor SAR Surabaya',
            'shell_jabatan': session.get('jabatan') or '-',
            'shell_nama': session.get('nama') or 'Tamu',
            'shell_nip': session.get('nip') or '-',
            'shell_roles': session.get('roles') or [],
        }

    _register_cli_commands(app)

    return app
