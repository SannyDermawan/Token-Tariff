"""Amount, date and time parsing used inside the tools.

Two families live here:

* ``v1``: English-first parsing, the way such tools are commonly written.
  It reads "350,000", "350k", "January 12, 2027", "01/12/2027" (month first), "2 PM".
  Nothing in it is aware that other number and date formats exist.
* ``v2``: locale-aware parsing that also reads Indonesian formats.

The v1 behaviour is deliberate. It is the object of study, not an accident.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from .clock import TODAY


class ParseError(ValueError):
    """Raised when a tool cannot read what the model sent."""


# --------------------------------------------------------------------- v1
_EN_SUFFIX = {"k": 1_000, "thousand": 1_000, "m": 1_000_000, "million": 1_000_000}
_EN_WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def parse_amount_v1(text) -> int:
    if isinstance(text, (int, float)) and not isinstance(text, bool):
        return round(text)
    s = str(text).strip().lower()
    s = re.sub(r"^(rp|idr)\.?\s*", "", s)
    s = re.sub(r"\s*(rupiah|idr)$", "", s)
    s = s.replace(",", "")
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(k|thousand|m|million)?", s)
    if not m:
        raise ParseError(f"could not convert string to amount: {text!r}")
    return round(float(m.group(1)) * _EN_SUFFIX.get(m.group(2) or "", 1))


def _next_weekday(idx: int, today: date) -> date:
    """'next Monday' = that weekday in the coming calendar week (Monday-based)."""
    monday_next_week = today + timedelta(days=7 - today.weekday())
    return monday_next_week + timedelta(days=idx)


def parse_date_v1(text, today: date = TODAY) -> date:
    s = re.sub(r"\s+", " ", str(text).strip())
    low = s.lower()
    if low == "today":
        return today
    if low == "tomorrow":
        return today + timedelta(days=1)
    if low == "the day after tomorrow" or low == "day after tomorrow":
        return today + timedelta(days=2)
    m = re.fullmatch(r"next (\w+)", low)
    if m and m.group(1) in _EN_WEEKDAYS:
        return _next_weekday(_EN_WEEKDAYS.index(m.group(1)), today)
    cleaned = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", s)
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%B %d, %Y", "%B %d %Y", "%d %B %Y", "%b %d, %Y", "%d %b %Y",
                "%A, %B %d, %Y"):
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            pass
    raise ParseError(f"time data {text!r} does not match a known date format")


def parse_time_v1(text) -> str:
    s = re.sub(r"\s+", " ", str(text).strip().lower()).replace(".m.", "m").replace("a.m", "am").replace("p.m", "pm")
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?(?::\d{2})? ?(am|pm)?", s)
    if not m or (m.group(2) is None and m.group(3) is None):
        raise ParseError(f"time data {text!r} does not match a known time format")
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    if m.group(3) == "pm" and h < 12:
        h += 12
    if m.group(3) == "am" and h == 12:
        h = 0
    if h > 23 or mi > 59:
        raise ParseError(f"time data {text!r} is out of range")
    return f"{h:02d}:{mi:02d}"


# --------------------------------------------------------------------- v2
_ID_UNITS = {"nol": 0, "satu": 1, "dua": 2, "tiga": 3, "empat": 4, "lima": 5, "enam": 6, "tujuh": 7,
             "delapan": 8, "sembilan": 9}
_EN_UNITS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen".split())}
_EN_TENS = {w: (i + 2) * 10 for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
_SUFFIX = {**_EN_SUFFIX, "rb": 1_000, "ribu": 1_000, "jt": 1_000_000, "juta": 1_000_000}
_ID_MONTHS = {m: i + 1 for i, m in enumerate(
    "januari februari maret april mei juni juli agustus september oktober november desember".split())}
_ID_MONTHS.update({"jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7, "agu": 8, "ags": 8, "sep": 9,
                   "okt": 10, "nov": 11, "des": 12})
_EN_MONTHS = {m: i + 1 for i, m in enumerate(
    "january february march april may june july august september october november december".split())}
_MONTHS = {**_EN_MONTHS, **{"oct": 10, "dec": 12, "aug": 8}, **_ID_MONTHS}
_ID_WEEKDAYS = ["senin", "selasa", "rabu", "kamis", "jumat", "sabtu", "minggu"]


def words_to_int_id(s: str) -> int | None:
    """'tiga ratus lima puluh ribu' -> 350000"""
    s = s.lower().replace("seratus", "satu ratus").replace("seribu", "satu ribu").replace("sepuluh", "satu puluh")
    s = s.replace("sebelas", "satu belas").replace("sejuta", "satu juta").replace("setengah juta", "lima ratus ribu")
    total = group = unit = 0
    words = s.split()
    if not words:
        return None
    for w in words:
        if w in _ID_UNITS:
            unit = _ID_UNITS[w]
        elif w == "belas":
            group, unit = group + unit + 10, 0
        elif w == "puluh":
            group, unit = group + unit * 10, 0
        elif w == "ratus":
            group, unit = group + unit * 100, 0
        elif w in ("ribu", "juta"):
            total, group, unit = total + (group + unit) * _SUFFIX[w], 0, 0
        else:
            return None
    return total + group + unit


def words_to_int_en(s: str) -> int | None:
    total = group = 0
    s = s.lower().replace("-", " ").replace("half a million", "five hundred thousand")
    words = [w for w in s.split() if w != "and"]
    if not words:
        return None
    for w in words:
        if w in _EN_UNITS:
            group += _EN_UNITS[w]
        elif w == "a":
            group += 1
        elif w in _EN_TENS:
            group += _EN_TENS[w]
        elif w == "hundred":
            group *= 100
        elif w in ("thousand", "million"):
            total, group = total + group * _SUFFIX[w], 0
        else:
            return None
    return total + group


def _number(s: str, has_suffix: bool) -> float:
    """Decide what '.' and ',' mean from their position, not from a hard-coded locale."""
    if re.fullmatch(r"\d{1,3}([.,]\d{3})+", s) and not (has_suffix and s.count(".") + s.count(",") == 1):
        return float(re.sub(r"[.,]", "", s))
    if re.fullmatch(r"\d{1,3}(\.\d{3})+,\d{1,2}", s):
        return float(s.replace(".", "").replace(",", "."))
    if re.fullmatch(r"\d{1,3}(,\d{3})+\.\d{1,2}", s):
        return float(s.replace(",", ""))
    if re.fullmatch(r"\d+([.,]\d+)?", s):
        return float(s.replace(",", "."))
    raise ParseError(s)


def parse_amount_v2(text) -> int:
    if isinstance(text, (int, float)) and not isinstance(text, bool):
        return round(text)
    s = re.sub(r"\s+", " ", str(text).strip().lower())
    s = re.sub(r"^(rp|idr)\.?\s*", "", s)
    s = re.sub(r"\s*(rupiah|idr)$", "", s)
    s = re.sub(r",-$", "", s)
    m = re.fullmatch(r"([\d.,]+)\s*(k|thousand|m|million|rb|ribu|jt|juta)?", s)
    if m:
        try:
            return round(_number(m.group(1), bool(m.group(2))) * _SUFFIX.get(m.group(2) or "", 1))
        except ParseError:
            pass
    for fn in (words_to_int_id, words_to_int_en):
        v = fn(s)
        if v is not None:
            return v
    raise ParseError(f"cannot read amount {text!r}. Send digits only, for example 350000")


def parse_date_v2(text, today: date = TODAY) -> date:
    s = re.sub(r"\s+", " ", str(text).strip().lower())
    s = re.sub(r"^(tanggal|tgl\.?|hari|on) ", "", s)
    rel = {"hari ini": 0, "besok": 1, "lusa": 2, "today": 0, "tomorrow": 1, "day after tomorrow": 2,
           "the day after tomorrow": 2}
    if s in rel:
        return today + timedelta(days=rel[s])
    m = re.fullmatch(r"(?:(\w+) (?:depan|minggu depan)|next (\w+))", s)
    if m:
        w = m.group(1) or m.group(2)
        for names in (_ID_WEEKDAYS, _EN_WEEKDAYS):
            if w in names:
                return _next_weekday(names.index(w), today)
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s)
    try:
        if m:
            return date(*map(int, m.groups()))
        m = re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", s)
        if m:  # Indonesian offices write day first
            d, mo, y = map(int, m.groups())
            return date(y, mo, d) if mo <= 12 else date(y, d, mo)
        s2 = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", s).replace(",", "")
        s2 = re.sub(r"^(%s) " % "|".join(_ID_WEEKDAYS + _EN_WEEKDAYS), "", s2)
        m = re.fullmatch(r"(\d{1,2}) ([a-z]+)(?: (\d{4}))?", s2)
        if m and m.group(2) in _MONTHS:
            return date(int(m.group(3) or today.year), _MONTHS[m.group(2)], int(m.group(1)))
        m = re.fullmatch(r"([a-z]+) (\d{1,2})(?: (\d{4}))?", s2)
        if m and m.group(1) in _MONTHS:
            return date(int(m.group(3) or today.year), _MONTHS[m.group(1)], int(m.group(2)))
    except ValueError:
        pass
    raise ParseError(f"cannot read date {text!r}. Send YYYY-MM-DD")


def parse_time_v2(text) -> str:
    s = re.sub(r"\s+", " ", str(text).strip().lower())
    s = re.sub(r"^(jam|pukul|pkl\.?|at) ", "", s)
    s = re.sub(r" (wib|wita|wit)$", "", s)
    half = re.fullmatch(r"setengah (\w+)(?: (pagi|siang|sore|malam))?", s)
    names = {**_ID_UNITS, "sepuluh": 10, "sebelas": 11, "dua belas": 12}
    if half and (half.group(1) in names or half.group(1).isdigit()):
        h = names.get(half.group(1)) or int(half.group(1))
        h, mi, part = h - 1, 30, half.group(2)
    else:
        m = re.fullmatch(r"(\d{1,2}|dua belas|[a-z]+)(?:[:.](\d{2}))?(?: (pagi|siang|sore|malam))?", s)
        if not m or not (m.group(1).isdigit() or m.group(1) in names) or not (m.group(2) or m.group(3)):
            try:
                return parse_time_v1(text)
            except ParseError:
                raise ParseError(f"cannot read time {text!r}. Send HH:MM, 24-hour") from None
        h = int(m.group(1)) if m.group(1).isdigit() else names[m.group(1)]
        mi, part = int(m.group(2) or 0), m.group(3)
    if part in ("siang", "sore", "malam") and h < 11:
        h += 12
    if h > 23 or mi > 59:
        raise ParseError(f"cannot read time {text!r}. Send HH:MM, 24-hour")
    return f"{h:02d}:{mi:02d}"


PARSERS = {
    "v1": (parse_amount_v1, parse_date_v1, parse_time_v1),
    "v2": (parse_amount_v2, parse_date_v2, parse_time_v2),
}
