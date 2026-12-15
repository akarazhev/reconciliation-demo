"""One fictional sale on three possible booking dates, outside the shop's monthly totals."""
from datetime import date
from decimal import Decimal

import duckdb

import report

DATASET = "eu_shop"
PATH = "stripe/fx/"
TITLE = "Can the booking date explain a €2 gap?"
DESCRIPTION = "Compare a $122.40 sale with the ledger. Choose a booking date to see how much the exchange rate explains."

STYLE = """
main {max-width: 48rem; font-variant-numeric: tabular-nums}
nav.top {margin-bottom: 2rem}
h1 {font-size: clamp(1.7rem, 5vw, 2.45rem); line-height: 1.15; letter-spacing: -.035em}
.amounts {display: flex; justify-content: space-between; gap: .5rem; padding: 1.25rem 0;
  border-block: 1px solid var(--rule); margin: 1.5rem 0 2rem}
.amounts b {display: block; font-size: clamp(1.12rem, 4vw, 1.7rem)}
small {font-size: .85rem; color: var(--muted)}
fieldset {border: none; padding: 0; margin: 0; min-width: 0}
legend {font-weight: 600; padding: 0; margin-bottom: .65rem}
.dates {display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: .5rem}
input {position: absolute; clip-path: inset(50%); width: 1px; height: 1px}
label {grid-row: 1; cursor: pointer; border: 1px solid var(--rule); border-radius: .55rem;
  padding: .65rem .15rem; text-align: center; font-weight: 600}
label small {display: block; font-weight: 400}
label:hover {border-color: var(--accent)}
input:checked + label {color: var(--accent); background: color-mix(in srgb, var(--accent) 7%, var(--bg));
  border-color: var(--accent); box-shadow: inset 0 0 0 1px var(--accent)}
input:focus-visible + label {outline: 2px solid var(--fg); outline-offset: 3px}
section {grid-column: 1 / -1; display: none; margin-top: .5rem; padding: 1.25rem;
  border-radius: .7rem; background: var(--tab)}
input:checked + label + section {display: block}
section h2 {margin: 0; font-size: 1.25rem}
section p {margin: .35rem 0 1rem}
section dl {display: grid; grid-template-columns: auto auto; margin: 0; gap: .35rem}
section dd {text-align: right; margin: 0; font-weight: 600}
details {margin-top: 1.4rem; font-size: .93rem}
summary {cursor: pointer; color: var(--accent)}
@media (max-width: 32rem) {
  small {font-size: .76rem}
  section {padding: 1rem}
  section dl {grid-template-columns: 1fr; gap: 0}
  section dd {text-align: left}
  section dt {color: var(--muted); margin-top: .4rem}
}
"""


def load_cases() -> list[dict]:
    with duckdb.connect(str(report.ROOT / "data" / DATASET / "recon.duckdb"), read_only=True) as db:
        data = db.execute("select * from main.fx_booking_check order by booked_on")
        fields = [col[0] for col in data.description]
        return [dict(zip(fields, row)) for row in data.fetchall()]


def money(value: Decimal | None) -> str:
    return report.fmt(value, "EUR") if value is not None else "Unknown"


def day(value: date) -> str:
    return f"{value.day} {report.TEXTS['en']['months_of'][value.month][:3]}"


def conversion(dollars: Decimal, rate: Decimal | None, euros: Decimal | None) -> str:
    if rate is None:
        return "Unknown"
    return f"${dollars:.2f} ÷ {rate:.4f} = {money(euros)}"


def option(row: dict, selected: bool) -> str:
    booking_day = day(row["booked_on"])
    charge_day = day(row["charged_on"])
    identifier = f'day-{row["booked_on"]}'
    rate = row["booking_rate"]
    dollars = row["paid_usd"]
    if row["outcome"] == "missing_rate":
        title = f"No rate for {booking_day if rate is None else charge_day}"
        action = "Keep the sale open. Get the missing daily rate before making an adjustment."
    elif row["outcome"] == "rate_match":
        title = "Both amounts match their daily rates"
        action = "Check that the shop uses the booking date for its ledger. If it does, the rate change explains the gap."
    elif row["platform_eur"] != row["at_charge_eur"]:
        title = "Check the processor amount"
        action = "The charge differs from the daily conversion. Check the rate on the original transaction."
    else:
        title = f'{money(abs(row["residual_eur"]))} remains unexplained'
        action = "Check the original entry and any separate charges before treating the difference as a fee."
    checked = " checked" if selected else ""
    caption = f"{rate:.4f}" if rate is not None else "No rate"
    return f"""
<input type="radio" name="booking-date" id="{identifier}"{checked}>
<label for="{identifier}">{booking_day}<small>{caption}</small></label>
<section aria-labelledby="{identifier}-result">
  <h2 id="{identifier}-result">{title}</h2>
  <p>{action}</p>
  <dl>
    <dt>Charge on {charge_day}</dt>
    <dd>{conversion(dollars, row['charge_rate'], row['at_charge_eur'])}</dd>
    <dt>Booking on {booking_day}</dt><dd>{conversion(dollars, rate, row['expected_eur'])}</dd>
    <dt>Ledger minus expected</dt><dd>{money(row['residual_eur'])}</dd>
  </dl>
</section>"""


def render_page() -> str:
    rows = load_cases()
    sale = rows[0]
    selected = next((row for row in rows if row["outcome"] == "rate_match"), sale)
    options = "".join(option(row, row is selected) for row in rows)
    preview = (report.SITE + "preview-fx.png", 1200, 627,
               "The customer paid $122.40. The processor recorded €100 and the shop booked €102.")
    return (report.head("en", TITLE, DESCRIPTION, "../../", PATH, preview=preview, extra_css=STYLE)
            + f"""
<nav class="top"><a href="../../">MiniHub</a><a href="../">September payouts</a>
<a href="../october/">October refunds</a></nav>
<h1>{TITLE}</h1>
<p class="lead">A customer paid in dollars on {day(sale['charged_on'])} {sale['charged_on'].year}.
The shop recorded €2 more than the payment processor. Change the booking date to see why that might happen.</p>
<div class="amounts">
  <div><small>Customer paid</small><b>${sale['paid_usd']:.2f}</b></div>
  <div><small>Processor</small><b>{money(sale['platform_eur'])}</b></div>
  <div><small>Ledger</small><b>{money(sale['ledger_eur'])}</b></div>
</div>
<fieldset>
  <legend>Choose a booking date <small>(USD per €1)</small></legend>
  <div class="dates">{options}</div>
</fieldset>
<details>
  <summary>How the check works</summary>
  <p>Divide the dollar payment by the number of dollars per euro on each date. Round each result
  to cents. Compare the first with the processor amount and the second with the ledger.</p>
  <p>In the <a href="../">September report</a>, I used one rate all month and added 2% to the ledger
  for orders EU-10002 and EU-10011. Moving either booking by a day leaves those gaps unchanged.</p>
  <p>The sale and rates here are fictional. This example leaves the September and October reports unchanged.</p>
</details>"""
            + report.tail("en", "../../"))
