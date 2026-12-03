"""Загрузка очищенных продаж в SQLite."""

import os
import sqlite3
from contextlib import closing
from common import DATA, load_clean


def main():
    clean = load_clean()
    clean["date"] = clean.date.dt.strftime("%Y-%m-%d")
    temporary = DATA / "shop_clean.db.tmp"
    if temporary.exists():
        temporary.unlink()
    with closing(sqlite3.connect(temporary)) as conn, conn:
        clean.to_sql("sales", conn, index=False, if_exists="replace", chunksize=1000)
        conn.execute("CREATE UNIQUE INDEX unique_sale_id ON sales(sale_id)")
        actual = conn.execute("SELECT COUNT(*),COUNT(DISTINCT sale_id) FROM sales").fetchone()
        assert actual == (len(clean), len(clean))
    os.replace(temporary, DATA / "shop_clean.db")
    print({"loaded_rows": len(clean)})


if __name__ == "__main__":
    main()
