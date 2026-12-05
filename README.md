# Прогнозирование 30-дневной неактивности абонентов

Учебный ML-конвейер на синтетических телеком-данных TDG. По десяти признакам
использования услуг, обращений в поддержку и качества сети XGBoost оценивает
вероятность отсутствия CDR-событий у абонента в следующие 30 дней.
Базовая модель для сравнения — Logistic Regression.

`churn_proxy` — приближение риска оттока через неактивность. Подтверждённое
расторжение договора и экономический эффект в проекте не измеряются.

[Архитектура](architecture.md) · [Отчёт по рефакторингу](refactoring_report.md) ·
[Презентация](defense/presentation.pptx) · [План защиты](defense/speaker_plan.md) ·
[Соответствие требованиям](docs/requirements_checklist.md)

## Быстрый запуск: конвейер, PostgreSQL и BI

Требуется Docker Desktop с Linux-контейнерами:

```powershell
git clone https://github.com/belelvser/final_project.git
cd final_project
docker compose up --build
```

Compose запускает три сервиса:

- `db` — PostgreSQL, хранит метрики и test-прогнозы в постоянном Docker volume;
- `pipeline` — обучает две модели, сохраняет артефакты и загружает результаты в БД;
- `bi` — дашборд Streamlit на **http://localhost:8501**.

По умолчанию используется `demo`, 6000 строк из репозитория. Первая сборка
скачивает зависимости и может занять несколько минут. `pipeline` завершает
работу с `Exited (0)`, а `db` и `bi` продолжают работать.

Запуск в фоне, просмотр статуса и повторное выполнение:

```powershell
docker compose up --build -d
docker compose ps -a
docker compose logs pipeline
docker compose start pipeline
```

Повторная команда использует `CACHE_HIT` и `DB_CACHE_HIT`, если входы совпадают.
Остановка с сохранением контейнеров и данных — `docker compose stop`, возобновление —
`docker compose start`. Настройки режима, пароля учебной БД и порта приведены
в [.env.example](.env.example). Порт БД наружу не опубликован, BI доступен только с этого компьютера.

## Установка Python и локальный запуск

Требуется **Python 3.13**. Команды PowerShell из корня репозитория:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe main.py
.\.venv\Scripts\python.exe -m pytest -q
```

В Linux используйте `python3.13 -m venv .venv` и `.venv/bin/python`.
Для запуска без тестов достаточно `requirements.txt`.

Полное обучение при наличии `data/features.parquet`:

```powershell
.\.venv\Scripts\python.exe main.py --mode full --output-dir artifacts_full
```

Повторный запуск проверяет SHA256 артефактов и использует кэш. Флаг `--rebuild`
запускает обучение заново и сверяет метрики и test-прогнозы с прежним результатом:

```powershell
.\.venv\Scripts\python.exe main.py --mode full --output-dir artifacts_full --rebuild
```

**Кэш разделён по средам.** `run_identity` включает SHA256 входа, конфигурацию
вычислений, код, provenance, **ОС (`Windows`/`Linux`), точную версию Python
и версии вычислительных библиотек**. Изменение этих значений меняет `run_id`.
Windows и Docker/Linux не используют один набор кэша, даже если каталог вывода
общий. Побитовое совпадение моделей между ОС не обещается. `--rebuild`
проверяет повторяемость внутри конкретной среды.

## Данные и DVC

| Режим | Вход | Train / validation / test |
|---|---|---:|
| `demo` | `data/sample.parquet`, хранится в Git | 3 600 / 1 200 / 1 200 |
| `full` | `data/features.parquet`, отслеживается DVC | 111 877 / 37 293 / 37 293 |

Полная витрина содержит **186 463 строки**, 16 449 положительных меток и занимает
6,3 МБ. Окно признаков — **[31.10.2025, 30.11.2025)**, целевое окно —
**[30.11.2025, 30.12.2025)**. Правая граница не включается.

Spark подготовил 197 626 наборов признаков. После отбора активной когорты
сформирована витрина с `churn_proxy` и сохранённым `split`. Контрольные суммы
Spark-архива и итогового файла приведены в [provenance](data/provenance.json)
и [архитектуре](architecture.md). Прежнее имя полной витрины — `data/full.parquet`.
При переходе к DVC файл переименован без изменения содержимого.

Полная витрина опубликована через DVC в Google Drive. Скачивание в отдельный
пустой кэш проверено, SHA256 совпадает с конфигурацией. Для `dvc pull` нужны
доступ Google-аккаунта к папке и локальная настройка OAuth-клиента.
[Инструкция по доступу и обновлению данных](docs/dvc_google_drive.md).
Режим `demo` запускается сразу после клонирования.

Установка DVC для восстановления полной витрины:

```powershell
py -3.13 -m venv .venv-dvc
.\.venv-dvc\Scripts\python.exe -m pip install -r requirements-dvc.txt
```

После настройки доступа по инструкции выполните
`.\.venv-dvc\Scripts\dvc.exe pull`.

DVC установлен отдельно от ML-окружения. В Git коммитятся `.dvc/config` и
`data/features.parquet.dvc`; OAuth-клиент и пользовательские токены в Git не попадают.

Полный запуск Compose после восстановления витрины:

```powershell
$env:PIPELINE_MODE = "full"
docker compose up --build -d
docker compose logs pipeline
```

Для принудительного переобучения добавьте перед `up`: `$env:PIPELINE_REBUILD = "1"`.
После демонстрации очистите настройки для возврата к demo:
`Remove-Item Env:PIPELINE_MODE, Env:PIPELINE_REBUILD -ErrorAction SilentlyContinue`.

## Методика и контроль качества

Абоненты разделены на train/validation/test без пересечения. Медианы заполнения
пропусков и масштабирование Logistic Regression обучаются только на train.
Для каждой модели порог выбирается по F1 на validation; test используется
для итоговой оценки. XGBoost сохраняет ранее выбранные параметры.

Белый список содержит десять признаков. ID, `churn_proxy`, `churn_day_index`,
`retention_contact` и `split` в модель не допускаются. Вход проверяется по SHA256,
размеру, схеме, уникальности ключей, диапазонам значений и составу классов.
Перед публикацией действует quality gate: **validation ROC-AUC XGBoost ≥ 0,60**.
При провале gate или записи предыдущий завершённый результат сохраняется.

## Конфигурация и структура

[config.json](config.json) содержит пути и SHA256, разрешённые признаки,
seed, способ разделения, параметры обеих моделей, сетку порогов, quality gate
и логирование. Пути считаются относительно файла конфигурации.
Другой файл можно передать через `--config`.

```text
main.py                     точка входа
churn_pipeline/              load_data, preprocess, train_model, evaluate,
                            кэш, артефакты, отчёт и публикация в PostgreSQL
data/                       demo, DVC-указатель полной витрины, provenance
bi/app.py                   дашборд результатов из PostgreSQL
tests/                      проверки конвейера и интеграции с БД
scripts/prepare_sample.py   проверка воспроизводимости demo-выборки
Dockerfile                  образы pipeline и bi
docker-compose.yml          pipeline + db + bi
.github/workflows/ci.yml    тесты Windows/Linux, Docker build, Compose
defense/                    презентация и план выступления
```

## Артефакты

Локальный запуск пишет в `artifacts/`, Compose — в `artifacts_compose/`.
`latest.json` указывает на последний завершённый набор `runs/<run_id>/`.

| Файл | Содержимое |
|---|---|
| `model.joblib`, `model.ubj` | Pipeline XGBoost и отдельные деревья UBJSON |
| `baseline.joblib` | Logistic Regression с импутацией и масштабированием |
| `imputer.json`, `features.json` | Медианы и порядок признаков основной модели |
| `metrics.json`, `baseline_metrics.json`, `comparison.csv` | Метрики, пороги и сравнение моделей |
| `eda.json`, `report.html` | Статистики train и автономный HTML-отчёт |
| `splits.csv`, `predictions.csv` | Группы абонентов и прогнозы XGBoost на test |
| `config.json`, `provenance.json` | Настройки, SHA256 и среда запуска |
| `manifest.json` | Состав набора и SHA256 каждого файла |

Полный набор сначала записывается во временный каталог, затем проверяется и
публикуется атомарным переименованием. `latest.json` обновляется атомарно.
Лог `pipeline.log` содержит этапы, время, метрики, кэш и ошибки.
Публикация в PostgreSQL выполняется одной транзакцией. Ключ `(run_id, subscriber_key)`
исключает дубли прогнозов. При недоступности БД выполняются до трёх попыток.

## Отдельный Docker-контейнер

```powershell
docker build -t bda-final:2.0 .
New-Item -ItemType Directory -Force .\artifacts_docker | Out-Null
$artifactDir = (Resolve-Path .\artifacts_docker).Path
docker run --name bda-demo-v2 --mount "type=bind,source=$artifactDir,target=/outputs" bda-final:2.0 --mode demo --output-dir /outputs
docker start -a bda-demo-v2
```

Контейнер сохраняется в Docker Desktop после завершения. Для полного обучения
после восстановления DVC-данных пересоберите образ и создайте контейнер с новым
именем, режимом `--mode full` и флагом `--rebuild`.

## Проверки и CI

Workflow запускается на каждый push и pull request: pytest в Windows/Linux,
сборка образа, pytest в контейнере, запуск Compose, проверка BI и транзакций БД.
CI использует demo и не требует Google-токенов. Полный набор проверяется
после `dvc pull`. Workflow не публикует сервис в интернет.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
docker compose run --name bda-tests-v2 --no-deps --entrypoint python pipeline -m pytest -q
docker compose run --name bda-db-tests-v2 --no-deps -e RUN_DB_TESTS=1 --entrypoint python pipeline -m pytest -q -m integration
```

Метрики, версии среды и состояние CI приведены в [протоколе проверки](docs/validation.md).

## Ограничения и развитие

Синтетические данные, proxy-метка, одна дата прогноза и повторно использованный
исторический test ограничивают переносимость результата. Для поздних
Tickets/Telemetry неизвестно время фактической доступности: отсутствие
временной утечки исторического ETL полностью не доказано. Вероятности не
калиброваны, порог F1 не учитывает стоимость ошибок.

Следующие шаги: проверить модель на новых временных окнах,
оценить бизнес-стоимость ошибок, калибровать вероятности и добавить мониторинг
дрейфа. Обоснование стека и отечественная альтернатива BI — в [архитектуре](architecture.md).
