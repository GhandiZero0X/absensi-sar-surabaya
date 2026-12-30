from app import db
from app.seeds.master_organisasi import seed_master_organisasi
from app.seeds.auth_dan_pegawai import seed_auth_dan_pegawai
from app.seeds.master_absensi import seed_master_absensi
from app.seeds.transaksi_sampel import seed_transaksi_sampel


def seed_all():
    """Jalankan seluruh seeder secara berurutan dan idempoten."""
    seed_master_organisasi()
    db.session.commit()

    seed_auth_dan_pegawai()
    db.session.commit()

    seed_master_absensi()
    db.session.commit()

    seed_transaksi_sampel()
    db.session.commit()


if __name__ == '__main__':
    from app import create_app

    app = create_app()
    with app.app_context():
        seed_all()
        print('Seeder selesai dijalankan dengan sukses.')
