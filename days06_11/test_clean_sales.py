import tempfile
import unittest
from pathlib import Path
import pandas as pd
from clean_sales import clean_frame
from generate_sales import generate
from common import digest
from forecast import forecasts
from segment import segment_sales


def sample():
    return pd.DataFrame(
        [
            [1, 10, 100, 1, "2025-01-01", "Электроника", 2, 100, "paid"],
            [2, 10, 100, 2, "2025-01-01", "Электроника", 1, 200, "paid"],
            [3, 11, 101, 6, "2025-01-02", "Книги", 3, 50, "returned"],
        ],
        columns=[
            "sale_id",
            "order_id",
            "customer_id",
            "product_id",
            "date",
            "category",
            "quantity",
            "price",
            "status",
        ],
    )


class CleaningTests(unittest.TestCase):
    def test_idempotence_and_order_rows(self):
        cleaned, _, r = clean_frame(sample())
        again, _, _ = clean_frame(cleaned)
        pd.testing.assert_frame_equal(cleaned, again)
        self.assertEqual(r["clean"], 3)
        self.assertTrue(cleaned.sale_id.is_unique)
        self.assertTrue(cleaned.price.ge(0).all())
        self.assertTrue(cleaned.quantity.gt(0).all())
        clients, groups, _ = segment_sales(cleaned)
        self.assertEqual(clients.frequency.iloc[0], 1)  # Две позиции — один заказ.
        self.assertEqual(clients.monetary.sum(), 400)  # Возврат не входит в выручку.

    def test_duplicate_and_quarantine_balance(self):
        frame = pd.concat([sample(), sample().iloc[[0]]], ignore_index=True)
        frame.loc[1, "quantity"] = -2
        clean, audit, r = clean_frame(frame)
        self.assertEqual((r["input"], r["clean"], r["duplicates"], r["quarantine"]), (4, 2, 1, 1))
        self.assertTrue(r["balance_ok"])
        self.assertEqual(audit.reasons.iloc[1], "invalid_quantity")

    def test_normalization_and_invalid_numbers(self):
        frame = sample().astype("string")
        frame.loc[0, "price"] = " 100,50 "
        frame.loc[0, "status"] = " PAID "
        frame.loc[0, "category"] = " электроника "
        frame.loc[2, "price"] = "не число"
        clean, _, r = clean_frame(frame)
        self.assertEqual(clean.price.iloc[0], 100.5)
        self.assertEqual(clean.status.iloc[0], "paid")
        self.assertEqual(r["quarantine"], 1)
        self.assertEqual(r["reasons"]["invalid_price"], 1)

    def test_conflicting_duplicate_is_not_silently_kept(self):
        frame = pd.concat([sample(), sample().iloc[[0]]], ignore_index=True)
        frame.loc[3, "price"] = 999
        _, audit, r = clean_frame(frame)
        self.assertEqual(r["duplicates"], 0)
        self.assertEqual(r["reasons"]["conflicting_sale_id"], 2)
        self.assertEqual(audit.outcome.iloc[0], "quarantine")

    def test_order_customer_conflict(self):
        frame = sample()
        frame.loc[1, "customer_id"] = 999
        _, _, r = clean_frame(frame)
        self.assertEqual(r["reasons"]["inconsistent_order"], 2)

    def test_own_unknown_product_rule(self):
        frame = sample()
        frame.loc[0, "product_id"] = 999999
        _, _, r = clean_frame(frame)
        self.assertEqual(r["reasons"]["unknown_product"], 1)

    def test_generator_reproducible_and_does_not_replace_raw(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sales.csv"
            generate(path, 1000, 404, 200)
            first = digest(path)
            generate(path, 1000, 404, 200)
            self.assertEqual(first, digest(path))
            with self.assertRaises(ValueError):
                generate(path, 1000, 405, 200)
            self.assertEqual(first, digest(path))
            frame = pd.read_csv(path)
            self.assertEqual(len(frame), 1000)
            self.assertTrue(frame.sale_id.is_unique)
            self.assertEqual(frame.groupby("order_id").customer_id.nunique().max(), 1)
            self.assertEqual(frame.groupby("order_id").date.nunique().max(), 1)

    def test_forecast_has_no_current_or_future_leakage(self):
        dates = pd.date_range("2025-01-01", periods=100)
        daily = pd.Series(range(100), index=dates, dtype=float)
        original = forecasts(daily)
        daily.iloc[70:] = 999999
        changed = forecasts(daily)
        for model in ["lag7", "mean7", "mean14"]:
            self.assertEqual(original[model].iloc[70], changed[model].iloc[70])
            pd.testing.assert_series_equal(original[model].iloc[:71], changed[model].iloc[:71])


if __name__ == "__main__":
    unittest.main(verbosity=2)
