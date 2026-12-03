"""Пути и общие функции."""

import hashlib
import json
import os
from pathlib import Path
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
CATEGORIES = ["Электроника", "Книги", "Дом", "Спорт"]
CATALOG = {i: CATEGORIES[(i - 1) // 5] for i in range(1, 21)}
COLUMNS = [
    "sale_id",
    "order_id",
    "customer_id",
    "product_id",
    "date",
    "category",
    "quantity",
    "price",
    "status",
]


def config():
    result = json.loads((BASE / "config.json").read_text(encoding="utf-8"))
    seed = result["seed"]
    if not isinstance(seed, int) or isinstance(seed, bool) or not 0 <= seed <= 9999:
        raise ValueError("Укажите в config.json seed от 0 до 9999: четыре цифры по условию дня 6")
    return result


def atomic_csv(df, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    df.to_csv(temporary, index=False, encoding="utf-8", date_format="%Y-%m-%d")
    os.replace(temporary, path)


def write_json(value, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8"
    )
    os.replace(temporary, path)


def digest(path):
    result = hashlib.sha256()
    with open(path, "rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def preserve_raw(temporary, target):
    target = Path(target)
    if target.exists():
        if digest(temporary) != digest(target):
            Path(temporary).unlink()
            raise ValueError(
                f"Исходник {target.name} уже существует с другими данными; он не перезаписан"
            )
        Path(temporary).unlink()
    else:
        os.replace(temporary, target)


def load_clean():
    return pd.read_csv(DATA / "clean_sales.csv", parse_dates=["date"])


def paid_sales(frame):
    result = frame.loc[frame.status.eq("paid")].copy()
    result["revenue"] = result.price * result.quantity
    return result


def chart(series, name, title, ylabel="Выручка, ₸", kind="bar"):
    fig, ax = plt.subplots(figsize=(10, 4.5))
    if kind == "pie":
        series.plot.pie(ax=ax, autopct="%1.1f%%", ylabel="", startangle=90)
    else:
        series.plot(ax=ax, kind=kind, color="#2563eb", rot=35, grid=True)
        ax.set_ylabel(ylabel)
        ax.grid(alpha=0.2)
    ax.set_title(title)
    fig.tight_layout()
    fig.savefig(BASE / name, dpi=130)
    plt.close(fig)
