"""Запуск этапов по порядку."""

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from time import perf_counter
from pathlib import Path
import pandas as pd
from common import BASE, DATA, config, digest, write_json, load_clean, paid_sales


def read(name):
    return json.loads((BASE / name).read_text(encoding="utf-8"))


def validate_daily(cfg):
    original = pd.read_csv(DATA / "sales_100k.csv")
    clean = load_clean()
    report = read("cleaning_report.json")
    assert len(original) == cfg["rows"] and original.sale_id.is_unique
    assert len(clean) == report["clean"] and clean.sale_id.is_unique
    assert report["input"] == report["clean"] + report["duplicates"] + report["quarantine"]
    assert clean.groupby("order_id").customer_id.nunique().max() == 1
    assert clean.groupby("order_id").date.nunique().max() == 1
    assert clean.groupby("order_id").status.nunique().max() == 1
    clean_revenue = float(paid_sales(clean).revenue.sum())
    original_revenue = float(paid_sales(original).revenue.sum())
    # Проверяем, что выручка не выросла после очистки.
    if clean_revenue > original_revenue + 0.01:
        raise ValueError("Очищенная выручка превысила исходную")
    customers = pd.read_csv(BASE / "customers.csv")
    assert customers.customer_id.is_unique and abs(customers.monetary.sum() - clean_revenue) < 0.01
    prediction = pd.read_csv(BASE / "forecast_test.csv")
    assert len(prediction) == 30 and prediction.notna().all().all()
    return {
        "raw_rows": len(original),
        "clean_rows": len(clean),
        "duplicates": report["duplicates"],
        "quarantine": report["quarantine"],
        "revenue": clean_revenue,
        "raw_revenue": original_revenue,
        "revenue_not_increased": True,
        "raw_sha256": digest(DATA / "sales_100k.csv"),
        "clean_sha256": digest(DATA / "clean_sales.csv"),
        "segments": read("segmentation_report.json")["segments"],
        "repeat_customer_share": read("segmentation_report.json")["repeat_customer_share"],
        "mae_tenge": read("forecast_results.json")["mae_tenge"],
    }


def run(mode):
    started = datetime.now(timezone.utc).isoformat()
    cfg = {}
    log = []
    if mode == "daily":
        (BASE / "summary.json").unlink(missing_ok=True)
        steps = [
            ["generate_sales.py"],
            ["analyze_sales.py"],
            ["corrupt_sales.py"],
            ["clean_sales.py"],
            ["load_clean_db.py"],
            ["segment.py"],
            ["forecast.py"],
        ]
    else:
        (BASE / "benchmark_results.json").unlink(missing_ok=True)
        steps = [["generate_sales.py", "--million"], ["load_million.py"], ["benchmark.py"]]
    error_path = BASE / ("pipeline_error.json" if mode == "daily" else "benchmark_error.json")
    error_path.unlink(missing_ok=True)
    stage = "config"
    try:
        cfg = config()
        for command in steps:
            stage = command[0]
            clock = perf_counter()
            result = subprocess.run(
                [sys.executable, str(BASE / command[0]), *command[1:]],
                cwd=BASE,
                text=True,
                capture_output=True,
                encoding="utf-8",
            )
            log.append(
                {
                    "stage": stage,
                    "seconds": round(perf_counter() - clock, 4),
                    "status": "ok" if result.returncode == 0 else "failed",
                    "output": result.stdout[-1200:],
                }
            )
            write_json(
                {"started_utc": started, "mode": mode, "seed": cfg["seed"], "stages": log},
                BASE / (mode + "_log.json"),
            )
            if result.returncode:
                raise RuntimeError(result.stderr[-3000:] or result.stdout[-3000:])
            print(stage, "OK", log[-1]["seconds"], "сек", flush=True)
        if mode == "daily":
            stage = "validate_daily"
            metrics = validate_daily(cfg)
            previous = BASE / "daily_reproducibility.json"
            old = json.loads(previous.read_text(encoding="utf-8")) if previous.exists() else None
            same = bool(old and old["seed"] == cfg["seed"] and old["metrics"] == metrics)
            evidence = {
                "seed": cfg["seed"],
                "metrics": metrics,
                "same_as_previous": same,
                "matching_runs": old["matching_runs"] + 1 if same else 1,
                "started_utc": started,
            }
            write_json(evidence, previous)
            charts = sorted(p.name for p in BASE.glob("day*.png"))
            if len(charts) < 9:
                raise ValueError("Не все графики созданы")
            write_json(
                {
                    "started_utc": started,
                    "seed": cfg["seed"],
                    "mode": mode,
                    "status": "ok",
                    **metrics,
                    "loss_revenue": metrics["raw_revenue"] - metrics["revenue"],
                    "charts": charts,
                    "sources": {
                        "sales": "data/clean_sales.csv",
                        "quality": "cleaning_report.json",
                        "segments": "customers.csv",
                        "forecast": "forecast_test.csv",
                    },
                    "individual_metric": "Доля клиентов с 2 и более оплаченными заказами",
                    "individual_check": "Очищенная выручка не превышает исходную",
                },
                BASE / "summary.json",
            )
    except Exception as error:
        write_json(
            {
                "started_utc": started,
                "mode": mode,
                "stage": stage,
                "status": "failed",
                "reason": str(error),
            },
            error_path,
        )
        raise SystemExit(f"Ошибка этапа {stage}: {error}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["daily", "benchmark"], required=True)
    run(parser.parse_args().mode)
