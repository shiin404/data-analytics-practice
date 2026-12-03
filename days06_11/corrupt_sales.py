"""Добавление ошибок в копию данных."""

import numpy as np
import pandas as pd
from common import DATA, BASE, config, preserve_raw, write_json


def corrupt(frame, seed):
    raw = frame.astype("string").copy()
    rng = np.random.default_rng(seed)
    per_type = max(1, len(raw) // 250)
    indices = rng.choice(len(raw), size=per_type * 9, replace=False)
    groups = np.split(indices, 9)
    raw.loc[groups[0], "customer_id"] = ""
    raw.loc[groups[1], "date"] = "не дата"
    raw.loc[groups[2], "price"] = "-100"
    raw.loc[groups[3], "status"] = "unknown"
    raw.loc[groups[4], "quantity"] = "много"
    raw.loc[groups[5], "product_id"] = "999999"  # Собственный тип: неизвестный товар.
    raw.loc[groups[6], "status"] = " PAID "
    # Сохраняем исходный статус при добавлении пробелов и смене регистра.
    raw.loc[groups[6], "status"] = (
        frame.loc[groups[6], "status"].str.upper().map(lambda s: " " + s + " ")
    )
    raw.loc[groups[7], "price"] = raw.loc[groups[7], "price"].map(lambda s: s + ",00")
    duplicate_rows = raw.iloc[groups[8]].copy()
    return pd.concat([raw, duplicate_rows], ignore_index=True), {
        "modified_original_rows": per_type * 8,
        "appended_duplicates": per_type,
        "original_rows": len(frame),
        "corrupted_input_rows": len(raw) + per_type,
        "types": [
            "empty_customer",
            "invalid_date",
            "negative_price",
            "unknown_status",
            "invalid_quantity",
            "unknown_product",
            "status_spaces_case",
            "decimal_comma",
        ],
    }


if __name__ == "__main__":
    cfg = config()
    frame = pd.read_csv(DATA / "sales_100k.csv")
    raw, report = corrupt(frame, cfg["seed"])
    temporary = DATA / "sales_corrupted.csv.tmp"
    raw.to_csv(temporary, index=False)
    preserve_raw(temporary, DATA / "sales_corrupted.csv")
    write_json(report, BASE / "corruption.json")
    print(report)
