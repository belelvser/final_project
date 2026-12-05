"""Автоматический EDA и автономный HTML-отчёт по завершённому запуску."""
from html import escape

import numpy as np
import pandas as pd


def summarize_data(splits, config):
    train = splits["train"][config["features"]]
    summary = train.describe().T.fillna(0)
    summary["missing_fraction"] = train.isna().mean()
    return {
        "eda_population": "train only",
        "splits": {name: {"rows": len(part), "positive": int(part[config["target"]].sum()),
                           "positive_rate": float(part[config["target"]].mean())}
                   for name, part in splits.items()},
        "train_features": summary.to_dict(orient="index"),
    }


def comparison_table(metrics):
    rows = []
    for name, item in (("LogisticRegression", metrics["baseline"]), ("XGBoost", metrics)):
        rows.append({"model": name, "threshold": item["threshold"],
                     **{k: item["test"][k] for k in
                        ("roc_auc", "average_precision", "f1", "precision", "recall")}})
    return pd.DataFrame(rows)


def render_report(metrics, eda, predictions, run_id):
    comparison = comparison_table(metrics).to_html(index=False, float_format=lambda v: f"{v:.4f}")
    feature_stats = pd.DataFrame.from_dict(eda["train_features"], orient="index")
    feature_stats = feature_stats[["mean", "std", "min", "50%", "max", "missing_fraction"]]
    feature_html = feature_stats.to_html(float_format=lambda v: f"{v:.3f}")
    counts, bins = np.histogram(predictions["probability"], bins=np.linspace(0, 1, 11))
    bars = []
    for i, count in enumerate(counts):
        height = 150 * int(count) / max(int(counts.max()), 1)
        bars.append(f'<rect x="{i * 64 + 35}" y="{175-height:.1f}" width="45" '
                    f'height="{height:.1f}" fill="#7700ff"/>'
                    f'<text x="{i * 64 + 57}" y="{165-height:.1f}" text-anchor="middle">{count}</text>'
                    f'<text x="{i * 64 + 57}" y="195" text-anchor="middle">{bins[i]:.1f}</text>')
    histogram = '<svg viewBox="0 0 700 215" role="img" aria-label="Распределение прогнозов на test">' + ''.join(bars) + '</svg>'
    split_html = pd.DataFrame(eda["splits"]).T.to_html(float_format=lambda v: f"{v:.4f}")
    return f'''<!doctype html><html lang="ru"><meta charset="utf-8">
<title>Результаты прогноза 30-дневной неактивности</title>
<style>body{{font:16px Arial,sans-serif;color:#17212b;max-width:1100px;margin:40px auto;padding:0 24px}}
h1,h2{{color:#431384}}table{{border-collapse:collapse;width:100%;margin:20px 0;font-size:14px}}
td,th{{padding:9px;border-bottom:1px solid #ddd;text-align:right}}th:first-child,td:first-child{{text-align:left}}
.note{{background:#f2eaff;padding:16px}}svg{{max-width:800px;font:12px Arial}}code{{overflow-wrap:anywhere}}</style>
<h1>Прогноз 30-дневной неактивности абонентов</h1>
<p>Режим: <b>{escape(metrics['mode'])}</b>. Запуск: <code>{escape(run_id)}</code></p>
<p class="note">Синтетические данные TDG. Метка означает отсутствие CDR в следующие 30 дней.
Это учебная оценка риска неактивности. Экономический эффект не измерялся.</p>
<h2>Две модели на одном test</h2>{comparison}
<p>Обе модели обучены на train. Для каждой порог выбран по F1 на validation.
Test использован для итоговой оценки. XGBoost остаётся основной моделью с ранее выбранными параметрами.</p>
<h2>Состав выборок</h2>{split_html}
<h2>Вероятности XGBoost на test</h2>{histogram}<p>По горизонтали: начало интервала вероятности шириной 0,1. Над столбцами: число абонентов.</p>
<h2>EDA признаков на train</h2>{feature_html}
<p>Статистика до заполнения пропусков. Медианы и масштабирование обучены только на train.</p>
<h2>Ограничения</h2><p>Одна дата прогноза, синтетические данные, приближённая метка,
повторно использованный исторический test, неизвестное время доступности поздних событий.
Вероятности не калиброваны, порог F1 не учитывает стоимость ошибок.</p></html>'''
