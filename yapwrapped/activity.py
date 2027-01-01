"""Calendar and rolling-window statistics shared by exports and tracked chats."""
import calendar
import re
from collections import Counter, deque
from datetime import date, datetime, timedelta
from statistics import median
from typing import Iterable, NamedTuple


class InputError(ValueError):
    pass


def period(caption):
    s = caption.strip()
    if s.lower() in ('', 'all'):
        return date.min, date.max
    try:
        if re.fullmatch(r'\d{4}', s):
            return date(int(s), 1, 1), date(int(s), 12, 31)
        if re.fullmatch(r'\d{4}-\d{2}-\d{2} +\d{4}-\d{2}-\d{2}', s):
            a, b = map(date.fromisoformat, s.split())
            if a <= b:
                return a, b
    except ValueError:
        pass
    raise InputError('Use a year like 2026, two dates like 2026-01-01 2026-06-30, or no caption.')


class Fortnight(NamedTuple):
    start: str
    end: str
    messages: int
    active_days: int


def _fortnight(days, end):
    start = end - timedelta(days=13)
    counts = [days[start + timedelta(days=i)] for i in range(14)]
    return Fortnight(start.isoformat(), end.isoformat(), sum(counts), sum(n > 0 for n in counts))


def activity_stats(times: Iterable[datetime]) -> dict:
    """Consume eligible timestamps in chronological order. Keep only aggregates."""
    days = Counter()
    hours = [0] * 24
    weekdays = [0] * 7
    weekly = Counter()
    previous_slot = None
    window = deque()
    width = timedelta(minutes=10)
    burst_n = 0
    for stamp in times:
        day, hour = stamp.date(), stamp.hour
        days[day] += 1
        hours[hour] += 1
        weekdays[day.weekday()] += 1
        # A hundred messages in one hour still count as one visit that week.
        if (day, hour) != previous_slot:
            weekly[day.weekday(), hour] += 1
            previous_slot = day, hour

        while window and stamp - window[0] >= width:
            window.popleft()
        window.append(stamp)
        if len(window) > burst_n:
            burst_start, burst_n = window[0], len(window)

    if not days:
        raise InputError('No dated messages in that period. Try another year or export.')
    first, last = next(iter(days)), next(reversed(days))
    span = (last - first).days + 1
    peak, peak_n = days.most_common(1)[0]
    run = streak = 0
    previous = None
    for day in days:
        run = run + 1 if previous and (day - previous).days == 1 else 1
        streak = max(streak, run)
        previous = day

    # Boundary dates can be partial. Compare equal weekday mixes inside them.
    comparison = None
    if span >= 30:
        comparison = (_fortnight(days, last - timedelta(days=15)),
                      _fortnight(days, last - timedelta(days=1)))
    (weekday, hour), weeks = weekly.most_common(1)[0]
    return dict(
        total=sum(hours), days=len(days), span=span, streak=streak,
        year=str(first.year) if first.year == last.year else f'{first.year}–{last.year}',
        first=first.isoformat(), last=last.isoformat(), peak=peak.isoformat(), peak_n=peak_n,
        hour=hours.index(max(hours)), hours=hours, weekday=calendar.day_name[weekdays.index(max(weekdays))],
        median_day=median(days.values()), burst_n=burst_n,
        burst_start=burst_start.replace(tzinfo=None).isoformat(' ') if burst_n > 1 else None,
        weekly=(calendar.day_name[weekday], hour, weeks) if weeks >= 3 else None,
        comparison=comparison,
    )


def _messages(count):
    return f'{count:,} message' + ('' if count == 1 else 's')


def insight_text(stats, *, sample=False, live=False):
    """Only show evidence from the selected chat. No sender or text fields."""
    source = 'Fictional chat' if sample else 'Tracked messages · SGT' if live else 'Export time'
    lines = [
        '✳ Chat rhythm',
        f"{stats['first']} – {stats['last']} · {source}",
        '',
        f"{_messages(stats['total'])} · {stats['days']:,} active day{'s' if stats['days'] != 1 else ''}",
    ]
    if stats['days'] > 1:
        typical = f"{stats['median_day']:,}".removesuffix('.0')
        lines.extend([f"Median per active day · {typical}",
                      f"Busiest day · {stats['peak']} ({_messages(stats['peak_n'])})"])
    if stats['burst_n'] > 1:
        lines.append(f"Busiest 10 minutes · {stats['burst_n']:,} messages from {stats['burst_start']}")
    if stats['weekly']:
        weekday, hour, weeks = stats['weekly']
        lines.append(f"Weekly rhythm · {weeks} {weekday}s with messages from {hour:02}:00 to {hour:02}:59")
    if stats['comparison']:
        lines.extend(['', 'Two weeks at a time · excluding the final day'])
        for block in stats['comparison']:
            lines.append(f'{block.start} – {block.end} · {_messages(block.messages)} · {block.active_days}/14 active days')
        before, after = stats['comparison']
        delta = after.messages - before.messages
        if delta:
            direction = 'more' if delta > 0 else 'fewer'
            lines.append(f"Change · {abs(delta):,} {direction} message{'s' if abs(delta) != 1 else ''}")
        else:
            lines.append('Same message count in both periods.')
    else:
        lines.extend(['', 'A two-week comparison needs a chat spanning at least 30 days.'])
    if live:
        lines.append('Only messages the bot saw count. Tracking may have gaps.')
    return '\n'.join(lines)
