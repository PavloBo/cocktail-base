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
.venv\Scripts\uvicorn app.main:create_app --factory --reload
```

API: http://localhost:8000/api/v1/health · документация: http://localhost:8000/docs

Postgres и MailHog слушают только `127.0.0.1` и из локальной сети недоступны.

### Зависимости Python

Точные версии зафиксированы в `backend/requirements.txt` (приложение) и `backend/requirements-dev.txt` (с инструментами разработки), они собраны pip-tools из `pyproject.toml`. После изменения зависимостей в `pyproject.toml`:

```powershell
cd backend; .venv\Scripts\pip-compile --strip-extras --no-emit-index-url -o requirements.txt pyproject.toml; .venv\Scripts\pip-compile --strip-extras --no-emit-index-url --extra dev -o requirements-dev.txt pyproject.toml; .venv\Scripts\pip-sync requirements-dev.txt; .venv\Scripts\python -m pip install -e . --no-deps
```

### Тестовая база

Тесты не читают `.env` и используют отдельную базу `drink_test` (адрес можно переопределить переменной `TEST_DATABASE_URL`). Она создаётся автоматически при первом запуске нового тома Postgres. Если том был создан раньше, создайте её один раз вручную:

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

## Проверки

```powershell
cd backend; .venv\Scripts\python -m pytest; .venv\Scripts\ruff check .; .venv\Scripts\ruff format --check .
```

```powershell
cd frontend; npm run lint; npm run format:check; npm test; npm run build
```

## Структура

```
backend/    FastAPI (app/, tests/)
frontend/   React + Vite + TypeScript + Tailwind
docker-compose.yml   PostgreSQL 16, MailHog
```

## Атрибуция

Стартовая база коктейлей будет импортирована из [TheCocktailDB](https://www.thecocktaildb.com/) (этап 3).
