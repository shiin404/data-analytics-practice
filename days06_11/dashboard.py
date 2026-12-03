"""Панель продаж на Streamlit."""

import json
from pathlib import Path
import pandas as pd
import plotly.express as px
import streamlit as st
from common import BASE, DATA, paid_sales

st.set_page_config(page_title="Анализ продаж 100k", layout="wide")
st.title("Анализ продаж 100k")
st.caption("Учебные данные · seed 0404 · суммы в тенге")


def read(name):
    return json.loads((BASE / name).read_text(encoding="utf-8"))


if (BASE / "pipeline_error.json").exists():
    error = read("pipeline_error.json")
    st.error(f"Конвейер остановлен на этапе {error['stage']}: {error['reason']}")
    st.stop()
if not (BASE / "summary.json").exists() or not (DATA / "clean_sales.csv").exists():
    st.info("Сначала запустите python days06_11/pipeline.py --mode daily")
    st.stop()

summary = read("summary.json")
df = pd.read_csv(DATA / "clean_sales.csv", parse_dates=["date"])
clients = pd.read_csv(BASE / "customers.csv")
with st.sidebar:
    section = st.radio("Раздел", ["Сводка", "Качество", "Клиенты", "SQL", "Прогноз"])
    st.button("Обновить данные")
    period = st.date_input(
        "Период",
        value=(df.date.min().date(), df.date.max().date()),
        min_value=df.date.min().date(),
        max_value=df.date.max().date(),
    )
    categories = sorted(df.category.unique().tolist())
    chosen = st.multiselect("Категории", categories, default=categories, key="categories")
    st.caption(
        "Источник: data/clean_sales.csv. Фильтры периода и категории относятся к сводке. Сегменты и прогноз рассчитаны на полном периоде."
    )

if section == "Сводка":
    if len(period) != 2:
        st.info("Выберите начало и конец периода")
        st.stop()
    filtered = df.loc[
        df.date.between(pd.Timestamp(period[0]), pd.Timestamp(period[1])) & df.category.isin(chosen)
    ]
    paid = paid_sales(filtered)
    orders = paid.groupby("order_id").revenue.sum()
    cols = st.columns(2) + st.columns(2)
    cols[0].metric("Выручка", f"{paid.revenue.sum():,.0f} ₸")
    cols[1].metric("Оплаченных заказов", len(orders))
    cols[2].metric("Средний чек", f"{orders.mean():,.2f} ₸" if len(orders) else "—")
    cols[3].metric("Строк в выборке", len(filtered))
    st.caption(
        "Возвраты и отмены исключены из выручки. Чек = сумма оплаченных позиций заказа в выбранном срезе."
    )
    if filtered.empty:
        st.info("Нет данных для выбранного периода и категорий")
    elif paid.empty:
        st.info("В выборке нет оплаченных продаж")
    else:
        left, right = st.columns(2)
        monthly = paid.groupby(pd.Grouper(key="date", freq="MS"), as_index=False).revenue.sum()
        with left:
            st.plotly_chart(
                px.line(
                    monthly,
                    x="date",
                    y="revenue",
                    markers=True,
                    title="Выручка по месяцам",
                    labels={"date": "Месяц", "revenue": "Выручка, ₸"},
                ),
                width="stretch",
            )
        category = paid.groupby("category", as_index=False).revenue.sum()
        with right:
            st.plotly_chart(
                px.pie(category, names="category", values="revenue", title="Категории"),
                width="stretch",
            )
        top = paid.groupby("product_id", as_index=False).revenue.sum().nlargest(10, "revenue")
        top["product_id"] = top.product_id.astype(str)
        st.plotly_chart(
            px.bar(
                top,
                x="product_id",
                y="revenue",
                title="Топ 10 товаров",
                labels={"product_id": "ID товара", "revenue": "Выручка, ₸"},
            ),
            width="stretch",
        )
    st.dataframe(filtered.head(1000), hide_index=True)
    st.caption("В таблице показаны первые 1000 строк; CSV содержит всю выбранную выборку.")
    st.download_button(
        "Скачать выбранные продажи",
        filtered.to_csv(index=False).encode("utf-8-sig"),
        file_name="selected_sales.csv",
        mime="text/csv",
    )
elif section == "Качество":
    report = read("cleaning_report.json")
    cols = st.columns(4)
    for col, label, key in zip(
        cols,
        ["Принято", "Карантин", "Дубли", "Входных строк"],
        ["clean", "quarantine", "duplicates", "input"],
    ):
        col.metric(label, report[key])
    st.metric("Доля карантина", f"{report['reject_share']:.2%}")
    st.caption(
        "Доля карантина = отклонённые строки / все входные строки. Причины могут пересекаться."
    )
    st.success("Баланс строк сходится" if report["balance_ok"] else "Ошибка баланса")
    st.dataframe(
        pd.DataFrame(list(report["reasons"].items()), columns=["Причина", "Строк"]), hide_index=True
    )
    st.write(
        f"Выручка до повреждения: {report['revenue_before_corruption']:,.0f} ₸. После очистки: {report['revenue_after_cleaning']:,.0f} ₸."
    )
    st.warning("Часть продаж потеряна при карантине. Очищенная сумма не считается истинной.")
    st.link_button(
        "Отчёт JSON на GitHub",
        "https://github.com/shiin404/data-analytics-practice/blob/main/days06_11/cleaning_report.json",
    )
    st.download_button(
        "Скачать отчёт качества",
        json.dumps(report, ensure_ascii=False, indent=2),
        file_name="cleaning_report.json",
    )
    st.write("Собственная проверка: очищенная выручка не превышает исходную.")
    st.success("Проверка пройдена" if summary["revenue_not_increased"] else "Проверка не пройдена")
elif section == "Клиенты":
    segmentation = read("segmentation_report.json")
    selected = st.multiselect(
        "Сегменты",
        sorted(clients.segment.unique()),
        default=sorted(clients.segment.unique()),
        key="segments",
    )
    selected_clients = clients.loc[clients.segment.isin(selected)]
    st.metric("Клиентов в выборке", len(selected_clients))
    st.metric(
        "Доля повторных клиентов",
        f"{selected_clients.frequency.ge(2).mean():.2%}" if len(selected_clients) else "—",
    )
    st.caption(
        f"Собственная метрика: клиенты с ≥2 заказами / выбранные клиенты. Источник customers.csv; дата наблюдения {segmentation['as_of']}."
    )
    if selected_clients.empty:
        st.info("Нет клиентов в выбранных сегментах")
    else:
        grouped = selected_clients.groupby("segment", as_index=False).agg(
            customers=("customer_id", "size"),
            revenue=("monetary", "sum"),
            orders=("frequency", "sum"),
        )
        grouped["average_order"] = grouped.revenue / grouped.orders
        grouped["revenue_share_pct"] = grouped.revenue / grouped.revenue.sum() * 100
        st.dataframe(grouped, hide_index=True)
        st.plotly_chart(
            px.bar(grouped, x="segment", y="customers", title="Клиенты по сегментам"),
            width="stretch",
        )
        st.plotly_chart(
            px.scatter(
                selected_clients,
                x="recency",
                y="monetary",
                color="segment",
                title="Recency и Monetary",
                labels={"recency": "Дней с покупки", "monetary": "Выручка, ₸"},
            ),
            width="stretch",
        )
    st.caption(
        "Приоритет правил: новые → в зоне риска → постоянные → прочие. Полные правила и сравнение порогов есть в README."
    )
elif section == "SQL":
    st.caption(
        "Источник: benchmark_results.json, локальная SQLite с 1 000 000 строк. Фильтры слева к эксперименту не применяются."
    )
    if (BASE / "benchmark_error.json").exists():
        st.error(read("benchmark_error.json")["reason"])
    elif not (BASE / "benchmark_results.json").exists():
        st.info("Запустите pipeline.py --mode benchmark")
    else:
        report = read("benchmark_results.json")
        table = pd.DataFrame(report["medians_seconds"]).T.rename(
            columns={"before": "До индекса, сек", "after": "После индекса, сек"}
        )
        st.dataframe(table)
        st.metric("Размер базы до индекса", f"{report['database_bytes_before']/1024**2:.2f} МБ")
        st.metric("Размер базы с индексом", f"{report['database_bytes_after']/1024**2:.2f} МБ")
        st.success("Результаты запросов совпали")
        st.json(report["plans"])
        st.write(report["conditions"])
        st.write(report["tradeoff"])
elif section == "Прогноз":
    report = read("forecast_results.json")
    test = pd.read_csv(BASE / "forecast_test.csv", parse_dates=["date"])
    st.warning(
        "Синтетические данные. Прогноз на один день вперёд с ежедневным обновлением факта, не прогноз месяца."
    )
    cols = st.columns(3)
    for col, key in zip(cols, ["lag7", "mean7", "mean14"]):
        col.metric("MAE " + key, f"{report['mae_tenge'][key]:,.2f} ₸")
    st.plotly_chart(
        px.line(
            test,
            x="date",
            y=["actual", "lag7", "mean7", "mean14"],
            title="Факт и прогнозы последних 30 дней",
            labels={"date": "Дата", "value": "Выручка, ₸", "variable": "Ряд"},
        ),
        width="stretch",
    )
    st.metric("Оценка на " + report["next_date"], f"{report['next_day_selected']:,.2f} ₸")
    st.write(
        "Выбранная модель:",
        report["selected_model"],
        "; окно по валидации:",
        report["rolling_window_selected"],
    )
    st.caption(
        "Источник: forecast_test.csv. MAE — средняя абсолютная ошибка в тенге; период теста фиксирован, 30 дней."
    )
    st.caption(report["limitations"])
    st.dataframe(test, hide_index=True)
