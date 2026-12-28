"""Every birth date from 1900 to today gets a shift that keeps age 18+ exact."""
from datetime import date, timedelta
from pipeline.privacy import shift_days, adult_from

d, n = date(1900, 1, 1), 0
while d <= date.today():
    off = timedelta(days=shift_days(b"test-key", str(n), d))
    assert adult_from(d + off) == adult_from(d) + off, d
    d += timedelta(days=1); n += 1
print("OK", n, "birth dates")
