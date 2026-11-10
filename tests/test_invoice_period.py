import unittest
from datetime import date, timedelta

from filoz_time_tracking.create_invoice_tab import _period_cell_formulas
from filoz_time_tracking.invoice_period import invoice_period, parse_invoice, toku_key


class InvoicePeriodTests(unittest.TestCase):
    def test_invoice_period(self):
        cases = [
            ((2026, 1), date(2025, 12, 10), date(2026, 1, 9), True),
            ((2026, 11), date(2026, 10, 10), date(2026, 11, 9), True),
            ((2026, 12), date(2026, 11, 10), date(2026, 11, 30), False),
            ((2027, 1), date(2026, 12, 1), date(2026, 12, 31), False),
            ((2027, 3), date(2027, 2, 1), date(2027, 2, 28), False),
        ]
        for label, start, end, legacy in cases:
            with self.subTest(label=label):
                period = invoice_period(*label)
                self.assertEqual((period.start, period.end, period.legacy), (start, end, legacy))

    def test_toku_key(self):
        cases = [
            (date(2026, 11, 9), "2026-11"),
            (date(2026, 11, 10), "2026-12"),
            (date(2026, 11, 30), "2026-12"),
            (date(2026, 12, 1), "2027-01"),
            (date(2026, 12, 31), "2027-01"),
            (date(2027, 1, 15), "2027-02"),
        ]
        for day, key in cases:
            with self.subTest(day=day):
                self.assertEqual(toku_key(day), key)

    def test_every_billed_day_maps_to_its_label(self):
        for label in [(2026, 12), (2027, 1), (2027, 6)]:
            period = invoice_period(*label)
            day = period.start
            while day <= period.end:
                self.assertEqual(toku_key(day), f"{label[0]}-{label[1]:02d}")
                day += timedelta(days=1)

    def test_parse_invoice_rejects_bad_input(self):
        for bad in ("2026-13", "nope"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse_invoice(bad)

    def test_cell_formulas(self):
        self.assertEqual(_period_cell_formulas(2026, 11)[0], "=B10+8")
        b11, b12 = _period_cell_formulas(2026, 12)
        self.assertEqual(b11, "=B10-1")
        self.assertIn("DATE(2026,11,10)", b12)
        b11, b12 = _period_cell_formulas(2027, 1)
        self.assertEqual(b11, "=B10-1")
        self.assertIn("DATE(YEAR(B11),MONTH(B11),1)", b12)


if __name__ == "__main__":
    unittest.main()
