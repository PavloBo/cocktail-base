"""Названия значений закрытых справочников (бокалы, методы) на всех языках.

Справочники короткие и меняются вместе с кодом, поэтому живут здесь, а не в БД.
Тест проверяет, что у каждого значения есть все переводы.
"""

from app.core.constants import GLASSES, METHODS

Names = dict[str, str]


def tr(ru: str, uk: str, en: str) -> Names:
    return {"ru": ru, "uk": uk, "en": en}


GLASS_NAMES: dict[str, Names] = {
    "rocks": tr("Рокс", "Рокс", "Rocks glass"),
    "highball": tr("Хайбол", "Хайбол", "Highball glass"),
    "collins": tr("Коллинз", "Коллінз", "Collins glass"),
    "coupe": tr("Шампанское блюдце (купе)", "Келих-купе", "Coupe glass"),
    "martini": tr("Бокал для мартини", "Келих для мартіні", "Martini glass"),
    "margarita": tr("Бокал для маргариты", "Келих для маргарити", "Margarita glass"),
    "hurricane": tr("Харрикейн", "Гарікейн", "Hurricane glass"),
    "wine": tr("Винный бокал", "Винний келих", "Wine glass"),
    "flute": tr("Флюте", "Флюте", "Champagne flute"),
    "shot": tr("Шот", "Шот", "Shot glass"),
    "mug": tr("Кружка", "Кухоль", "Mug"),
    "copper-mug": tr("Медная кружка", "Мідний кухоль", "Copper mug"),
    "tiki": tr("Тики-бокал", "Тікі-келих", "Tiki mug"),
    "pint": tr("Пинта", "Пінта", "Pint glass"),
    "other": tr("Другой", "Інший", "Other"),
}

METHOD_NAMES: dict[str, Names] = {
    "build": tr("В бокале", "У келиху", "Build"),
    "shake": tr("В шейкере", "У шейкері", "Shake"),
    "stir": tr("Смешивание в стакане", "Змішування у склянці", "Stir"),
    "muddle": tr("Мадлинг", "Мадлінг", "Muddle"),
    "blend": tr("В блендере", "У блендері", "Blend"),
    "layer": tr("Слоями", "Шарами", "Layer"),
}

assert set(GLASS_NAMES) == set(GLASSES)
assert set(METHOD_NAMES) == set(METHODS)
