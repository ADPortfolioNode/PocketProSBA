"""SBA money-generation workflows. Prepare/check only: no submit, no pay.

Use-case source: Instagram @benkellyone carousel DhI4UKRiOWy (decoded
2026-12-30): buy a profitable 'boring' business from a retiring owner with
an SBA 7(a) loan (~10% equity, seller standby note up to half of it),
seller training, general manager, cash flow services debt. Creator income
claims are marketing, unverified, never repeated as fact here.
Program facts: sba.gov (checked 2026-12-30).
"""
import math

SOURCE = "https://www.sba.gov"
CHECKED = "2026-12-30"

WORKFLOWS = [
    {"id": "buy-business-7a", "product": "Buy a business (SBA 7(a) acquisition)",
     "money": "Own cash-flowing business; cash flow services debt, owner keeps remainder",
     "steps": ["Find profitable business, retiring owner, no successor",
               "Price vs profit (creator heuristic ~3x annual profit; verify valuation)",
               "Check debt-service coverage >=1.1 (SBA small-loan floor; lenders often want more)",
               "Equity >=10% of project; seller standby/investor max half of it (veterans: full, thru FY27)",
               "7(a) loan via SBA lender / Lender Match, up to $5M",
               "Seller training period in purchase agreement",
               "General manager in place; owner oversight"],
     "gates": ["3 years seller financials/tax returns", "Business valuation",
               "Purchase agreement", "Personal guarantee typical",
               "ROBS/401(k) = specialist counsel only, never assumed"],
     "url": f"{SOURCE}/funding-programs/loans/7a-loans"},
    {"id": "504-property-equipment", "product": "Buy property/equipment (504)",
     "money": "Own the building/heavy equipment, long-term fixed rate, up to $5M ($5.5M energy/manufacturing)",
     "steps": ["Pick fixed asset", "Bank + CDC structure", "Owner-occupy rules", "Close via CDC"],
     "gates": ["Fixed assets only, not working capital/inventory"], "url": f"{SOURCE}/funding-programs/loans/504-loans"},
    {"id": "microloan-start", "product": "Start/small grow (Microloan)",
     "money": "$500-$50,000 working capital, supplies, equipment + free counseling",
     "steps": ["Find microlender intermediary", "Business plan", "Apply via intermediary"],
     "gates": ["Via nonprofit intermediaries, not SBA direct"], "url": f"{SOURCE}/funding-programs/loans/microloans"},
    {"id": "lender-match", "product": "Find a lender (Lender Match)",
     "money": "Matched SBA-approved lenders in days, no cost/registration to describe needs",
     "steps": ["Describe needs", "Get matched", "Talk to lenders", "Apply with lender"],
     "gates": ["SBA guarantees; lender decides"], "url": f"{SOURCE}/funding-programs/loans/lender-match"},
    {"id": "contracting-certs", "product": "Sell to government (certifications)",
     "money": "Set-aside/sole-source federal contracts: 8(a), HUBZone, WOSB, veteran/SDVOSB, mentor-protege JV",
     "steps": ["Check eligibility per program", "Certify at certify.sba.gov", "Register SAM.gov", "Bid set-asides"],
     "gates": ["Ownership/control rules per program; HUBZone address map check"],
     "url": f"{SOURCE}/federal-contracting/contracting-assistance-programs"},
    {"id": "sbir-sttr", "product": "R&D awards (SBIR/STTR, America's Seed Fund)",
     "money": "Non-dilutive agency R&D awards; SBA coordinates, agencies choose/pay",
     "steps": ["Find agency topic", "Eligibility check", "Draft pitch/proposal", "User submits themselves"],
     "gates": ["No SBA grants for starting/expanding a business"], "url": "https://www.sbir.gov"},
    {"id": "export-trade", "product": "Sell abroad (export/trade loans)",
     "money": "Working capital / lines to finance foreign sales, compete globally",
     "steps": ["Export plan", "Regional finance manager", "Line before finalizing sale"],
     "gates": ["Export Working Capital: in business >=1 year"], "url": f"{SOURCE}/business-guide/grow-your-business/export-products"},
    {"id": "surety-bonds", "product": "Win bonded work (Surety Bond Guarantee)",
     "money": "Bid/performance/payment bonds for contracts you could not bond alone",
     "steps": ["Find surety/agent", "SBA guarantee application via surety", "Bid bonded jobs"],
     "gates": ["Contract limits apply"], "url": f"{SOURCE}/funding-programs/surety-bonds"},
    {"id": "sbic-investment", "product": "Investor capital (SBIC)",
     "money": "Equity/debt investment via licensed Small Business Investment Companies",
     "steps": ["Find SBIC by industry/stage", "Pitch", "Term sheet review with counsel"],
     "gates": ["Investment, not a loan; dilution possible"], "url": f"{SOURCE}/funding-programs/investment-capital"},
    {"id": "disaster-recovery", "product": "Recover (disaster loans)",
     "money": "Low-interest recovery loans after declared disasters (business + homeowners/renters)",
     "steps": ["Check declaration", "Document loss", "Apply in MySBA portal (user submits)"],
     "gates": ["Declared disaster + deadlines"], "url": f"{SOURCE}/funding-programs/disaster-assistance"},
]


def catalog():
    return {"count": len(WORKFLOWS), "workflows": WORKFLOWS,
            "checked": CHECKED, "note": "Prepare/check only. Nothing submitted or paid."}


def acquisition_check(price, annual_profit, rate_pct=10.0, years=10,
                      equity_pct=10.0, seller_standby=0.0, veteran=False,
                      gm_salary=0.0):
    """7(a) acquisition math. Unknowns stay unknown; nothing guessed."""
    if price <= 0 or annual_profit is None:
        return {"ok": False, "error": "price and annual_profit required, never guessed"}
    equity = price * equity_pct / 100
    loan = price - equity
    standby_cap = equity if veteran else equity / 2
    standby = min(max(seller_standby, 0.0), standby_cap)
    cash_needed = equity - standby
    r, n = rate_pct / 100 / 12, years * 12
    pay = loan * r / (1 - (1 + r) ** -n) if r else loan / n
    annual_debt = pay * 12
    cash_flow = annual_profit - gm_salary
    dscr = cash_flow / annual_debt if annual_debt else None
    return {"ok": True, "price": price, "price_multiple": round(price / annual_profit, 2),
            "equity_required": round(equity), "seller_standby_allowed": round(standby),
            "standby_cap": round(standby_cap), "cash_needed": round(cash_needed),
            "loan": round(loan), "monthly_payment_est": round(pay),
            "dscr": round(dscr, 2) if dscr else None,
            "cash_after_debt_monthly": round((cash_flow - annual_debt) / 12),
            "gates": {"equity_at_least_10pct": equity_pct >= 10,
                      "dscr_at_least_1_1": bool(dscr and dscr >= 1.1),
                      "loan_within_5m": loan <= 5_000_000},
            "note": "Estimate only; lender underwrites. Rate/term are inputs, not quotes. No submit/pay."}

# --- Scalable business list: user names a business type, we search/verify/prep.
# Add a row = new business supported; unknown types get a generic prep plan
# built from the user's own words, never invented facts about a listing.
BUSINESSES = [
    {"id": "laundromat", "name": "Laundromat", "aliases": ["laundry", "laundrymat", "coin laundry", "wash and fold"],
     "why": "Cash/card recurring need, attendants/GM can run it, retiring owners common",
     "verify": ["3 years tax returns + P&L", "Water/sewer/gas/electric bills (utility ratio vs revenue)",
                "Lease term + options vs loan term", "Machine age, repair history, replacement cost",
                "Cash vs card sales split, attendant payroll", "Rent, CAM, insurance, licenses"]},
    {"id": "car-wash", "name": "Car wash", "aliases": ["carwash", "auto wash"],
     "why": "Membership recurring revenue, manager-run", "verify": ["Membership count/churn", "Water/sewer costs", "Equipment age", "Lease/land ownership", "Seasonality"]},
    {"id": "self-storage", "name": "Self-storage", "aliases": ["storage units", "mini storage"],
     "why": "Low staff, monthly rent roll", "verify": ["Occupancy + rent roll", "Delinquency/auctions", "Taxes/insurance", "Gate/security systems", "Expansion land"]},
    {"id": "hvac", "name": "HVAC company", "aliases": ["heating", "air conditioning"],
     "why": "Service contracts, retiring trades owners", "verify": ["Licenses transfer", "Tech retention", "Service contract count", "Truck/equipment list", "Callback/warranty rate"]},
    {"id": "plumbing", "name": "Plumbing company", "aliases": ["plumber"],
     "why": "Essential service, repeat calls", "verify": ["Licenses", "Tech retention", "Call volume by source", "Trucks/tools", "Insurance claims"]},
    {"id": "electrical", "name": "Electrical contractor", "aliases": ["electrician"],
     "why": "Essential trade, contract work", "verify": ["Licenses", "Backlog/contracts", "Crew retention", "Bonding", "Safety record"]},
    {"id": "landscaping", "name": "Landscaping / lawn care", "aliases": ["lawn", "snow removal"],
     "why": "Route contracts, seasonal add-ons", "verify": ["Contract list/retention", "Equipment age", "Crew + seasonality", "Fuel/repair costs"]},
    {"id": "pest-control", "name": "Pest control route", "aliases": ["exterminator"],
     "why": "Recurring route revenue", "verify": ["Route density", "Customer retention", "Chemical/license compliance", "Vehicle list"]},
    {"id": "vending-route", "name": "Vending / ATM route", "aliases": ["vending machines", "atm route"],
     "why": "Small entry, route cash flow", "verify": ["Location contracts", "Machine age/placement rights", "Cash collection records", "Commissions paid"]},
    {"id": "dry-cleaner", "name": "Dry cleaner", "aliases": ["dry cleaning"],
     "why": "Route + counter recurring", "verify": ["Plant vs drop-store", "Environmental compliance", "Route accounts", "Equipment age", "Lease"]},
    {"id": "childcare", "name": "Childcare center", "aliases": ["daycare", "preschool"],
     "why": "Waitlists, monthly tuition", "verify": ["License capacity/enrollment", "Staff ratios/retention", "Subsidy mix", "Lease/property", "Inspection history"]},
    {"id": "auto-repair", "name": "Auto repair shop", "aliases": ["mechanic", "auto shop"],
     "why": "Essential, fleet accounts", "verify": ["Tech retention/ASE", "Bay count/lifts", "Fleet contracts", "Environmental compliance", "Lease"]},
    {"id": "insurance-agency", "name": "Insurance agency", "aliases": ["insurance book"],
     "why": "Renewal commissions", "verify": ["Book retention", "Carrier appointments", "Licenses", "Concentration risk"]},
    {"id": "accounting-firm", "name": "Accounting / tax firm", "aliases": ["cpa", "tax practice"],
     "why": "Recurring clients, retiring CPAs", "verify": ["Client retention", "Seasonality", "Staff/licenses", "Software/data transfer"]},
    {"id": "franchise-resale", "name": "Franchise resale", "aliases": ["franchise"],
     "why": "Brand + training, existing unit", "verify": ["Franchise transfer fee/approval", "Royalties/marketing fees", "Unit P&L vs FDD Item 19", "Territory/lease"]},
    {"id": "ecommerce", "name": "E-commerce store", "aliases": ["online store", "amazon store", "shopify"],
     "why": "No lease, remote GM possible", "verify": ["Traffic sources", "Supplier terms", "Returns/chargebacks", "Platform account transfer", "Inventory value"]},
    {"id": "funeral-home", "name": "Funeral home", "aliases": ["mortuary"],
     "why": "Essential, pre-need backlog", "verify": ["Licenses", "Pre-need trust compliance", "Call volume", "Property/crematory", "Staff retention"]},
    {"id": "assisted-living", "name": "Assisted living / care home", "aliases": ["care home", "group home"],
     "why": "Monthly resident revenue", "verify": ["License/census", "Staffing ratios", "Inspection history", "Payer mix", "Property compliance"]},
]

GENERIC_VERIFY = ["3 years tax returns + P&L", "Lease term + options vs loan term",
                  "Owner hours + who runs it daily (GM plan)", "Customer concentration",
                  "Licenses/permits transfer", "Equipment/asset list + age", "Why seller is selling"]


def _match_business(text):
    t = (text or "").strip().lower()
    if not t:
        return None
    for b in BUSINESSES:
        if t == b["id"] or t in b["name"].lower() or any(a in t or t in a for a in b["aliases"]):
            return b
    return None


def business_search(business, location="", price=None, annual_profit=None,
                    cash_down_target=None, seller_standby=0.0, veteran=False):
    """User input -> search plan + verify checklist + prep. No listing invented."""
    name = (business or "").strip()
    if not name:
        return {"ok": False, "error": "name a business type, e.g. laundromat"}
    hit = _match_business(name)
    entry = hit or {"id": "custom", "name": name.title(), "aliases": [],
                    "why": "Custom type from your input — verify like any acquisition",
                    "verify": GENERIC_VERIFY}
    where = (location or "").strip()
    q = f"{entry['name']} for sale {where}".strip()
    searches = [
        {"source": "Google (open by hand)", "query": q},
        {"source": "BizBuySell", "query": q},
        {"source": "BusinessesForSale", "query": q},
        {"source": "LoopNet (property + business)", "query": q},
        {"source": "SBA Lender Match", "query": "SBA 7(a) acquisition lender " + where},
    ]
    prep = ["Ask seller: why selling, owner hours, GM in place, training period offered",
            "Collect verify list below before any offer",
            "Run acquisition check: price ~3x profit, 10% equity, standby up to half (veteran full thru FY27)",
            "Talk to SBA lender early (Lender Match) — lender decides, nothing submitted here",
            "Purchase agreement with seller training + standby note terms, counsel review"]
    out = {"ok": True, "business": entry, "known_type": bool(hit),
           "catalog_count": len(BUSINESSES), "location": where,
           "searches": searches, "verify": entry["verify"], "prep": prep,
           "cash_down_target": cash_down_target,
           "note": "Search/verify/prep only. No listing invented, nothing submitted or paid. "
                   "Cash-down target is yours; lender/seller decide actual equity."}
    if price and annual_profit:
        out["acquisition_check"] = acquisition_check(
            float(price), float(annual_profit), seller_standby=float(seller_standby or 0),
            veteran=bool(veteran))
    return out


def business_catalog():
    return {"count": len(BUSINESSES), "businesses": BUSINESSES,
            "note": "Scalable list: add a row to support a new type; unknown types get generic prep."}
