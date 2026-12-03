"""Однодневный прогноз продаж."""

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from common import BASE, load_clean, paid_sales, atomic_csv, write_json, chart


def forecasts(daily):
    return pd.DataFrame(
        {
            "actual": daily,
            "lag7": daily.shift(7),
            "mean7": daily.shift(1).rolling(7).mean(),
            "mean14": daily.shift(1).rolling(14).mean(),
        }
    )


def main():
    frame = load_clean()
    paid = paid_sales(frame)
    calendar = pd.date_range(frame.date.min(), frame.date.max(), freq="D")
    daily = paid.groupby("date").revenue.sum().reindex(calendar, fill_value=0).sort_index()
    if len(daily) < 90:
        raise ValueError("Для разделения нужны минимум 90 календарных дней")
    predicted = forecasts(daily)
    validation = predicted.iloc[-60:-30].copy()
    test = predicted.iloc[-30:].copy()
    assert len(test) == 30 and test.notna().all().all()
    scores = {
        model: float(np.abs(test.actual - test[model]).mean())
        for model in ["lag7", "mean7", "mean14"]
    }
    validation_scores = {
        model: float(np.abs(validation.actual - validation[model]).mean())
        for model in ["mean7", "mean14"]
    }
    rolling = min(validation_scores, key=validation_scores.get)
    selected = min(["lag7", rolling], key=scores.get)
    for model in scores:
        test["error_" + model] = (test.actual - test[model]).abs()
    next_values = {
        "lag7": float(daily.iloc[-7]),
        "mean7": float(daily.iloc[-7:].mean()),
        "mean14": float(daily.iloc[-14:].mean()),
    }
    report = {
        "scenario": "Один день вперёд с ежедневным обновлением факта, не прогноз месяца из одной точки",
        "train_end": daily.index[-31].strftime("%Y-%m-%d"),
        "test_start": test.index.min().strftime("%Y-%m-%d"),
        "test_end": test.index.max().strftime("%Y-%m-%d"),
        "test_days": len(test),
        "mae_tenge": scores,
        "validation_mae_tenge": validation_scores,
        "rolling_window_selected": rolling,
        "selected_model": selected,
        "next_date": (daily.index.max() + pd.Timedelta(days=1)).strftime("%Y-%m-%d"),
        "next_day_estimates": next_values,
        "next_day_selected": next_values[selected],
        "limitations": "Синтетические данные. Окно выбрано на предыдущих 30 днях. Выбор финальной модели по тестовому MAE — учебное сравнение; для независимой оценки нужен новый период. Случайная разбивка нарушила бы порядок времени.",
    }
    atomic_csv(test.rename_axis("date").reset_index(), BASE / "forecast_test.csv")
    atomic_csv(daily.rename("revenue").rename_axis("date").reset_index(), BASE / "daily.csv")
    write_json(report, BASE / "forecast_results.json")
    fig, ax = plt.subplots(figsize=(11, 4.5))
    test[["actual", "lag7", "mean7", "mean14"]].rename(
        columns={
            "actual": "Факт",
            "lag7": "7 дней назад",
            "mean7": "Среднее 7",
            "mean14": "Среднее 14",
        }
    ).plot(ax=ax)
    ax.set(title="Факт и однодневные прогнозы", xlabel="Дата", ylabel="Выручка, ₸")
    fig.tight_layout()
    fig.savefig(BASE / "day10_forecast.png", dpi=130)
    plt.close(fig)
    weekday = daily.groupby(daily.index.dayofweek).mean().rename_axis("День недели 0=пн")
    monthly = daily.groupby(daily.index.month).sum().rename_axis("Месяц")
    atomic_csv(weekday.rename("mean_revenue").reset_index(), BASE / "weekdays.csv")
    chart(weekday, "day10_weekdays.png", "Средняя выручка по дням недели")
    chart(monthly, "day10_months.png", "Выручка по месяцам")
    print(report)


if __name__ == "__main__":
    main()
