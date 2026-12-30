"""Utilitas tanggal & waktu berbasis timezone eksplisit (UTC & Asia/Jakarta untuk SAR Surabaya)."""

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

JAKARTA_TZ = ZoneInfo('Asia/Jakarta')


def utc_now() -> datetime:
    """Waktu UTC saat ini (naive) untuk kolom MariaDB DATETIME."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def jakarta_now() -> datetime:
    """Waktu lokal Asia/Jakarta (WIB) saat ini (naive) untuk transaksi absensi & operasional Surabaya."""
    return datetime.now(JAKARTA_TZ).replace(tzinfo=None)


def jakarta_today() -> date:
    """Tanggal lokal Asia/Jakarta (WIB) saat ini."""
    return datetime.now(JAKARTA_TZ).date()


def as_date(val):
    """Konversi datetime/date ke date."""
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date()
    return val


def safe_int(value, default=None):
    """Konversi nilai ke integer dengan aman."""
    try:
        if value is None or value == '':
            return default
        return int(value)
    except (ValueError, TypeError):
        return default


def safe_date(value):
    """Konversi berbagai format tanggal (YYYY-MM-DD, DD-MM-YYYY, DD-Mon-YYYY, DD Mon YYYY) ke date."""
    if not value:
        return None
    if hasattr(value, 'year'):
        return value.date() if isinstance(value, datetime) else value
    raw = str(value).strip()
    for fmt in ('%Y-%m-%d', '%d-%m-%Y', '%d-%b-%Y', '%d %b %Y'):
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return None


def time_to_dt(tgl_date: date, val, fallback_hhmm: str = '07:30') -> datetime:
    """Gabungkan objek date dengan time/datetime/string HH:MM menjadi datetime."""
    if val is None:
        hh, mm = map(int, fallback_hhmm.split(':'))
        return datetime.combine(tgl_date, datetime.min.time().replace(hour=hh, minute=mm))
    if isinstance(val, datetime):
        return datetime.combine(tgl_date, val.time())
    if hasattr(val, 'hour'):
        return datetime.combine(tgl_date, val)
    s = str(val).strip()[:5]
    hh, mm = map(int, s.split(':'))
    return datetime.combine(tgl_date, datetime.min.time().replace(hour=hh, minute=mm))


def parse_bulan_range(bulan_str: str):
    """Ubah string YYYY-MM menjadi tuple (tgl_awal, tgl_akhir) dalam bulan tersebut."""
    tahun, bulan = map(int, bulan_str.split('-'))
    tgl_awal = date(tahun, bulan, 1)
    if bulan == 12:
        tgl_akhir = date(tahun + 1, 1, 1) - timedelta(days=1)
    else:
        tgl_akhir = date(tahun, bulan + 1, 1) - timedelta(days=1)
    return tgl_awal, tgl_akhir
