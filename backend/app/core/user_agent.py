"""Грубый разбор User-Agent для статистики: устройство, браузер, ОС, бот.

Своя пара регулярок вместо библиотеки: для отчёта хватает крупных семейств, а
порядок проверок важен (Edge и Opera притворяются Chrome, Chrome — Safari).
"""

import re
from dataclasses import dataclass

BOT = re.compile(
    r"(?<!cu)bot\b|bot/|crawl|spider|slurp|headless|lighthouse|preview|facebookexternalhit|"
    r"curl/|wget/|python-|httpx|aiohttp|axios/|go-http|java/|okhttp|libwww|monitor|"
    r"pingdom|uptime|scrapy|phantomjs|selenium|puppeteer|playwright",
    re.IGNORECASE,
)
BROWSERS = (
    ("Edge", re.compile(r"Edg(e|A|iOS)?/")),
    ("Opera", re.compile(r"OPR/|Opera")),
    ("Samsung", re.compile(r"SamsungBrowser/")),
    ("Yandex", re.compile(r"YaBrowser/")),
    ("Firefox", re.compile(r"Firefox/|FxiOS/")),
    ("Chrome", re.compile(r"Chrome/|CriOS/|Chromium/")),
    ("Safari", re.compile(r"Safari/")),
)
SYSTEMS = (
    ("Windows Phone", re.compile(r"Windows Phone")),
    ("Windows", re.compile(r"Windows")),
    ("iOS", re.compile(r"iPhone|iPad|iPod")),
    ("Android", re.compile(r"Android")),
    ("ChromeOS", re.compile(r"CrOS")),
    ("macOS", re.compile(r"Mac OS X|Macintosh")),
    ("Linux", re.compile(r"Linux")),
)
TABLET = re.compile(r"iPad|Tablet|Kindle|Silk/|Android(?!.*Mobile)")
MOBILE = re.compile(r"Mobi|iPhone|iPod|Android|Windows Phone")


@dataclass(frozen=True)
class Agent:
    device: str  # mobile / tablet / desktop
    browser: str
    os: str
    is_bot: bool


def parse_user_agent(value: str | None) -> Agent:
    ua = (value or "")[:512]
    if not ua.strip() or BOT.search(ua):
        return Agent("desktop", "Other", "Other", True)
    browser = next((name for name, pattern in BROWSERS if pattern.search(ua)), "Other")
    os = next((name for name, pattern in SYSTEMS if pattern.search(ua)), "Other")
    if TABLET.search(ua):
        device = "tablet"
    elif MOBILE.search(ua):
        device = "mobile"
    else:
        device = "desktop"
    return Agent(device, browser, os, False)
