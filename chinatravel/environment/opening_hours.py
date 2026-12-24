"""Opening intervals within one itinerary day."""


def _minutes(clock):
    hours, minutes = clock.split(":")
    return int(hours) * 60 + int(minutes)


def opening_minutes(opening, closing):
    duration = _minutes(closing) - _minutes(opening)
    return duration if duration > 0 else duration + 24 * 60


def daily_window(opening, closing, arrival):
    """Return the current or next opening interval on the arrival day.

    An overnight venue has an early and a late interval. An arrival at the
    morning closing time can only use the late interval. Equal endpoints
    denote a full day in the sandbox.
    """
    start = _minutes(opening)
    end = _minutes(closing)
    if start == end:
        return "00:00", "24:00"
    if start < end:
        return opening, closing
    if _minutes(arrival) < end:
        return "00:00", closing
    return opening, "24:00"


def visit_during_opening_hours(opening, closing, start, end):
    """Require one continuous visit contained in a single opening interval."""
    first, last = daily_window(opening, closing, start)
    return _minutes(first) <= _minutes(start) < _minutes(end) <= _minutes(last)


def breakfast_overlaps_service(start, end):
    first = _minutes(start)
    last = _minutes(end)
    return first < last and first < 9 * 60 and last > 6 * 60


def meal_window(opening, closing, arrival, meal):
    """Start at the first available minute after arrival and meal service start."""
    earliest, latest = {
        "breakfast": ("06:00", "09:00"),
        "lunch": ("11:00", "14:00"),
        "dinner": ("17:00", "20:00"),
    }[meal]
    ready = max(arrival, earliest, key=_minutes)
    first, last = daily_window(opening, closing, ready)
    start = max(first, ready, key=_minutes)
    if _minutes(start) >= _minutes(last):
        raise ValueError("Restaurant is closed for the rest of the day")
    if _minutes(start) >= _minutes(latest):
        raise ValueError(f"{meal} must start before {latest}")
    return start, last


def can_start_visit(opening, closing, arrival):
    first, last = daily_window(opening, closing, arrival)
    return _minutes(first) <= _minutes(arrival) < _minutes(last)
