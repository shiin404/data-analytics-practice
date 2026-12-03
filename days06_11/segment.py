"""Разделение клиентов на группы."""

import pandas as pd
import matplotlib.pyplot as plt
from common import BASE, config, load_clean, paid_sales, atomic_csv, write_json, chart


def segment_sales(frame, risk_days=90):
    paid = paid_sales(frame)
    as_of = frame.date.max().normalize() + pd.Timedelta(days=1)
    orders = paid.groupby(["customer_id", "order_id"], as_index=False).agg(
        date=("date", "max"), amount=("revenue", "sum")
    )
    rfm = orders.groupby("customer_id").agg(
        first=("date", "min"),
        last=("date", "max"),
        frequency=("order_id", "nunique"),
        monetary=("amount", "sum"),
    )
    rfm["recency"] = (as_of - rfm["last"]).dt.days
    rfm["segment"] = "Прочие"
    rfm.loc[rfm.frequency.ge(3), "segment"] = "Постоянные"
    rfm.loc[rfm.recency.gt(risk_days) & rfm.frequency.ge(2), "segment"] = "В зоне риска"
    rfm.loc[(as_of - rfm["first"]).dt.days.le(30), "segment"] = "Новые"
    rfm = rfm.reset_index()
    grouped = (
        rfm.groupby("segment")
        .agg(
            customers=("customer_id", "size"),
            revenue=("monetary", "sum"),
            orders=("frequency", "sum"),
        )
        .reset_index()
    )
    grouped["average_order"] = grouped.revenue / grouped.orders
    grouped["revenue_share_pct"] = grouped.revenue / grouped.revenue.sum() * 100
    assert rfm.customer_id.is_unique
    assert abs(rfm.monetary.sum() - paid.revenue.sum()) < 0.01
    assert abs(grouped.revenue_share_pct.sum() - 100) < 1e-8
    return rfm, grouped, as_of


def main():
    cfg, frame = config(), load_clean()
    rfm, grouped, as_of = segment_sales(frame, cfg["risk_days"])
    comparison = []
    for threshold in [cfg["risk_days"], cfg["risk_compare_days"]]:
        alternative, _, _ = segment_sales(frame, threshold)
        comparison.append(
            {
                "risk_days": threshold,
                "risk_customers": int(alternative.segment.eq("В зоне риска").sum()),
            }
        )
    report = {
        "as_of": as_of.strftime("%Y-%m-%d"),
        "risk_days": cfg["risk_days"],
        "comparison": comparison,
        "segments": {str(r.segment): int(r.customers) for r in grouped.itertuples()},
        "repeat_customer_share": float(rfm.frequency.ge(2).mean()),
        "choice": "90 дней дают более ранний сигнал, чем 120; на синтетических данных нельзя доказать коммерческую оптимальность порога.",
    }
    atomic_csv(rfm, BASE / "customers.csv")
    atomic_csv(grouped, BASE / "segments.csv")
    write_json(report, BASE / "segmentation_report.json")
    chart(
        grouped.set_index("segment").customers,
        "day08_segments.png",
        "Клиенты по сегментам",
        "Число клиентов",
    )
    fig, ax = plt.subplots(figsize=(10, 4.5))
    for name, group in rfm.groupby("segment"):
        ax.scatter(group.recency, group.monetary, s=8, alpha=0.35, label=name)
    ax.set(
        xlabel="Дней после последней покупки",
        ylabel="Выручка клиента, ₸",
        title="Recency и Monetary",
    )
    ax.legend()
    fig.tight_layout()
    fig.savefig(BASE / "day08_rfm.png", dpi=130)
    plt.close(fig)
    print(report)


if __name__ == "__main__":
    main()
