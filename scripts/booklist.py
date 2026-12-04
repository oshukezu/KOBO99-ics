"""從公開整理的書單取得書名，不需要讀取 Kobo 網頁。"""
from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Iterable
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen

from models import SaleEvent, clean_title, sale_week_dates
from scraper import week_url

# 由 Kobo 官方電子報整理，每週四約 10:20（台北時間）更新。
DIGEST_URL = "https://raw.githubusercontent.com/zapion/kobo99-digest/main/data/weekly-dd99-{year}-w{week}.json"
# kobo99.com 公開的訂閱行事曆，只有當週。
CALENDAR_URL = "https://kobo99.com/calendar.ics"


def _fetch(url: str) -> str:
    request = Request(url, headers={"User-Agent": "Kobo99Calendar/1.0"})
    with urlopen(request, timeout=25) as response:
        return response.read().decode("utf-8")


def _from_digest(year: int, week: int) -> list[tuple[str, str, str]]:
    data = json.loads(_fetch(DIGEST_URL.format(year=year, week=week)))
    return [(book["sale_date"], book["title"], book["kobo_url"]) for book in data["books"]]


def _from_calendar(year: int, week: int) -> list[tuple[str, str, str]]:
    text = re.sub(r"\r?\n[ \t]", "", _fetch(CALENDAR_URL))
    books = []
    for block in text.split("BEGIN:VEVENT")[1:]:
        fields = dict(re.findall(r"^([A-Z]+)[^:\r\n]*:(.*?)\r?$", block, re.MULTILINE))
        day = datetime.strptime(fields["DTSTART"], "%Y%m%d").date().isoformat()
        title = re.sub(r"\\(.)", r"\1", fields["SUMMARY"])
        link = fields["URL"]
        books.append((day, title, parse_qs(urlparse(link).query).get("murl", [link])[0]))
    return books


def fetch_week(year: int, week: int) -> list[SaleEvent]:
    """整週 7 天都有書才採用，否則換下一個來源。"""
    dates = sale_week_dates(year, week)
    for source in (_from_digest, _from_calendar):
        try:
            books = source(year, week)
        except HTTPError as exc:
            print(f"Book list {source.__name__} {year}-w{week}: HTTP {exc.code}")
            continue
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print(f"Book list {source.__name__} {year}-w{week} failed: {exc!r}")
            continue
        events = [
            SaleEvent(date=day, title=clean_title(" ".join(title.split())), book_url=link, source_url=week_url(year, week))
            for day, title, link in books
            if day in dates and title and link.startswith("https://www.kobo.com/")
        ]
        if {event.date for event in events} == dates:
            print(f"Book list {source.__name__} {year}-w{week}: {len(events)} event(s)")
            return events
    return []


def fetch_missing_weeks(targets: Iterable[tuple[int, int]], existing_urls: set[str]) -> list[SaleEvent]:
    return [
        event
        for year, week in targets
        if week_url(year, week) not in existing_urls
        for event in fetch_week(year, week)
    ]
