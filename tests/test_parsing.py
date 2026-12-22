from datetime import date

import pytest

from agent.parsing import (ParseError, parse_amount_v1, parse_amount_v2, parse_date_v1, parse_date_v2, parse_time_v1,
                           parse_time_v2)


@pytest.mark.parametrize("s,want", [("350,000", 350000), ("Rp350,000", 350000), ("350k", 350000), ("4.5 million", 4500000),
                                    (350000, 350000), ("350000", 350000), ("75 million", 75000000)])
def test_english_amounts_work_in_both(s, want):
    assert parse_amount_v1(s) == want
    assert parse_amount_v2(s) == want


@pytest.mark.parametrize("s,want", [
    ("Rp350.000", 350000), ("350rb", 350000), ("350 ribu", 350000), ("4,5 juta", 4500000), ("1,5jt", 1500000),
    ("Rp18.500.000", 18500000), ("tiga ratus lima puluh ribu", 350000), ("tiga ratus lima puluh ribu rupiah", 350000),
    ("setengah juta", 500000), ("seratus ribu", 100000), ("dua belas juta", 12000000), ("sebelas ribu", 11000),
    ("dua juta lima ratus ribu", 2500000), ("Rp 1.250.000,-", 1250000), ("Rp1.000,50", 1000),
    ("three hundred fifty thousand", 350000), ("half a million", 500000), ("two hundred thousand", 200000)])
def test_v2_reads_indonesian_and_written_amounts(s, want):
    assert parse_amount_v2(s) == want


def test_v1_misreads_the_indonesian_thousands_dot_without_an_error():
    assert parse_amount_v1("Rp350.000") == 350  # this is the silent failure the benchmark looks for


@pytest.mark.parametrize("s", ["350rb", "4,5 juta", "tiga ratus lima puluh ribu", "Rp18.500.000"])
def test_v1_rejects_other_indonesian_amounts(s):
    with pytest.raises(ParseError):
        parse_amount_v1(s)


@pytest.mark.parametrize("s", ["", "banyak", "Rp", "12.34.56"])
def test_v2_still_rejects_nonsense(s):
    with pytest.raises(ParseError):
        parse_amount_v2(s)


@pytest.mark.parametrize("s,want", [("2027-01-12", date(2027, 1, 12)), ("January 12, 2027", date(2027, 1, 12)),
                                    ("next Monday", date(2027, 1, 11)), ("tomorrow", date(2027, 1, 6)),
                                    ("the day after tomorrow", date(2027, 1, 7)), ("12 January 2027", date(2027, 1, 12)),
                                    ("Saturday, January 9, 2027", date(2027, 1, 9))])
def test_english_dates_work_in_both(s, want):
    assert parse_date_v1(s) == want
    assert parse_date_v2(s) == want


@pytest.mark.parametrize("s,want", [("12/01/2027", date(2027, 1, 12)), ("Senin depan", date(2027, 1, 11)),
                                    ("lusa", date(2027, 1, 7)), ("besok", date(2027, 1, 6)),
                                    ("Rabu 13 Januari", date(2027, 1, 13)), ("Sabtu, 9 Januari 2027", date(2027, 1, 9)),
                                    ("tanggal 5 Maret 2027", date(2027, 3, 5)), ("5-3-2027", date(2027, 3, 5))])
def test_v2_reads_indonesian_dates(s, want):
    assert parse_date_v2(s) == want


def test_v1_swaps_day_and_month_without_an_error():
    assert parse_date_v1("12/01/2027") == date(2027, 12, 1)


@pytest.mark.parametrize("s", ["Senin depan", "lusa", "13 Januari 2027", "13/01/2027", "2027-02-30"])
def test_v1_rejects_these_dates(s):
    with pytest.raises(ParseError):
        parse_date_v1(s)


@pytest.mark.parametrize("s,want", [("2 PM", "14:00"), ("14:00", "14:00"), ("9:30 AM", "09:30"), ("12 am", "00:00"),
                                    ("1 p.m.", "13:00")])
def test_english_times_work_in_both(s, want):
    assert parse_time_v1(s) == want
    assert parse_time_v2(s) == want


@pytest.mark.parametrize("s,want", [("jam 2 siang", "14:00"), ("10.30", "10:30"), ("jam 9 pagi", "09:00"),
                                    ("setengah dua siang", "13:30"), ("jam 7 malam", "19:00"), ("pukul 13.00 WIB", "13:00"),
                                    ("12 siang", "12:00"), ("jam 11 siang", "11:00")])
def test_v2_reads_indonesian_times(s, want):
    assert parse_time_v2(s) == want


@pytest.mark.parametrize("s", ["jam 2 siang", "10.30", "25:00", "14"])
def test_v1_rejects_these_times(s):
    with pytest.raises(ParseError):
        parse_time_v1(s)
