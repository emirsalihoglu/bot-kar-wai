"""Turns Turkish time text ("30dk", "yarın 09:00", "cuma 18:30") into a local datetime."""

import re
from datetime import datetime, timedelta

MAX_DAYS = 366

EXAMPLES = "`30dk`, `2sa`, `1 saat 15 dk`, `3 gün`, `21:30`, `yarın 09:00`, `cuma 18:00`, `25.12 14:00`"

UNITS = {
    "sn": 1, "saniye": 1,
    "dk": 60, "dakika": 60,
    "sa": 3600, "saat": 3600,
    "g": 86400, "gun": 86400,
    "hf": 604800, "hafta": 604800,
}
WEEKDAYS = {
    "pazartesi": 0, "sali": 1, "carsamba": 2, "persembe": 3,
    "cuma": 4, "cumartesi": 5, "pazar": 6,
}
DAY_OFFSETS = {"bugun": 0, "yarin": 1}

_AMOUNT = r"(\d+(?:[.,]\d+)?)\s*(" + "|".join(sorted(UNITS, key=len, reverse=True)) + r")(?![a-z])"
_CLOCK = re.compile(r"(?:saat\s+)?(\d{1,2})[:.](\d{2})")
_HOUR = re.compile(r"(?:saat\s+)?(\d{1,2})")
_DATE = re.compile(r"(\d{1,2})[./](\d{1,2})(?:[./](\d{4}))?\s+(.+)")


class TimeParseError(ValueError):
    """The message is Turkish and can be shown to the user."""


def _normalize(text: str) -> str:
    """Lowercase, without Turkish letters, so 'YARIN', 'yarın' and 'yarin' are the same."""
    text = text.replace("İ", "i").replace("I", "i").lower()
    text = text.translate(str.maketrans("ıışçğöü", "iiscgou"))
    text = re.sub(r"(?<=\d)\s*['’][a-z]+", "", text)              # 09:00'da -> 09:00
    text = re.sub(r"\byarim saat\b", "30 dk", text)
    text = re.sub(r"\b(\d+)\s+bucuk\b", r"\1.5", text)            # 1 bucuk saat -> 1.5 saat
    text = re.sub(r"\s+(sonra|icinde)$", "", text.strip())
    return re.sub(r"\s+", " ", text)


def _clock(text: str, hour_only: bool) -> tuple[int, int]:
    match = _CLOCK.fullmatch(text)
    if match:
        hour, minute = int(match[1]), int(match[2])
    else:
        match = _HOUR.fullmatch(text) if hour_only else None
        if not match:
            raise TimeParseError(f"Zamanı anlayamadım. Örnekler: {EXAMPLES}")
        hour, minute = int(match[1]), 0
    if hour > 23 or minute > 59:
        raise TimeParseError("Böyle bir saat yok. Saati `21:30` gibi yazabilirsiniz.")
    return hour, minute


def _duration(text: str) -> timedelta | None:
    """"30dk", "1 saat 15 dk" -> timedelta; None if the text is not a duration."""
    if not re.fullmatch(rf"(?:{_AMOUNT}\s*)+", text):
        return None
    seconds = sum(float(n.replace(",", ".")) * UNITS[u] for n, u in re.findall(_AMOUNT, text))
    if seconds > MAX_DAYS * 86400:
        raise TimeParseError("Bu süre çok uzun. En fazla bir yıl olabilir.")
    return timedelta(seconds=seconds)


def _parse(text: str, now: datetime) -> datetime:
    # Duration: "30dk", "1 saat 15 dk"
    duration = _duration(text)
    if duration is not None:
        return now + duration

    # Day + time: "yarın 09:00", "cuma 18"
    day, _, rest = text.partition(" ")
    if day in DAY_OFFSETS or day in WEEKDAYS:
        if not rest:
            raise TimeParseError("Saati de yazmanız gerekiyor, örneğin `yarın 09:00`.")
        hour, minute = _clock(rest, hour_only=True)
        if day in DAY_OFFSETS:
            offset = DAY_OFFSETS[day]
        else:
            offset = (WEEKDAYS[day] - now.weekday()) % 7
        due = (now + timedelta(days=offset)).replace(hour=hour, minute=minute, second=0, microsecond=0)
        if day in WEEKDAYS and due <= now:
            due += timedelta(days=7)
        return due

    # Date + time: "25.12 14:00", "25.12.2027 14:00"
    match = _DATE.fullmatch(text)
    if match:
        hour, minute = _clock(match[4], hour_only=True)
        try:
            due = datetime(int(match[3] or now.year), int(match[2]), int(match[1]), hour, minute)
            if not match[3] and due <= now:
                due = due.replace(year=now.year + 1)
        except ValueError:
            raise TimeParseError("Böyle bir tarih yok. Tarihi `25.12 14:00` gibi yazabilirsiniz.") from None
        return due

    # Time only: next time the clock shows it
    hour, minute = _clock(text, hour_only=text.startswith("saat "))
    due = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return due if due > now else due + timedelta(days=1)


def parse_duration(text: str) -> timedelta:
    """Returns a length of time or raises TimeParseError."""
    duration = _duration(_normalize(text))
    if duration is None:
        raise TimeParseError("Süreyi anlayamadım. Örnekler: `10dk`, `2sa`, `1 gün`, `1 hafta`")
    return duration


def parse_when(text: str, now: datetime | None = None) -> datetime:
    """Returns a future local datetime or raises TimeParseError."""
    now = now or datetime.now()
    due = _parse(_normalize(text), now)
    if due <= now:
        raise TimeParseError("Bu zaman geçmişte kalmış. İleri bir zaman yazmanız gerekiyor.")
    if due > now + timedelta(days=MAX_DAYS):
        raise TimeParseError("En fazla bir yıl sonrasına hatırlatıcı kurabilirim.")
    return due
