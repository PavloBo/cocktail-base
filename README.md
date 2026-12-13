# Drink — база коктейлей

Сайт с базой алкогольных и безалкогольных коктейлей: личный бар, подбор коктейлей по ингредиентам, описания коктейлей и ингредиентов. Языки: RU / UK / EN.

Спецификация (`SPEC.md`) и план реализации (`PLAN.md`) — локальные рабочие документы, в репозиторий не входят.

## Требования

- Python 3.12+
- Node.js 22+
- Docker Desktop (для PostgreSQL и MailHog)

## Первый запуск (Windows, PowerShell)

```powershell
Copy-Item .env.example .env
```

```powershell
docker compose up -d
```

Бэкенд:

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pip install -e . --no-deps
.venv\Scripts\alembic upgrade head
.venv\Scripts\python -m app.seed
.venv\Scripts\python -m app.importers.cocktaildb
.venv\Scripts\uvicorn app.main:create_app --factory --reload
```

`alembic upgrade head` создаёт схему БД, `python -m app.seed` загружает стартовые данные (10 коктейлей, 30 ингредиентов на RU/UK/EN). Сид можно запускать повторно: он обновляет записи, а не дублирует их.

`python -m app.importers.cocktaildb` загружает ~440 коктейлей и ~270 ингредиентов из TheCocktailDB (английский текст; переводы — позже). Первый запуск ходит в сеть около полутора минут и кеширует ответы в `backend/.cache/cocktaildb/`; дальше можно работать без сети с флагом `--offline`. Повторный запуск ничего не дублирует и не трогает уже загруженные записи. `--dry-run` показывает отчёт и откатывает изменения.

Порядок важен: сначала сид, потом импорт. Тогда импорт узнаёт коктейли и ингредиенты сида (например, «Light rum» = «Белый ром») и не создаёт дублей. Если запустить сид после импорта, он только добавит недостающие переводы.

Администратор назначается из консоли (пользователь должен уже зарегистрироваться): `cd backend; .venv\Scripts\python -m app.cli make-admin you@example.com`. Дальше роли меняются в админке (`/ru/admin`, ссылка «Админка» в меню видна только администраторам). Там же — правка контента на трёх языках, импорт и загрузка фото: фото сохраняются в `backend/media/` (не в git) и отдаются по `/media/<имя>`. Коктейль из TheCocktailDB, удалённый в админке, повторный импорт не возвращает (как и удалённые категории и теги). Одновременно идёт только один импорт (блокировка в PostgreSQL), и пока он идёт, контент в админке не правится.

Переводы контента на русский и украинский: импорт даёт только английский, черновики делает DeepL (нужен `DEEPL_API_KEY` в `.env`; бесплатного тарифа хватает примерно на один полный прогон обоих языков в месяц). Команды из `backend`:

- `.venv\Scripts\python -m app.cli translate --dry-run` — сколько записей и символов уйдёт, ничего не отправляя;
- `.venv\Scripts\python -m app.cli translate` — перевести недостающее у коктейлей и ингредиентов; по частям — `--locale ru`, `--entity cocktail`, `--limit 50` (записей на сущность и язык), `--max-characters 100000` (не отправлять больше). Код выхода 0 — готово или упёрлись в `--max-characters`, 1 — кончилась квота DeepL, ошибка или идёт импорт. Прогон можно прерывать и повторять: сохранённое не пропадает и заново не оплачивается;
- `.venv\Scripts\python -m app.cli translation-report` — доля переведённых и проверенных записей по языкам.

Переводятся только публичные записи без перевода на язык; существующие переводы не трогаются, в том числе сохранённые в админке во время прогона. Черновики коктейлей и ингредиентов помечаются «не проверено» — их правят и отмечают в админке, раздел «Переводы». У категорий и тегов такой отметки нет, поэтому их перевод сразу окончательный, и они переводятся только явно (`--entity category`, `--entity tag`); правятся в своих разделах админки. Пока перевода нет, сайт показывает английский текст с пометкой.

Статистика посещений — своя, без cookie и сторонних сервисов: раздел админки «Статистика» (`/ru/admin/analytics`), там же экспорт в CSV. IP не хранится, посетитель — обезличенный идентификатор на сутки, администраторы, боты и браузеры с «Do Not Track» / Global Privacy Control не учитываются; на сайте это описано в разделе «Конфиденциальность» страницы «О сайте». Раз в сутки (например, планировщиком Windows) запускайте из `backend`:

- `.venv\Scripts\python -m app.cli analytics-rollup` — свернуть прошедшие дни в дневные суммы, удалить подробные события старше 180 дней, пересчитать просмотры коктейлей за 30 дней (уникальные посетители по дням; по ним сортируются «Популярные»).

Без этой команды статистика всё равно видна (считается по подробным событиям), но они не чистятся, а «Популярные» не учитывают просмотры. Соли идентификатора посетителя удаляются и без неё — с наступлением новых суток. Время событий хранится с точностью до часа. Uvicorn по умолчанию пишет IP в access-log; в рабочем запуске добавьте `--no-access-log`. Страны появятся, если указать в `.env` путь `GEOIP_DB_PATH` к базе DB-IP Lite (см. `.env.example`).

API: http://localhost:8000/api/v1/health · документация: http://localhost:8000/docs

Postgres и MailHog слушают только `127.0.0.1` и из локальной сети недоступны.

### Зависимости Python

Точные версии зафиксированы в `backend/requirements.txt` (приложение) и `backend/requirements-dev.txt` (с инструментами разработки), они собраны pip-tools из `pyproject.toml`. После изменения зависимостей в `pyproject.toml`:

```powershell
cd backend; .venv\Scripts\pip-compile --strip-extras --no-emit-index-url -o requirements.txt pyproject.toml; .venv\Scripts\pip-compile --strip-extras --no-emit-index-url --extra dev -o requirements-dev.txt pyproject.toml; .venv\Scripts\pip-sync requirements-dev.txt; .venv\Scripts\python -m pip install -e . --no-deps
```

### Миграции

После изменения моделей в `backend/app/models/`:

```powershell
cd backend; .venv\Scripts\alembic revision --autogenerate -m "describe change"; .venv\Scripts\alembic upgrade head
```

Сгенерированную миграцию нужно просмотреть перед коммитом. `alembic check` показывает, расходятся ли модели с миграциями. Тесты проверяют то же самое и прогоняют все миграции вниз и вверх.

> ⚠️ CLI `alembic` работает с dev-базой из `DATABASE_URL` в `.env`. `alembic downgrade` там удалит таблицы вместе с данными. Тесты используют свою базу `drink_test` и отказываются запускаться на базе, имя которой не заканчивается на `_test`.

Флаг `cocktails.is_alcoholic` считают триггеры БД (миграция `compute cocktail is_alcoholic in database`), записывать его из кода не нужно.

### Тестовая база

Тесты не читают `.env` и используют отдельную базу `drink_test`: перед запуском они пересобирают её схему миграциями, а каждый тест работает в транзакции с откатом. Нужен запущенный Postgres (`docker compose up -d`). Адрес базы можно переопределить переменной `TEST_DATABASE_URL`. База создаётся автоматически при первом запуске нового тома Postgres. Если том был создан раньше, создайте её один раз вручную:

```powershell
docker compose exec db createdb -U drink drink_test
```

Фронтенд (в другом терминале):

```powershell
cd frontend
npm install
npm run dev
```

Сайт: http://localhost:5173 (запросы `/api` проксируются на бэкенд). MailHog: http://localhost:8025

Сайт открывается на языке браузера (`/ru`, `/uk` или `/en`, по умолчанию `/ru`). Язык, тема и ответ на вопрос «Вам есть 18?» хранятся в `localStorage` браузера. Чтобы снова увидеть сайт как новый посетитель, очистите данные сайта или выполните в консоли браузера `localStorage.clear()`.

## Проверки

```powershell
cd backend; .venv\Scripts\python -m pytest; .venv\Scripts\ruff check .; .venv\Scripts\ruff format --check .
```

```powershell
cd frontend; npm run lint; npm run format:check; npm test; npm run build
```

### E2E (Playwright)

Ключевые сценарии в настоящем браузере: гейт 18+, поиск и фильтры, подбор, регистрация по письму и вход, список покупок, свои рецепты, доступ к админке, а также проверка доступности (axe, WCAG AA, светлая и тёмная темы), ширина 360px и клавиатура.

```powershell
cd frontend; npm run e2e
```

Нужны запущенные `docker compose` (PostgreSQL и MailHog — письма читаются из него) и установленный бэкенд (`backend\.venv`). Playwright сам поднимает стенд: `backend/scripts/e2e_server.py` пересоздаёт базу `drink_e2e` с сидом и запускает бэкенд на порту 8001, Vite — на 5174; рабочие серверы (8000/5173) и база `drink` не задействуются. Браузер — установленный Microsoft Edge; без него: `npx playwright install chromium` и `$env:E2E_CHANNEL='chromium'` перед запуском. Отчёт об упавших сценариях — `npx playwright show-trace` по пути из вывода.

## Структура

```
backend/    FastAPI (app/, tests/)
frontend/   React + Vite + TypeScript + Tailwind
docker-compose.yml   PostgreSQL 16, MailHog
```

## Атрибуция

Рецепты, описания ингредиентов и фотографии импортированы из [TheCocktailDB](https://www.thecocktaildb.com/) (бесплатный API, некоммерческое использование). Фото по-прежнему загружаются с серверов TheCocktailDB по их ссылкам. На сайте атрибуция будет на странице «О сайте» и в футере.
