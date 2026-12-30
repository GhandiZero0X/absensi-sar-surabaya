# app/__init__.py
import click
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from config import Config

db = SQLAlchemy()
migrate = Migrate()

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

    from app.routes.routes import main
    app.register_blueprint(main)

    _register_cli_commands(app)

    return app
