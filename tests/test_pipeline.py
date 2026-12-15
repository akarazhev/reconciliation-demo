"""End-to-end checks over the databases ./run.sh leaves behind; skipped before the first run."""
import csv
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).resolve().parents[1]


def datasets():
    with (ROOT / "dbt" / "seeds" / "datasets.csv").open(encoding="utf-8", newline="") as f:
        return [r["dataset"] for r in csv.DictReader(f)]


def connect(dataset):
    db = ROOT / "data" / dataset / "recon.duckdb"
    if not db.exists():
        pytest.skip("run ./run.sh first")
    return duckdb.connect(str(db), read_only=True)


@pytest.mark.parametrize("dataset", datasets())
def test_pipeline_found_exactly_what_was_planted(dataset):
    con = connect(dataset)
    found = con.execute("select level, cause, key, kind, difference from main.discrepancies").fetchall()
    with (ROOT / "data" / dataset / "truth.csv").open(encoding="utf-8", newline="") as f:
        planted = [(r["level"], r["cause"], r["key"], r["kind"], Decimal(r["difference"])) for r in csv.DictReader(f)]
    assert sorted(found) == sorted(planted)


def test_ozon_amounts_parse_exactly():
    con = connect("ozon_seller")
    total_db = con.execute("select sum(amount) from main.stg_ozon__accruals").fetchone()[0]
    with (ROOT / "data" / "ozon_seller" / "ozon_report.csv").open(encoding="utf-8", newline="") as f:
        total_csv = sum((Decimal(r["Сумма итого, руб."].replace(",", ".")) for r in csv.DictReader(f, delimiter=";")),
                        Decimal("0"))
    assert total_db == total_csv


def test_october_rolls_september_forward():
    con = connect("eu_shop_october")
    totals = con.execute("select label, amount, amount_check from main.rollforward_totals").fetchall()
    assert {label for label, _, _ in totals} == {"opening", "period", "closing", "in_transit_opening",
                                                "in_transit_closing"}
    assert all(check is None or amount == check for _, amount, check in totals), totals
    assert dict((label, amount) for label, amount, _ in totals)["in_transit_opening"] == Decimal("3347.78")
    lines = con.execute("select key, cause_opening, cause_period, since, opening, period, closing "
                        "from main.rollforward").fetchall()
    with (ROOT / "data" / "eu_shop" / "truth.csv").open(encoding="utf-8", newline="") as f:
        september = [r for r in csv.DictReader(f) if r["level"] == "operation"]
    assert sum(1 for line in lines if line[1]) == len(september)
    assert sorted(line[3] for line in lines if line[2] and not line[1]) == ["2026-10"]
    won = next(line for line in lines if line[1] and line[2])
    assert (won[1], won[2], won[6]) == ("unbooked", "unbooked_return", Decimal("-15.00"))


def test_booking_date_check_keeps_the_same_gap_and_distinguishes_missing_evidence():
    with connect("eu_shop") as con:
        rows = con.execute("""
            select booked_on::varchar, platform_eur - ledger_eur, expected_eur, residual_eur, outcome
            from main.fx_booking_check order by booked_on
        """).fetchall()
    assert rows == [
        ("2026-09-15", Decimal("-2"), Decimal("100"), Decimal("2"), "unexplained"),
        ("2026-09-16", Decimal("-2"), Decimal("102"), Decimal("0"), "rate_match"),
        ("2026-09-17", Decimal("-2"), None, None, "missing_rate"),
    ]
