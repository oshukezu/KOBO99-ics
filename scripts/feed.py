from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import datetime
from urllib.request import Request, urlopen

from models import SaleEvent, merge_events, sale_week_dates
from scraper import pending_sale_week, week_url

FEED_URL = "https://www.kobo.com/zh/blog/rss.xml"
LINK_TITLE = "今日 99 元選書（書名待補，點開看連結）"


def fetch_feed_links() -> set[str]:
    request = Request(FEED_URL, headers={"User-Agent": "Kobo99Calendar/1.0"})
    with urlopen(request, timeout=25) as response:
        root = ET.fromstring(response.read())
    return {(link.text or "").strip() for link in root.findall(".//item/link")}


def apply_feed_fallback(events: list[SaleEvent], now: datetime) -> list[SaleEvent]:
    """文章已公布但抓不到內容時，替當週還沒有書的日子放上書單連結。"""
    pending = pending_sale_week(now)
    if pending is None:
        return events
    url = week_url(*pending)
    if any(event.source_url == url and not event.placeholder and not event.provisional for event in events):
        return events
    try:
        published = url in fetch_feed_links()
    except (OSError, ET.ParseError) as exc:
        print(f"RSS fetch failed, keeping previous events: {exc}")
        return events
    if not published:
        print(f"RSS does not list {url} yet")
        return events

    kept = [event for event in events if not (event.placeholder and event.source_url == url)]
    taken = {event.date for event in kept}
    links = [
        SaleEvent(date=day, title=LINK_TITLE, book_url=url, source_url=url, provisional=True)
        for day in sale_week_dates(*pending)
        if day not in taken
    ]
    print(f"RSS fallback: added {len(links)} link event(s) for {url}")
    return merge_events([*kept, *links])
