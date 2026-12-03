"""Анализ набора 100k."""

import pandas as pd
from common import BASE, DATA, config, paid_sales, atomic_csv, write_json, chart


def analyze(frame):
    paid = paid_sales(frame)
    orders = paid.groupby("order_id").revenue.sum()
    monthly = (
        paid.groupby(pd.Grouper(key="date", freq="MS"))
        .revenue.sum()
        .reindex(pd.date_range("2025-01-01", "2025-12-01", freq="MS"), fill_value=0)
    )
    first, last = float(monthly.iloc[:3].sum()), float(monthly.iloc[-3:].sum())
    report = {
        "rows": len(frame),
        "orders": int(frame.order_id.nunique()),
        "customers": int(frame.customer_id.nunique()),
        "paid_orders": len(orders),
        "return_row_share": float(frame.status.eq("returned").mean()),
        "return_order_share": float(frame.drop_duplicates("order_id").status.eq("returned").mean()),
        "revenue": float(orders.sum()),
        "average_order": float(orders.mean()),
        "first_three_months": first,
        "last_three_months": last,
        "change_pct": (last / first - 1) * 100,
    }
    assert abs(monthly.sum() - orders.sum()) < 0.01
    return report, paid, orders, monthly


def main():
    cfg = config()
    frame = pd.read_csv(DATA / "sales_100k.csv", parse_dates=["date"])
    assert len(frame) == cfg["rows"] and frame.sale_id.is_unique
    assert frame.groupby("order_id").customer_id.nunique().max() == 1
    assert frame.groupby("order_id").date.nunique().max() == 1
    report, paid, orders, monthly = analyze(frame)
    write_json(report, BASE / "day06_results.json")
    atomic_csv(monthly.rename("revenue").rename_axis("month").reset_index(), BASE / "monthly.csv")
    chart(monthly.rename_axis("Месяц"), "day06_monthly.png", "Выручка по месяцам", kind="line")
    chart(
        paid.groupby("product_id").revenue.sum().nlargest(10), "day06_top10.png", "Топ 10 товаров"
    )
    chart(
        paid.groupby("category").revenue.sum(), "day06_categories.png", "Доли категорий", kind="pie"
    )
    chart(
        orders,
        "day06_checks.png",
        "Распределение оплаченных чеков",
        ylabel="Число заказов",
        kind="hist",
    )
    print(report)


if __name__ == "__main__":
    main()
