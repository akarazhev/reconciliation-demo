{{ config(enabled = var('dataset') == 'eu_shop') }}

-- Positive USD sales only. Keep the four decimal places of each rate as integer units.
-- Adding half the divisor before integer division rounds once, to the nearest euro cent.
with rates as (
    select rate_date, usd_per_eur,
           case when usd_per_eur <= 0 then error('Expected a positive USD per EUR rate')
                else cast(usd_per_eur * 10000 as bigint) end as units
    from {{ ref('fx_rates') }}
),
sales as (
    select *,
           case when paid_usd <= 0 then error('Expected a positive USD sale')
                else cast(paid_usd * 100 * 10000 as bigint) end as scaled_cents
    from {{ ref('fx_bookings') }}
),
converted as (
    select s.* exclude (scaled_cents),
           c.usd_per_eur as charge_rate,
           b.usd_per_eur as booking_rate,
           ((s.scaled_cents + c.units // 2) // c.units) * 0.01 as at_charge_eur,
           ((s.scaled_cents + b.units // 2) // b.units) * 0.01 as expected_eur
    from sales s
    left join rates c on c.rate_date = s.charged_on
    left join rates b on b.rate_date = s.booked_on
)
select *,
       ledger_eur - expected_eur as residual_eur,
       case when charge_rate is null or booking_rate is null then 'missing_rate'
            when platform_eur = at_charge_eur and ledger_eur = expected_eur then 'rate_match'
            else 'unexplained' end as outcome
from converted
