# Архитектура решения

```mermaid
flowchart TD
    subgraph S[Историческая пакетная подготовка в Spark]
        R[TDG S: CDR, Tickets, Telemetry и справочники]
        Q[Профилирование, очистка, Parquet]
        F[10 агрегатов за 31.10–29.11.2025: 197626 абонентов]
        Z[Архив churn_features_parquet.zip: SHA256 f139a623...]
        T[CDR за 30.11–29.12.2025: будущая неактивность]
        V[Отбор активной когорты, churn_proxy, split 60/20/20]
        H[modeling_dataset_and_split.parquet: 186463 строки]
        R --> Q --> F --> Z --> V
        R --> T --> V --> H
    end
    subgraph D[Версионирование и вход итогового проекта]
        P[data/provenance.json: происхождение и полные SHA256]
        FULL[data/features.parquet: прежнее имя data/full.parquet]
        DVC[data/features.parquet.dvc: MD5 14d48f92...]
        REMOTE[Google Drive remote: версия опубликована, pull проверен]
        SAMPLE[data/sample.parquet: 6000 строк в Git]
        CHECK[load_data: размер и SHA256; validate_data: схема, ключи, классы]
        H -->|Копия без преобразований: SHA256 f9ddec99... совпадает| FULL
        Z -. контрольная сумма .-> P
        H -. контрольная сумма .-> P
        FULL --> DVC
        DVC -. dvc push / pull .-> REMOTE
        FULL -->|prepare_sample: стратификация внутри split| SAMPLE
        FULL --> CHECK
        SAMPLE --> CHECK
        P -. проверка происхождения .-> CHECK
    end
    subgraph ML[Контейнер pipeline: пакетное обучение]
        CFG[config.json: seed, признаки, модели, пороги, quality gate]
        SPLIT[preprocess: раздельные train / validation / test]
        IMP[Импутация только на train; scaler только для Logistic Regression]
        LR[Базовая Logistic Regression]
        XGB[Основная XGBoost]
        EVAL[evaluate: F1-порог на validation, итоговые метрики на test]
        GATE[Quality gate: validation ROC-AUC XGBoost не ниже 0.60]
        REPORT[EDA train, сравнение моделей, HTML-отчёт]
        CHECK --> SPLIT --> IMP
        IMP --> LR --> EVAL
        IMP --> XGB --> EVAL
        CFG --> SPLIT
        CFG --> XGB
        CFG --> LR
        EVAL --> GATE --> REPORT
    end
    subgraph A[Надёжность и сохранение]
        ID[run_identity: данные, код, config, provenance, ОС, Python, библиотеки]
        CACHE[Lock и проверка SHA256 кэша]
        TMP[Временный каталог, модели и отчёт, SHA256 manifest]
        RUN[artifacts_compose/runs/run_id: полный завершённый набор]
        LATEST[latest.json: атомарный указатель]
        LOG[pipeline.log и Docker logs]
        ID --> CACHE
        CHECK --> ID
        CACHE -. корректный кэш: пропуск обучения .-> RUN
        CACHE --> SPLIT
        REPORT --> TMP -->|Атомарное переименование| RUN --> LATEST
        ML -. этапы и ошибки .-> LOG
    end
    subgraph BI[Хранение и представление результатов]
        DB[db: PostgreSQL, model_runs + predictions]
        VOL[Docker volume postgres_data]
        DASH[bi: Streamlit, localhost:8501]
        RUN -->|Одна транзакция; до 3 попыток; без дублей| DB
        DB --> VOL
        DB --> DASH
    end
    CI[GitHub Actions: pytest Windows/Linux, Docker build, Compose и DB tests]
    CI -. проверяет на demo при push и PR .-> ML
```

## Контроль происхождения

| Объект | Контрольная сумма |
|---|---|
| Spark-архив `churn_features_parquet.zip` | SHA256 `f139a623a05544309cc2e8f6210aad2db072a3643a1aacc997a7ee5d0d8e5eb3` |
| Источник `modeling_dataset_and_split.parquet` | SHA256 `f9ddec993c4f50798723c4fbf4cbeb4826ee9cc909639e3c045ee937f644842e` |
| `data/features.parquet` (раньше `data/full.parquet`) | Тот же SHA256: исходная витрина скопирована побайтно |
| `data/sample.parquet` | SHA256 `e6a2b9b58c06d54170f34f5f01a0aeecfd89cf870fdbef66cd272f0aea51be3e` |
| DVC-объект полной витрины | MD5 `14d48f92000b7a6ba6113fba857b7891` |

Spark-архив и итоговая витрина имеют разные контрольные суммы: между ними
построена метка, отобрана активная когорта и зафиксирован split.
SHA256 источника итоговой витрины и её копии в проекте совпадают.
В [provenance](data/provenance.json) также записаны пути и хэши исходных ноутбуков.
Исторический Spark ETL не выполняется при `main.py`: единый сценарий начинается
с готового набора данных.

## Зависимости сервисов

Compose ожидает `db: service_healthy`, затем запускает `pipeline`. Дашборд
запускается после `pipeline: service_completed_successfully`.
Контейнер обучения завершает работу, PostgreSQL и BI продолжают работать.
Файлы доступны на хосте через `artifacts_compose/`, БД хранится в volume.

Кэш различает ОС, точную версию Python и версии библиотек. Повреждённый manifest
или несовпадение SHA256 вызывает ошибку. Неудачная публикация файлов или транзакции
не заменяет предыдущий завершённый результат.

## Выбор стека и отечественная альтернатива

| Слой | Выбор и причина | Альтернатива |
|---|---|---|
| Подготовка | Apache Spark: пакетная обработка событий | Сохранить open-source Spark при переносе на отечественную инфраструктуру |
| Витрина | Parquet: компактный типизированный набор, быстрый старт на CPU | ClickHouse для аналитики по большим таблицам событий |
| ML | sklearn + XGBoost: явный Pipeline, линейный baseline и нелинейный бустинг | MLOps-платформа при появлении регулярного переобучения |
| Результаты | PostgreSQL: транзакции и уникальные ключи | Postgres Pro как отечественный вариант PostgreSQL-стека |
| BI | Streamlit: небольшой Python-дашборд без ручной настройки подключения | **Yandex DataLens**: отечественный BI с PostgreSQL и ClickHouse |
| Запуск | Docker Compose: одно пакетное задание и два сервиса | Airflow при появлении расписания и нескольких зависимых заданий |

DataLens подходит для самостоятельной работы аналитиков и совместных дашбордов.
Для учебной демонстрации Streamlit требует меньше компонентов. Замена BI не
меняет модель: новый инструмент читает те же таблицы PostgreSQL.
Open-source лицензия сама по себе не определяет отечественное происхождение продукта.

Источники: [Compose: порядок запуска](https://docs.docker.com/compose/how-tos/startup-order/),
[DVC: Google Drive](https://dvc.org/doc/user-guide/data-management/remote-storage/google-drive),
[DataLens](https://github.com/datalens-tech/datalens),
[Postgres Pro](https://postgrespro.ru/products/postgrespro/standard).
