# Протокол проверки от 04.12.2026

## Конвейер и данные

Полный набор: 186 463 строки, train 111 877, validation 37 293, test 37 293.
В test 3290 положительных меток (8,822%). Метка означает отсутствие CDR в
будущие 30 дней. Оба классификатора используют одинаковые группы абонентов.

| Среда и модель | Test ROC-AUC | F1 | Recall | Порог по validation |
|---|---:|---:|---:|---:|
| Windows, XGBoost | 0,800460 | 0,344889 | 0,411246 | 0,72 |
| Docker/Linux, XGBoost | 0,800401 | 0,344572 | 0,424012 | 0,69 |
| Windows и Docker/Linux, Logistic Regression | 0,780733 | 0,328649 | 0,415805 | 0,67 |

Windows: Python 3.13.2. Docker: Python 3.13.18. Полные значения сохранены в
`defense/evidence/metrics_windows_full.json` и `metrics_linux_full.json`.
Различия сред входят в `run_identity`; кэши не смешиваются.
В презентации используются результаты Docker/Linux.

Проверенные запуски:

- Windows full: `be89be538986d541a4e7236c`.
- Docker full: `742c9d60aa7396d50f19aacb`.
- Повтор Compose: `CACHE_HIT` и `DB_CACHE_HIT`, для того же run_id осталось
  37 293 прогноза. Другие run_id сохраняются как отдельные версии результата.

## Проверки

| Проверка | Наблюдаемый результат |
|---|---|
| pytest в Windows | 29 passed, 1 skipped (интеграция требует PostgreSQL) |
| pytest в Docker | 29 passed, 1 skipped, 7,70 с |
| Отдельный интеграционный тест PostgreSQL | 1 passed, 29 deselected, 2,23 с |
| Откат публикации БД | Ошибка CHECK по вероятности 2,0 не оставляет строку запуска |
| Повтор публикации БД | Вторая публикация не создаёт дубликаты |
| Compose full | pipeline Exited (0), db и bi healthy |
| Streamlit AppTest | Нет исключений и st.error; четыре KPI читаются из PostgreSQL |
| DVC pull с пустым кэшем | 1 file fetched and 1 file added |
| SHA256 после скачивания | `f9ddec993c4f50798723c4fbf4cbeb4826ee9cc909639e3c045ee937f644842e` |
| Чистый состав Git без features и секретов | Compose demo: pipeline Exited (0), db и bi healthy |
| Pytest в чистом Docker, как в CI | 28 passed, 2 deselected (full и integration отдельно) |
| Streamlit demo в чистом Docker | Нет ошибок; ROC-AUC 0.752, F1 0.271, Recall 0.274, test 1200 |

AppTest показал ROC-AUC 0.800, F1 0.345, Recall 0.424 и 37,293 абонента на test.
Это проверка выполнения приложения и значений, не визуальный скриншот браузера.
Журнал настоящего запуска и повторного использования кэша сохранён в
`defense/evidence/compose_run.txt`. Автоматический отчёт доступен в
`defense/evidence/report_linux_full.html`.

## GitHub Actions

Workflow запускается при push, pull request и вручную. Проверяет demo без
Google-токенов, включая Docker Compose и БД. **05.12.2026 удалённый запуск
завершился успешно** для коммита `3665712`:
[GitHub Actions — Tests and Docker](https://github.com/belelvser/final_project/actions/runs/47532684185).
Прошли pytest на Windows и Ubuntu, сборка Docker, тесты внутри образа, запуск
Compose, проверка содержимого Streamlit и транзакционный тест PostgreSQL.

## Границы проверки

Презентация проверена 05.12.2026: шесть слайдов, редактируемые таблица и диаграмма,
встроенные данные диаграммы и заметки докладчика. Проверки структуры PPTX,
размеров, шрифтов и повторного импорта прошли. Все слайды просмотрены после
рендеринга. Сравнение кириллического титула с шаблоном выполнено по XML и
изображениям: автоматический валидатор такого сравнения поддерживает только
латиницу. Открытие в настольном PowerPoint не проверено — доступ к приложению
из среды проверки отсутствовал.

Исторический Spark ETL не выполнялся заново: проверено происхождение готовой
витрины, контрольные суммы и текущий ML-конвейер. Результаты относятся к учебным
синтетическим данным и одной дате отсечения. Это не оценка промышленного эффекта.
Отдельная PostgreSQL развёрнута в Docker, локальный PostgreSQL Windows не используется.
