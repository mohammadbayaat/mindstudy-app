from datetime import date, timedelta

from services import jalali


def test_known_reference_dates():
    assert jalali.gregorian_to_jalali(date(2024, 3, 20)) == (1403, 1, 1)
    assert jalali.gregorian_to_jalali(date(2025, 3, 21)) == (1404, 1, 1)
    assert jalali.gregorian_to_jalali(date(2026, 3, 21)) == (1405, 1, 1)
    assert jalali.gregorian_to_jalali(date(1979, 2, 11)) == (1357, 11, 22)


def test_roundtrip_over_many_days():
    current = date(2000, 1, 1)
    end = date(2030, 1, 1)
    checked = 0
    while current < end:
        jy, jm, jd = jalali.gregorian_to_jalali(current)
        assert jalali.jalali_to_gregorian(jy, jm, jd) == current
        current += timedelta(days=17)
        checked += 1
    assert checked > 600


def test_month_lengths_and_validation():
    assert jalali.month_length(1405, 1) == 31
    assert jalali.month_length(1405, 8) == 30
    assert jalali.month_length(1403, 12) == 30
    assert jalali.month_length(1404, 12) == 29
    assert jalali.month_length(1405, 12) == 29
    for invalid in ((1405, 13, 1), (1405, 8, 31), (1404, 12, 30)):
        try:
            jalali.jalali_to_gregorian(*invalid)
        except ValueError:
            continue
        raise AssertionError(f"تاریخ نامعتبر پذیرفته شد: {invalid}")


def test_format_and_parse():
    sample = date(2026, 12, 5)
    assert jalali.format_jalali(sample) == "۱۴۰۵/۰۹/۱۴"
    assert jalali.format_jalali(sample, "long") == "۱۴ آذر ۱۴۰۵"
    assert "آذر" in jalali.format_jalali(sample, "with_weekday")
    assert jalali.parse_jalali("۱۴۰۵/۰۹/۱۴") == sample
    assert jalali.parse_jalali("1405-9-14") == sample
    try:
        jalali.parse_jalali("هیچ")
    except ValueError:
        pass
    else:
        raise AssertionError("ورودی نامعتبر باید خطا بدهد")


def test_planner_accepts_jalali_date_and_shows_jalali(auth_client):
    target = date.today() + timedelta(days=10)
    jy, jm, jd = jalali.gregorian_to_jalali(target)
    response = auth_client.post(
        "/planner/create",
        data={
            "title": "برنامه شمسی",
            "document_id": "",
            "daily_minutes": "45",
            "j_year": str(jy),
            "j_month": str(jm),
            "j_day": str(jd),
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/planner?created=1"

    page = auth_client.get("/planner")
    assert page.status_code == 200
    assert "برنامه شمسی" in page.text
    assert f"{jalali.to_fa_digits(jd)} {jalali.MONTHS[jm - 1]}" in page.text
    assert 'name="j_year"' in page.text and 'name="j_month"' in page.text
    assert target.strftime("%Y/%m/%d") not in page.text


def test_planner_rejects_past_jalali_date(auth_client):
    past = date.today() - timedelta(days=2)
    jy, jm, jd = jalali.gregorian_to_jalali(past)
    response = auth_client.post(
        "/planner/create",
        data={
            "title": "گذشته شمسی",
            "document_id": "",
            "daily_minutes": "30",
            "j_year": str(jy),
            "j_month": str(jm),
            "j_day": str(jd),
        },
        follow_redirects=False,
    )
    assert response.headers["location"] == "/planner?error=past"


def test_planner_accepts_jalali_text_date(auth_client):
    target = date.today() + timedelta(days=4)
    jy, jm, jd = jalali.gregorian_to_jalali(target)
    response = auth_client.post(
        "/planner/create",
        data={
            "title": "متن شمسی",
            "document_id": "",
            "daily_minutes": "30",
            "exam_date": f"{jy}/{jm}/{jd}",
        },
        follow_redirects=False,
    )
    assert response.headers["location"] == "/planner?created=1"
