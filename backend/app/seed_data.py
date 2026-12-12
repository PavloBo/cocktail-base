"""Стартовые данные для разработки: ~10 коктейлей и ~30 ингредиентов на RU/UK/EN.

Тексты переводов — данные приложения, поэтому они на трёх языках, а не только
на английском. Полная база придёт из импорта TheCocktailDB (этап 3).
"""

from dataclasses import dataclass, field
from decimal import Decimal

Names = dict[str, str]  # {"ru": ..., "uk": ..., "en": ...}
Steps = dict[str, list[str]]


def tr(ru: str, uk: str, en: str) -> Names:
    return {"ru": ru, "uk": uk, "en": en}


@dataclass(frozen=True)
class CategorySeed:
    slug: str
    sort_order: int
    names: Names


@dataclass(frozen=True)
class IngredientSeed:
    slug: str
    category: str
    names: Names
    is_alcoholic: bool = False
    abv: Decimal | None = None
    is_basic: bool = False


@dataclass(frozen=True)
class TagSeed:
    slug: str
    kind: str
    names: Names


@dataclass(frozen=True)
class LineSeed:
    """Строка рецепта: ингредиент, количество, единица."""

    ingredient: str
    amount: Decimal | None = None
    unit: str | None = None
    amount_text: str | None = None
    is_optional: bool = False


@dataclass(frozen=True)
class CocktailSeed:
    slug: str
    names: Names
    descriptions: Names
    steps: Steps
    lines: list[LineSeed]
    glass: str
    method: str
    difficulty: int
    abv_estimate: Decimal
    popularity: int
    tags: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class SubstitutionSeed:
    ingredient: str
    substitute: str
    notes: Names


def ml(ingredient: str, amount: str) -> LineSeed:
    return LineSeed(ingredient, Decimal(amount), "ml")


ICE = LineSeed("ice")

CATEGORIES = [
    CategorySeed("spirits", 10, tr("Крепкий алкоголь", "Міцний алкоголь", "Spirits")),
    CategorySeed(
        "liqueurs", 20, tr("Ликёры и вермуты", "Лікери та вермути", "Liqueurs & vermouths")
    ),
    CategorySeed("bitters", 30, tr("Биттеры", "Біттери", "Bitters")),
    CategorySeed("mixers", 40, tr("Газированные напитки", "Газовані напої", "Sodas & mixers")),
    CategorySeed("juices", 50, tr("Соки", "Соки", "Juices")),
    CategorySeed("syrups", 60, tr("Сиропы", "Сиропи", "Syrups")),
    CategorySeed("garnish", 70, tr("Фрукты и зелень", "Фрукти та зелень", "Fruit & herbs")),
    CategorySeed("basics", 80, tr("Базовое", "Базове", "Basics")),
]


def spirit(slug: str, category: str, names: Names, abv: str) -> IngredientSeed:
    return IngredientSeed(slug, category, names, is_alcoholic=True, abv=Decimal(abv))


def basic(slug: str, names: Names) -> IngredientSeed:
    return IngredientSeed(slug, "basics", names, is_basic=True)


INGREDIENTS = [
    spirit("white-rum", "spirits", tr("Белый ром", "Білий ром", "White rum"), "40"),
    spirit(
        "tequila-blanco", "spirits", tr("Текила бланко", "Текіла бланко", "Tequila blanco"), "40"
    ),
    spirit("gin", "spirits", tr("Джин", "Джин", "Gin"), "40"),
    spirit("vodka", "spirits", tr("Водка", "Горілка", "Vodka"), "40"),
    spirit("bourbon", "spirits", tr("Бурбон", "Бурбон", "Bourbon"), "40"),
    spirit("campari", "liqueurs", tr("Кампари", "Кампарі", "Campari"), "25"),
    spirit(
        "sweet-vermouth",
        "liqueurs",
        tr("Красный вермут", "Червоний вермут", "Sweet vermouth"),
        "16",
    ),
    spirit("triple-sec", "liqueurs", tr("Трипл-сек", "Трипл-сек", "Triple sec"), "40"),
    spirit(
        "angostura-bitters", "bitters", tr("Ангостура", "Ангостура", "Angostura bitters"), "44.7"
    ),
    IngredientSeed("soda-water", "mixers", tr("Содовая", "Содова", "Soda water")),
    IngredientSeed("tonic-water", "mixers", tr("Тоник", "Тонік", "Tonic water")),
    IngredientSeed("ginger-beer", "mixers", tr("Имбирное пиво", "Імбирне пиво", "Ginger beer")),
    IngredientSeed("ginger-ale", "mixers", tr("Имбирный эль", "Імбирний ель", "Ginger ale")),
    IngredientSeed("cola", "mixers", tr("Кола", "Кола", "Cola")),
    IngredientSeed("lemonade", "mixers", tr("Лимонад", "Лимонад", "Lemonade")),
    IngredientSeed("iced-tea", "mixers", tr("Холодный чай", "Холодний чай", "Iced tea")),
    IngredientSeed("lime-juice", "juices", tr("Сок лайма", "Сік лайма", "Lime juice")),
    IngredientSeed("lemon-juice", "juices", tr("Лимонный сок", "Лимонний сік", "Lemon juice")),
    IngredientSeed(
        "orange-juice", "juices", tr("Апельсиновый сок", "Апельсиновий сік", "Orange juice")
    ),
    IngredientSeed(
        "simple-syrup", "syrups", tr("Сахарный сироп", "Цукровий сироп", "Simple syrup")
    ),
    IngredientSeed("grenadine", "syrups", tr("Гренадин", "Гренадин", "Grenadine")),
    IngredientSeed("mint", "garnish", tr("Мята", "М'ята", "Mint")),
    IngredientSeed("lime", "garnish", tr("Лайм", "Лайм", "Lime")),
    IngredientSeed("lemon", "garnish", tr("Лимон", "Лимон", "Lemon")),
    IngredientSeed("orange", "garnish", tr("Апельсин", "Апельсин", "Orange")),
    IngredientSeed(
        "maraschino-cherry",
        "garnish",
        tr("Коктейльная вишня", "Коктейльна вишня", "Maraschino cherry"),
    ),
    basic("ice", tr("Лёд", "Лід", "Ice")),
    basic("water", tr("Вода", "Вода", "Water")),
    basic("sugar", tr("Сахар", "Цукор", "Sugar")),
    basic("salt", tr("Соль", "Сіль", "Salt")),
]

TAGS = [
    TagSeed("sour", "flavor", tr("Кислый", "Кислий", "Sour")),
    TagSeed("sweet", "flavor", tr("Сладкий", "Солодкий", "Sweet")),
    TagSeed("bitter", "flavor", tr("Горький", "Гіркий", "Bitter")),
    TagSeed("refreshing", "flavor", tr("Освежающий", "Освіжаючий", "Refreshing")),
    TagSeed("strong", "flavor", tr("Крепкий", "Міцний", "Strong")),
    TagSeed("classic", "style", tr("Классика", "Класика", "Classic")),
    TagSeed("summer", "occasion", tr("Лето", "Літо", "Summer")),
    TagSeed("party", "occasion", tr("Вечеринка", "Вечірка", "Party")),
]

COCKTAILS = [
    CocktailSeed(
        slug="mojito",
        names=tr("Мохито", "Мохіто", "Mojito"),
        descriptions=tr(
            "Кубинский хайбол с белым ромом, лаймом и мятой — один из самых освежающих "
            "классических коктейлей.",
            "Кубинський хайбол з білим ромом, лаймом і м'ятою — один із найсвіжіших "
            "класичних коктейлів.",
            "A Cuban highball with white rum, lime and mint — one of the most refreshing "
            "classic cocktails.",
        ),
        steps={
            "ru": [
                "Слегка разомните мяту с сахарным сиропом и соком лайма в хайболе.",
                "Добавьте ром и наполните бокал льдом.",
                "Долейте содовую и аккуратно перемешайте.",
            ],
            "uk": [
                "Злегка розімніть м'яту з цукровим сиропом і соком лайма в хайболі.",
                "Додайте ром і наповніть келих льодом.",
                "Долийте содову та обережно перемішайте.",
            ],
            "en": [
                "Gently muddle the mint with simple syrup and lime juice in a highball glass.",
                "Add the rum and fill the glass with ice.",
                "Top up with soda water and stir gently.",
            ],
        },
        lines=[
            ml("white-rum", "50"),
            ml("lime-juice", "25"),
            ml("simple-syrup", "20"),
            LineSeed("mint", Decimal("8"), "leaf"),
            LineSeed("soda-water", None, "top"),
            ICE,
        ],
        glass="highball",
        method="muddle",
        difficulty=2,
        abv_estimate=Decimal("12"),
        popularity=100,
        tags=["refreshing", "sour", "summer", "classic"],
    ),
    CocktailSeed(
        slug="daiquiri",
        names=tr("Дайкири", "Дайкірі", "Daiquiri"),
        descriptions=tr(
            "Простой и точный баланс рома, лайма и сахара.",
            "Простий і точний баланс рому, лайма та цукру.",
            "A simple, precise balance of rum, lime and sugar.",
        ),
        steps={
            "ru": [
                "Налейте все ингредиенты в шейкер со льдом.",
                "Энергично взбейте 10–15 секунд.",
                "Процедите в охлаждённый бокал-купе.",
            ],
            "uk": [
                "Налийте всі інгредієнти в шейкер з льодом.",
                "Енергійно струсіть 10–15 секунд.",
                "Процідіть в охолоджений келих-купе.",
            ],
            "en": [
                "Add all ingredients to a shaker with ice.",
                "Shake hard for 10–15 seconds.",
                "Strain into a chilled coupe.",
            ],
        },
        lines=[ml("white-rum", "60"), ml("lime-juice", "25"), ml("simple-syrup", "15"), ICE],
        glass="coupe",
        method="shake",
        difficulty=1,
        abv_estimate=Decimal("20"),
        popularity=70,
        tags=["sour", "classic"],
    ),
    CocktailSeed(
        slug="margarita",
        names=tr("Маргарита", "Маргарита", "Margarita"),
        descriptions=tr(
            "Мексиканская классика: текила, апельсиновый ликёр и лайм, часто с солёным "
            "краем бокала.",
            "Мексиканська класика: текіла, апельсиновий лікер і лайм, часто із солоним "
            "краєм келиха.",
            "A Mexican classic: tequila, orange liqueur and lime, often with a salted rim.",
        ),
        steps={
            "ru": [
                "По желанию сделайте солёный край бокала.",
                "Взбейте текилу, трипл-сек и сок лайма в шейкере со льдом.",
                "Процедите в охлаждённый бокал.",
            ],
            "uk": [
                "За бажанням зробіть солоний край келиха.",
                "Струсіть текілу, трипл-сек і сік лайма в шейкері з льодом.",
                "Процідіть в охолоджений келих.",
            ],
            "en": [
                "Optionally rim the glass with salt.",
                "Shake the tequila, triple sec and lime juice with ice.",
                "Strain into a chilled glass.",
            ],
        },
        lines=[
            ml("tequila-blanco", "50"),
            ml("triple-sec", "20"),
            ml("lime-juice", "25"),
            LineSeed("salt", None, None, "for the rim", is_optional=True),
            ICE,
        ],
        glass="margarita",
        method="shake",
        difficulty=2,
        abv_estimate=Decimal("22"),
        popularity=90,
        tags=["sour", "party", "classic"],
    ),
    CocktailSeed(
        slug="negroni",
        names=tr("Негрони", "Негроні", "Negroni"),
        descriptions=tr(
            "Итальянский аперитив в равных долях: джин, Кампари и красный вермут.",
            "Італійський аперитив у рівних частках: джин, Кампарі та червоний вермут.",
            "An Italian aperitivo in equal parts: gin, Campari and sweet vermouth.",
        ),
        steps={
            "ru": [
                "Смешайте джин, Кампари и вермут в стакане для смешивания со льдом.",
                "Перемешивайте барной ложкой 20–30 секунд.",
                "Процедите в рокс со свежим льдом и украсьте апельсиновой цедрой.",
            ],
            "uk": [
                "Змішайте джин, Кампарі та вермут у склянці для змішування з льодом.",
                "Перемішуйте барною ложкою 20–30 секунд.",
                "Процідіть у рокс зі свіжим льодом і прикрасьте апельсиновою цедрою.",
            ],
            "en": [
                "Combine gin, Campari and vermouth in a mixing glass with ice.",
                "Stir for 20–30 seconds.",
                "Strain into a rocks glass over fresh ice and garnish with orange peel.",
            ],
        },
        lines=[
            ml("gin", "30"),
            ml("campari", "30"),
            ml("sweet-vermouth", "30"),
            LineSeed("orange", Decimal("1"), "peel"),
            ICE,
        ],
        glass="rocks",
        method="stir",
        difficulty=1,
        abv_estimate=Decimal("24"),
        popularity=80,
        tags=["bitter", "strong", "classic"],
    ),
    CocktailSeed(
        slug="old-fashioned",
        names=tr("Олд фэшн", "Олд фешн", "Old Fashioned"),
        descriptions=tr(
            "Один из старейших коктейлей: бурбон, немного сахара и биттер.",
            "Один із найстаріших коктейлів: бурбон, трохи цукру та біттер.",
            "One of the oldest cocktails: bourbon, a little sugar and bitters.",
        ),
        steps={
            "ru": [
                "Смешайте сироп и биттер в роксе.",
                "Добавьте бурбон и крупный лёд, перемешайте 20–30 секунд.",
                "Выжмите над бокалом апельсиновую цедру и положите её в напиток.",
            ],
            "uk": [
                "Змішайте сироп і біттер у роксі.",
                "Додайте бурбон і великий лід, перемішуйте 20–30 секунд.",
                "Вичавіть над келихом апельсинову цедру й покладіть її в напій.",
            ],
            "en": [
                "Combine syrup and bitters in a rocks glass.",
                "Add bourbon and a large ice cube, stir for 20–30 seconds.",
                "Express the orange peel over the drink and drop it in.",
            ],
        },
        lines=[
            ml("bourbon", "60"),
            ml("simple-syrup", "10"),
            LineSeed("angostura-bitters", Decimal("2"), "dash"),
            LineSeed("orange", Decimal("1"), "peel"),
            ICE,
        ],
        glass="rocks",
        method="stir",
        difficulty=2,
        abv_estimate=Decimal("32"),
        popularity=75,
        tags=["strong", "classic"],
    ),
    CocktailSeed(
        slug="moscow-mule",
        names=tr("Московский мул", "Московський мул", "Moscow Mule"),
        descriptions=tr(
            "Водка, лайм и острое имбирное пиво в медной кружке.",
            "Горілка, лайм і гостре імбирне пиво в мідному кухлі.",
            "Vodka, lime and spicy ginger beer served in a copper mug.",
        ),
        steps={
            "ru": [
                "Наполните кружку льдом.",
                "Добавьте водку и сок лайма, долейте имбирное пиво.",
                "Украсьте долькой лайма.",
            ],
            "uk": [
                "Наповніть кухоль льодом.",
                "Додайте горілку й сік лайма, долийте імбирне пиво.",
                "Прикрасьте часточкою лайма.",
            ],
            "en": [
                "Fill the mug with ice.",
                "Add vodka and lime juice, top with ginger beer.",
                "Garnish with a lime wedge.",
            ],
        },
        lines=[
            ml("vodka", "50"),
            ml("lime-juice", "15"),
            ml("ginger-beer", "120"),
            LineSeed("lime", Decimal("1"), "wedge"),
            ICE,
        ],
        glass="mug",
        method="build",
        difficulty=1,
        abv_estimate=Decimal("10"),
        popularity=65,
        tags=["refreshing", "party"],
    ),
    CocktailSeed(
        slug="gin-tonic",
        names=tr("Джин-тоник", "Джин-тонік", "Gin & Tonic"),
        descriptions=tr(
            "Самый простой хайбол: джин, тоник и лайм.",
            "Найпростіший хайбол: джин, тонік і лайм.",
            "The simplest highball: gin, tonic and lime.",
        ),
        steps={
            "ru": [
                "Наполните хайбол льдом.",
                "Налейте джин и долейте тоник.",
                "Украсьте долькой лайма.",
            ],
            "uk": [
                "Наповніть хайбол льодом.",
                "Налийте джин і долийте тонік.",
                "Прикрасьте часточкою лайма.",
            ],
            "en": [
                "Fill a highball glass with ice.",
                "Pour in the gin and top with tonic.",
                "Garnish with a lime wedge.",
            ],
        },
        lines=[
            ml("gin", "50"),
            ml("tonic-water", "150"),
            LineSeed("lime", Decimal("1"), "wedge"),
            ICE,
        ],
        glass="highball",
        method="build",
        difficulty=1,
        abv_estimate=Decimal("9"),
        popularity=85,
        tags=["refreshing", "bitter", "classic"],
    ),
    CocktailSeed(
        slug="virgin-mojito",
        names=tr("Безалкогольный мохито", "Безалкогольний мохіто", "Virgin Mojito"),
        descriptions=tr(
            "Мохито без рома: лайм, мята и содовая.",
            "Мохіто без рому: лайм, м'ята і содова.",
            "A mojito without the rum: lime, mint and soda.",
        ),
        steps={
            "ru": [
                "Слегка разомните мяту с сиропом и соком лайма в хайболе.",
                "Наполните бокал льдом.",
                "Долейте содовую и перемешайте.",
            ],
            "uk": [
                "Злегка розімніть м'яту із сиропом і соком лайма в хайболі.",
                "Наповніть келих льодом.",
                "Долийте содову та перемішайте.",
            ],
            "en": [
                "Gently muddle the mint with syrup and lime juice in a highball glass.",
                "Fill the glass with ice.",
                "Top with soda water and stir.",
            ],
        },
        lines=[
            ml("lime-juice", "25"),
            ml("simple-syrup", "20"),
            LineSeed("mint", Decimal("8"), "leaf"),
            LineSeed("soda-water", None, "top"),
            ICE,
        ],
        glass="highball",
        method="muddle",
        difficulty=1,
        abv_estimate=Decimal("0"),
        popularity=60,
        tags=["refreshing", "summer"],
    ),
    CocktailSeed(
        slug="shirley-temple",
        names=tr("Ширли Темпл", "Ширлі Темпл", "Shirley Temple"),
        descriptions=tr(
            "Сладкий безалкогольный хайбол с имбирным элем и гренадином.",
            "Солодкий безалкогольний хайбол з імбирним елем і гренадином.",
            "A sweet alcohol-free highball with ginger ale and grenadine.",
        ),
        steps={
            "ru": [
                "Наполните хайбол льдом и налейте имбирный эль.",
                "Добавьте гренадин — он опустится на дно.",
                "Украсьте коктейльной вишней.",
            ],
            "uk": [
                "Наповніть хайбол льодом і налийте імбирний ель.",
                "Додайте гренадин — він опуститься на дно.",
                "Прикрасьте коктейльною вишнею.",
            ],
            "en": [
                "Fill a highball glass with ice and pour in the ginger ale.",
                "Add the grenadine — it will sink to the bottom.",
                "Garnish with a maraschino cherry.",
            ],
        },
        lines=[
            ml("ginger-ale", "180"),
            ml("grenadine", "15"),
            LineSeed("maraschino-cherry", Decimal("1"), "piece"),
            ICE,
        ],
        glass="highball",
        method="build",
        difficulty=1,
        abv_estimate=Decimal("0"),
        popularity=50,
        tags=["sweet", "party"],
    ),
    CocktailSeed(
        slug="arnold-palmer",
        names=tr("Арнольд Палмер", "Арнольд Палмер", "Arnold Palmer"),
        descriptions=tr(
            "Половина холодного чая, половина лимонада.",
            "Половина холодного чаю, половина лимонаду.",
            "Half iced tea, half lemonade.",
        ),
        steps={
            "ru": [
                "Наполните хайбол льдом.",
                "Налейте холодный чай и лимонад в равных долях.",
                "Перемешайте и украсьте ломтиком лимона.",
            ],
            "uk": [
                "Наповніть хайбол льодом.",
                "Налийте холодний чай і лимонад у рівних частках.",
                "Перемішайте й прикрасьте скибочкою лимона.",
            ],
            "en": [
                "Fill a highball glass with ice.",
                "Pour in equal parts iced tea and lemonade.",
                "Stir and garnish with a lemon slice.",
            ],
        },
        lines=[
            ml("iced-tea", "120"),
            ml("lemonade", "120"),
            LineSeed("lemon", Decimal("1"), "slice"),
            ICE,
        ],
        glass="highball",
        method="build",
        difficulty=1,
        abv_estimate=Decimal("0"),
        popularity=40,
        tags=["refreshing", "summer"],
    ),
]

SUBSTITUTIONS = [
    SubstitutionSeed(
        "lime-juice",
        "lemon-juice",
        tr(
            "Чуть менее ароматно, но баланс сохранится.",
            "Трохи менш ароматно, але баланс збережеться.",
            "Slightly less aromatic, but keeps the balance.",
        ),
    ),
    SubstitutionSeed(
        "lemon-juice",
        "lime-juice",
        tr("Более терпкий вкус.", "Терпкіший смак.", "A sharper taste."),
    ),
    SubstitutionSeed(
        "simple-syrup",
        "sugar",
        tr(
            "Растворите сахар в воде 1:1.",
            "Розчиніть цукор у воді 1:1.",
            "Dissolve sugar in water 1:1.",
        ),
    ),
    SubstitutionSeed(
        "ginger-beer",
        "ginger-ale",
        tr("Мягче и слаще.", "М'якше й солодше.", "Milder and sweeter."),
    ),
    SubstitutionSeed(
        "ginger-ale",
        "ginger-beer",
        tr("Острее и менее сладко.", "Гостріше й менш солодко.", "Spicier and less sweet."),
    ),
]
