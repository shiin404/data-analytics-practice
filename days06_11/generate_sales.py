"""Генерация учебных продаж."""

import argparse
import numpy as np
import pandas as pd
from common import DATA, CATALOG, config, preserve_raw


def generate(path, n, seed, batch_size=50000):
    if n <= 0 or batch_size <= 0 or batch_size % 2:
        raise ValueError("Число строк положительное, размер пакета положительный и чётный")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    rng = np.random.default_rng(seed)
    for offset in range(0, n, batch_size):
        size = min(batch_size, n - offset)
        orders = (size + 1) // 2
        order_ids = np.repeat(np.arange(offset // 2 + 1, offset // 2 + orders + 1), 2)[:size]
        customers = np.repeat(rng.integers(1, 12001, orders), 2)[:size]
        dates = np.repeat(rng.integers(0, 365, orders), 2)[:size]
        statuses = np.repeat(
            rng.choice(["paid", "returned", "cancelled"], orders, p=[0.90, 0.06, 0.04]), 2
        )[:size]
        products = rng.integers(1, 21, size)
        frame = pd.DataFrame(
            {
                "sale_id": np.arange(offset + 1, offset + size + 1),
                "order_id": order_ids,
                "customer_id": customers,
                "product_id": products,
                "date": pd.Timestamp("2025-01-01") + pd.to_timedelta(dates, unit="D"),
                "category": [CATALOG[int(i)] for i in products],
                "quantity": rng.integers(1, 6, size),
                "price": rng.integers(500, 60001, size),
                "status": statuses,
            }
        )
        frame.to_csv(
            temporary,
            index=False,
            mode="w" if offset == 0 else "a",
            header=offset == 0,
            date_format="%Y-%m-%d",
        )
    preserve_raw(temporary, path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--million", action="store_true")
    args = parser.parse_args()
    cfg = config()
    n = cfg["benchmark_rows"] if args.million else cfg["rows"]
    generate(
        DATA / ("sales_1m.csv" if args.million else "sales_100k.csv"),
        n,
        cfg["seed"],
        cfg["batch_size"],
    )
    print(f"Готово: {n} строк, seed={cfg['seed']}")
