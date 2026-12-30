from backend.services.money_workflows import catalog, acquisition_check

def test_catalog_products_dynamic():
    c = catalog(); assert c["count"] == len(c["workflows"]) >= 10
    ids = {w["id"] for w in c["workflows"]}
    assert {"buy-business-7a","504-property-equipment","microloan-start",
            "contracting-certs","sbir-sttr","lender-match"} <= ids
    assert all(w["steps"] and w["gates"] and w["url"] for w in c["workflows"])

def test_acquisition_math_creator_example_shape():
    # $1.2M price shape from post; profit input is caller's, not claimed
    r = acquisition_check(1_200_000, 400_000, seller_standby=999_999)
    assert r["price_multiple"] == 3.0 and r["equity_required"] == 120_000
    assert r["seller_standby_allowed"] == 60_000 and r["cash_needed"] == 60_000
    assert r["loan"] == 1_080_000 and r["gates"]["equity_at_least_10pct"]

def test_veteran_full_standby_and_gates():
    r = acquisition_check(500_000, 50_000, seller_standby=50_000, veteran=True)
    assert r["cash_needed"] == 0 and r["gates"]["dscr_at_least_1_1"] is False

def test_no_guess_missing_profit():
    assert acquisition_check(100_000, None)["ok"] is False

from backend.services.money_workflows import business_search, business_catalog

def test_business_list_scalable_laundromat():
    c = business_catalog(); assert c["count"] == len(c["businesses"]) >= 15
    assert any(b["id"] == "laundromat" for b in c["businesses"])
    r = business_search("laundrymat", "Hollis Queens", 1_200_000, 400_000,
                        cash_down_target=20_000, seller_standby=60_000)
    assert r["ok"] and r["known_type"] and r["business"]["name"] == "Laundromat"
    assert r["searches"] and r["verify"] and r["prep"]
    assert r["acquisition_check"]["cash_needed"] == 60_000

def test_business_unknown_type_generic_prep():
    r = business_search("dog grooming")
    assert r["ok"] and not r["known_type"] and r["verify"] and r["prep"]
    assert business_search("")["ok"] is False
