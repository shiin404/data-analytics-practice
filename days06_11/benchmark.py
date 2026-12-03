"""Замеры запросов до и после индекса."""

import sqlite3
import statistics
from contextlib import closing
from time import perf_counter
import pandas as pd
from common import BASE, DATA, config, write_json, atomic_csv


def main():
    cfg = config()
    rows = []
    plans = {}
    results = {}
    query = "SELECT category,SUM(price*quantity) AS revenue FROM sales_large WHERE status='paid' AND date>=? {} GROUP BY category ORDER BY revenue DESC"
    queries = {
        "half_year": (query.format(""), ("2025-07-01",)),
        "seven_days": (query.format("AND date<?"), (cfg["short_start"], cfg["short_end"])),
    }
    with closing(sqlite3.connect(DATA / "shop_large.db")) as conn, conn:
        conn.execute("DROP INDEX IF EXISTS idx_sales_status_date")
        conn.commit()
        size_before = (DATA / "shop_large.db").stat().st_size
        for phase in ["before", "after"]:
            if phase == "after":
                started = perf_counter()
                conn.execute("CREATE INDEX idx_sales_status_date ON sales_large(status,date)")
                conn.commit()
                build_seconds = perf_counter() - started
            for name, (sql, params) in queries.items():
                plans[name + "_" + phase] = [
                    list(row) for row in conn.execute("EXPLAIN QUERY PLAN " + sql, params)
                ]
                current = conn.execute(
                    sql, params
                ).fetchall()  # Один прогрев перед пятью измерениями.
                if phase == "before":
                    results[name] = current
                else:
                    assert current == results[name]
                for repetition in range(1, 6):
                    started = perf_counter()
                    actual = conn.execute(sql, params).fetchall()
                    elapsed = perf_counter() - started
                    assert actual == results[name]
                    rows.append(
                        {"query": name, "phase": phase, "run": repetition, "seconds": elapsed}
                    )
        size_after = (DATA / "shop_large.db").stat().st_size
    medians = {
        name: {
            phase: statistics.median(
                r["seconds"] for r in rows if r["query"] == name and r["phase"] == phase
            )
            for phase in ["before", "after"]
        }
        for name in queries
    }
    report = {
        "seed": cfg["seed"],
        "rows": cfg["benchmark_rows"],
        "period": [cfg["short_start"], cfg["short_end"]],
        "medians_seconds": medians,
        "plans": plans,
        "database_bytes_before": size_before,
        "database_bytes_after": size_after,
        "index_build_seconds": build_seconds,
        "results_equal": True,
        "conditions": "Локальная SQLite, одно соединение, один прогрев, пять запусков. Кэш ОС не очищался. Индекс строится вне измерения SELECT.",
        "tradeoff": "Индекс требует места и обновления при вставках. Низкая селективность широкого периода может замедлить чтение.",
    }
    atomic_csv(pd.DataFrame(rows), BASE / "benchmark_times.csv")
    write_json(report, BASE / "benchmark_results.json")
    print(medians)


if __name__ == "__main__":
    main()
