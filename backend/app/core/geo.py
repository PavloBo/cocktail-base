"""Страна по IP через офлайн-базу DB-IP Lite (формат MMDB, лицензия CC BY 4.0).

База не входит в репозиторий: её скачивают отдельно (https://db-ip.com/db/lite.php,
«IP to Country Lite», MMDB) и указывают путь в `GEOIP_DB_PATH`. Без базы страна
просто не определяется. IP передаётся только сюда и нигде не сохраняется.
"""

import ipaddress
import logging
from pathlib import Path
from typing import Any, Protocol

logger = logging.getLogger(__name__)


class CountryLookup(Protocol):
    def country(self, ip: str) -> str | None: ...


class NoCountry:
    def country(self, ip: str) -> str | None:
        return None


class MmdbCountry:
    def __init__(self, path: Path) -> None:
        import maxminddb

        self._reader: Any = maxminddb.open_database(str(path))

    def country(self, ip: str) -> str | None:
        try:
            address = ipaddress.ip_address(ip)
        except ValueError:
            return None
        if not address.is_global:
            return None
        try:
            record = self._reader.get(str(address))
        except ValueError:
            return None
        code = (
            (record or {}).get("country", {}).get("iso_code") if isinstance(record, dict) else None
        )
        return code.upper() if isinstance(code, str) and len(code) == 2 else None


def open_country_lookup(path: str) -> CountryLookup:
    if not path:
        return NoCountry()
    try:
        return MmdbCountry(Path(path))
    except Exception:  # нет файла, битый файл, нет библиотеки — статистика без стран
        logger.warning("GeoIP database %s could not be opened; countries are disabled", path)
        return NoCountry()
