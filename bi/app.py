"""Локальный BI-дашборд с фактическими результатами из PostgreSQL."""
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from churn_pipeline.database import connect  # noqa: E402
from churn_pipeline.reporting import comparison_table  # noqa: E402

st.set_page_config(page_title="Неактивность абонентов", page_icon="📊", layout="wide")
st.title("Прогноз 30-дневной неактивности")
st.caption("Учебные синтетические данные TDG. Результаты завершённых запусков из PostgreSQL.")

try:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT run_id, mode, metrics, eda, environment FROM model_runs ORDER BY created_at DESC")
        runs = cur.fetchall()
        if not runs:
            st.info("Ожидается первый завершённый запуск конвейера.")
            st.stop()
        choices = {f"{r[1]} / {r[0]}": r for r in runs}
        selected = st.selectbox("Запуск", list(choices))
        run_id, mode, metrics, eda, environment = choices[selected]
        cur.execute("""SELECT LEAST(FLOOR(probability * 10)::int, 9), COUNT(*)
                       FROM predictions WHERE run_id=%s GROUP BY 1 ORDER BY 1""", (run_id,))
        histogram = dict(cur.fetchall())
except Exception as exc:
    st.error(f"Не удалось прочитать результаты ({type(exc).__name__}). Проверьте docker compose logs db pipeline.")
    st.stop()

cols = st.columns(4)
for col, key, label in zip(cols, ("roc_auc", "f1", "recall", "rows"),
                         ("ROC-AUC", "F1", "Recall", "Абонентов на test")):
    value = metrics["test"][key]
    col.metric(label, f"{value:,}" if key == "rows" else f"{value:.3f}")
st.subheader("Базовая и основная модели")
st.dataframe(comparison_table(metrics).round(4), hide_index=True, width="stretch")
st.caption("Одинаковые train/validation/test. Порог каждой модели выбран на validation по F1.")
left, right = st.columns([1.4, 1])
with left:
    st.subheader("Распределение вероятностей на test")
    values = pd.DataFrame({"Интервал": [f"{i/10:.1f}–{(i+1)/10:.1f}" for i in range(10)],
                           "Абоненты": [histogram.get(i, 0) for i in range(10)]}).set_index("Интервал")
    st.bar_chart(values, color="#7700ff")
with right:
    st.subheader("Матрица ошибок XGBoost")
    score = metrics["test"]
    st.dataframe(pd.DataFrame([[score["TN"], score["FP"]], [score["FN"], score["TP"]]],
                             index=["Факт: активен", "Факт: неактивен"],
                             columns=["Прогноз: активен", "Прогноз: неактивен"]), width="stretch")
    st.write(f"Порог: **{metrics['threshold']:.2f}**. Доля неактивных: **{score['positive_rate']:.1%}**.")
st.subheader("Контроль данных")
st.dataframe(pd.DataFrame(eda["splits"]).T, width="stretch")
with st.expander("EDA признаков на train и среда запуска"):
    st.dataframe(pd.DataFrame(eda["train_features"]).T, width="stretch")
    st.json(environment)
st.info("Метка означает отсутствие CDR в следующие 30 дней. Расторжение договора и экономический эффект здесь не измеряются.")
