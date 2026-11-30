from datetime import date, timedelta
import httpx
from core.config import settings

_HOLIDAY_CACHE: dict[int, set[date]] = {}

# Fallback Philippine Regular Holidays if offline during live defense
_FALLBACK_PH_HOLIDAYS = [
    (1, 1),   # New Year's Day
    (4, 9),   # Araw ng Kagitingan
    (5, 1),   # Labor Day
    (6, 12),  # Independence Day
    (8, 21),  # Ninoy Aquino Day
    (8, 31),  # National Heroes Day
    (11, 1),  # All Saints' Day
    (11, 30), # Bonifacio Day
    (12, 8),  # Feast of the Immaculate Conception
    (12, 24), # Christmas Eve
    (12, 25), # Christmas Day
    (12, 30), # Rizal Day
    (12, 31), # Last Day of the Year
]


async def get_ph_holidays(year: int) -> set[date]:
    if year in _HOLIDAY_CACHE:
        return _HOLIDAY_CACHE[year]

    url = f"{settings.NAGER_DATE_BASE_URL}/{year}/PH"
    holidays: set[date] = set()
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            for item in resp.json():
                holidays.add(date.fromisoformat(item["date"]))
    except Exception:
        holidays = {date(year, m, d) for m, d in _FALLBACK_PH_HOLIDAYS}

    _HOLIDAY_CACHE[year] = holidays
    return holidays


async def calculate_clearance_deadline(start_date: date, business_days: int = 10) -> date:
    current = start_date
    days_added = 0
    holidays = await get_ph_holidays(current.year)

    while days_added < business_days:
        current += timedelta(days=1)
        if current.year not in _HOLIDAY_CACHE:
            holidays = holidays | (await get_ph_holidays(current.year))
        if current.weekday() < 5 and current not in holidays:
            days_added += 1

    return current
