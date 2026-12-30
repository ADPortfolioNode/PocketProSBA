# SBA money-generation workflows (products)
Use case: Instagram @benkellyone DhI4UKRiOWy — buy profitable boring
business from retiring owner, SBA 7(a), ~10% equity, seller standby up to
half of equity (veterans full thru FY27), seller training, GM, cash flow
services debt. Creator income claims unverified marketing.
Catalog: GET /api/sba/money-workflows (dynamic count)
Check: POST /api/sba/money-workflows/acquisition-check
{price, annual_profit, rate_pct, years, equity_pct, seller_standby, veteran, gm_salary}
Products: 7(a) acquisition, 504, microloan, Lender Match, contracting
certs (8a/HUBZone/WOSB/veteran), SBIR/STTR, export, surety, SBIC, disaster.
Prepare/check only — no submit, no pay. Facts sba.gov checked 2026-12-30.
Business list (scalable): GET /api/sba/money-workflows/businesses (dynamic count, laundromat + 17 types)
Search/verify/prep: POST /api/sba/money-workflows/business-search
{business, location, price, annual_profit, cash_down_target, seller_standby, veteran}
Unknown types get generic verify/prep from user input; no listing invented.
