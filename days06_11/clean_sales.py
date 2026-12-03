"""Очистка данных и запись причин отклонения."""

import numpy as np
import pandas as pd
from common import BASE, DATA, CATALOG, COLUMNS, atomic_csv, write_json, paid_sales


def clean_frame(raw):
    raw = raw.copy().reset_index(drop=True)
    raw.columns = raw.columns.str.strip().str.lower()
    if set(COLUMNS) != set(raw.columns):
        raise ValueError("CSV должен содержать все девять полей продажи")
    parsed = raw[COLUMNS].astype("string").copy()
    reasons = [[] for _ in range(len(raw))]

    def reject(mask, reason):
        for index in np.flatnonzero(mask.fillna(True).to_numpy(dtype=bool)):
            reasons[index].append(reason)

    for col in ["sale_id", "order_id", "customer_id", "product_id", "quantity"]:
        parsed[col] = pd.to_numeric(parsed[col].str.strip(), errors="coerce")
        reject(parsed[col].isna() | parsed[col].le(0) | parsed[col].mod(1).ne(0), "invalid_" + col)
    parsed["price"] = pd.to_numeric(
        parsed["price"].str.strip().str.replace(",", ".", regex=False), errors="coerce"
    )
    reject(parsed.price.isna() | ~np.isfinite(parsed.price.astype(float)), "invalid_price")
    reject(parsed.price.lt(0), "negative_price")
    parsed["date"] = pd.to_datetime(parsed.date.str.strip(), format="%Y-%m-%d", errors="coerce")
    reject(parsed.date.isna() | ~parsed.date.between("2025-01-01", "2025-12-31"), "invalid_date")
    parsed["status"] = parsed.status.str.strip().str.lower()
    reject(~parsed.status.isin(["paid", "returned", "cancelled"]), "unknown_status")
    parsed["category"] = (
        parsed.category.str.strip()
        .str.casefold()
        .map({x.casefold(): x for x in set(CATALOG.values())})
    )
    reject(~parsed.product_id.isin(CATALOG), "unknown_product")
    reject(
        parsed.category.isna() | parsed.category.ne(parsed.product_id.map(CATALOG)),
        "category_mismatch",
    )
    valid = pd.Series([not r for r in reasons], index=raw.index)
    candidates = parsed.loc[valid]
    conflicts = candidates.groupby("sale_id")[COLUMNS[1:]].nunique(dropna=False).max(axis=1)
    conflict_ids = conflicts[conflicts.gt(1)].index
    reject(valid & parsed.sale_id.isin(conflict_ids), "conflicting_sale_id")
    valid = pd.Series([not r for r in reasons], index=raw.index)
    candidates = parsed.loc[valid]
    order_conflicts = (
        candidates.groupby("order_id")[["customer_id", "date", "status"]]
        .nunique(dropna=False)
        .max(axis=1)
    )
    reject(
        valid & parsed.order_id.isin(order_conflicts[order_conflicts.gt(1)].index),
        "inconsistent_order",
    )
    valid = pd.Series([not r for r in reasons], index=raw.index)
    duplicate = pd.Series(False, index=raw.index)
    duplicate.loc[valid] = parsed.loc[valid].duplicated("sale_id", keep="first")
    clean = parsed.loc[valid & ~duplicate].copy()
    for col in ["sale_id", "order_id", "customer_id", "product_id", "quantity"]:
        clean[col] = clean[col].astype("int64")
    clean["price"] = clean.price.astype("float64")
    audit = raw.copy()
    audit.insert(0, "source_row", np.arange(2, len(raw) + 2))
    audit["outcome"] = np.where(~valid, "quarantine", np.where(duplicate, "duplicate", "clean"))
    audit["reasons"] = [";".join(r) for r in reasons]
    audit.loc[duplicate, "reasons"] = "duplicate_sale_id"
    counts = (
        pd.Series([reason for row in reasons for reason in row], dtype="string")
        .value_counts()
        .to_dict()
    )
    report = {
        "input": len(raw),
        "clean": len(clean),
        "duplicates": int(duplicate.sum()),
        "quarantine": int((~valid).sum()),
        "reasons": {str(k): int(v) for k, v in counts.items()},
        "reject_share": float((~valid).mean()),
        "balance_ok": len(raw) == len(clean) + int(duplicate.sum()) + int((~valid).sum()),
    }
    assert report["balance_ok"] and clean.sale_id.is_unique
    return clean, audit, report


def main():
    source = DATA / "sales_corrupted.csv"
    raw = pd.read_csv(source, dtype="string")
    clean, audit, report = clean_frame(raw)
    original = pd.read_csv(DATA / "sales_100k.csv")
    before = float(paid_sales(original).revenue.sum())
    after = float(paid_sales(clean).revenue.sum())
    report.update(
        {
            "revenue_before_corruption": before,
            "revenue_after_cleaning": after,
            "lost_revenue": before - after,
            "loss_note": "Карантин исключает недостоверные строки. Очищенная выручка не объявляется истинной.",
        }
    )
    atomic_csv(clean, DATA / "clean_sales.csv")
    atomic_csv(audit, DATA / "row_outcomes.csv")
    atomic_csv(audit.loc[audit.outcome.eq("quarantine")], BASE / "quarantine.csv")
    atomic_csv(audit.loc[audit.outcome.eq("duplicate")], BASE / "duplicates.csv")
    write_json(report, BASE / "cleaning_report.json")
    print(report)


if __name__ == "__main__":
    main()
