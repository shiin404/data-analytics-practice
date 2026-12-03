"""Загрузка миллиона строк пакетами."""

import os
import sqlite3
from contextlib import closing
import pandas as pd
from common import BASE, DATA, config, write_json


def main():
    cfg = config()
    target = DATA / "shop_large.db"
    temporary = DATA / "shop_large.db.tmp"
    if temporary.exists():
        temporary.unlink()
    count = 0
    csv_revenue = 0
    with closing(sqlite3.connect(temporary)) as conn, conn:
        conn.execute("""CREATE TABLE sales_large (
            sale_id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL, customer_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL, date TEXT NOT NULL, category TEXT NOT NULL,
            quantity INTEGER NOT NULL CHECK(quantity>0), price INTEGER NOT NULL CHECK(price>=0), status TEXT NOT NULL
        )""")
        for chunk in pd.read_csv(DATA / "sales_1m.csv", chunksize=cfg["batch_size"]):
            assert chunk.date.between("2025-01-01", "2025-12-31").all()
            chunk.to_sql("sales_large", conn, if_exists="append", index=False, chunksize=1000)
            count += len(chunk)
            paid = chunk.loc[chunk.status.eq("paid")]
            csv_revenue += int((paid.price * paid.quantity).sum())
        sql_count, unique_count, sql_revenue = conn.execute(
            "SELECT COUNT(*), COUNT(DISTINCT sale_id), SUM(CASE WHEN status='paid' THEN price*quantity ELSE 0 END) FROM sales_large"
        ).fetchone()
        low, high = conn.execute("SELECT MIN(sale_id),MAX(sale_id) FROM sales_large").fetchone()
        assert count == sql_count == unique_count == cfg["benchmark_rows"]
        assert low == 1 and high == count and csv_revenue == sql_revenue
    os.replace(temporary, target)
    report = {
        "rows": count,
        "unique_sale_ids": unique_count,
        "csv_paid_revenue": csv_revenue,
        "sql_paid_revenue": sql_revenue,
        "equal": True,
        "batch_size": cfg["batch_size"],
    }
    write_json(report, BASE / "million_validation.json")
    print(report)


if __name__ == "__main__":
    main()
