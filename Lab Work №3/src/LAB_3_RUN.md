# ЛР №3. Запуск и сдача

## Запуск демонстрации

Понадобятся Python 3.12 и PostgreSQL 16. Команды ниже выполняются в каталоге с [отчётом](./LAB_3_REPORT.md). Если PostgreSQL уже работает, можно использовать отдельную учебную базу и подставить её строку подключения. Пользователю базы требуется право создавать схемы. Демонстрация и интеграционные тесты создают отдельные временные схемы и удаляют их после работы.

### Windows PowerShell

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lab3.txt
```

Пример запуска PostgreSQL в Docker Desktop. Порт 5543 выбран для этой демонстрации.

```powershell
docker run --name lab3-postgres --rm -d -e POSTGRES_USER=lab3 -e POSTGRES_PASSWORD=lab3_demo -e POSTGRES_DB=lab3 -p 127.0.0.1:5543:5432 postgres:16
docker exec lab3-postgres pg_isready -U lab3 -d lab3
```

Когда `pg_isready` вернёт `accepting connections`, можно запустить пример и тесты.

```powershell
$env:LAB3_DATABASE_URL = "postgresql+psycopg://lab3:lab3_demo@127.0.0.1:5543/lab3"
.\.venv\Scripts\python.exe -X utf8 -m lab3.demo
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v
```

### Linux или macOS

Команда запуска контейнера та же, что для Windows. После готовности PostgreSQL выполните:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-lab3.txt
export LAB3_DATABASE_URL='postgresql+psycopg://lab3:lab3_demo@127.0.0.1:5543/lab3'
.venv/bin/python -X utf8 -m lab3.demo
.venv/bin/python -X utf8 -m unittest discover -s tests -v
```

После демонстрации контейнер можно остановить командой `docker stop lab3-postgres`.
