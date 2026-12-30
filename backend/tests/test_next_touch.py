"""Next-touch 1-11: dynamic counts, clones, inference, checklist, chat dialogue."""
from pathlib import Path

from backend.services import next_touch as nt
from backend.services.concierge_actions import pre_route, add_next_step

ROOT = Path(__file__).resolve().parents[2]


def test_standards_dynamic_and_architecture():
    d = nt.describe_next_touch()
    assert d["standards_count"] == len(d["standards"]) == len(nt.STANDARDS)
    assert d["architecture"]["one_identity_only"] is True
    assert any("ADD-proof" in p for p in d["pillars"])
    assert d["no_submit_no_pay"] is True


def test_clone_names_exactly_five_and_report():
    for task in ("wifi start check", "merge media ui", "x", ""):
        assert len(nt.clone_name(task)) == 5
    c = nt.make_clone("wifi start check")
    assert len(c["name"]) == 5 and nt.clone_report(c, "ready").startswith(c["name"] + ": ")
    assert c["checklist"]["reclaim_allowed"] is False  # live/reclaim unchecked


def test_checklist_gate_flags_unchecked():
    cl = nt.make_checklist(["a", "b"], denise_flags=["contrast"])
    assert cl["total"] == len(cl["boxes"])
    assert cl["percent"] == round(100 * cl["done"] / cl["total"]) < 100
    assert cl["happy"] is False
    assert any("contrast" in u for u in cl["unchecked"])


def test_inference_cited_or_honest_none():
    cited = nt.infer("7(a) loan", [{"title": "SBA 7(a)", "url": "https://www.sba.gov"}])
    assert cited["cited"] and "SBA 7(a)" in cited["inference"]
    none = nt.infer("zzz", [])
    assert not none["cited"] and "honest none" in none["inference"] and none["follow_on"]


def test_chat_dialogue_inspection():
    sid = "denise-next-touch"
    assert "one SBA guide" in pre_route("hello", {}, sid)["response"]
    assert "single face" in pre_route("who are you?", {}, sid)["response"]
    assert "nothing submitted or paid" in pre_route("what can you do?", {}, sid)["response"]
    assert "Parked" in pre_route("park: call lender", {}, sid)["response"]
    assert "call lender" in pre_route("recall", {}, sid)["response"]
    assert "Step" in pre_route("where am i?", {}, sid)["response"]
    assert "Continuing" in pre_route("continue", {}, sid)["response"]
    assert "never guess" in pre_route("search", {}, sid)["response"]
    frag = pre_route("and in Brooklyn?", {}, sid)["response"]
    assert "Brooklyn" in frag


def test_add_next_step_inference_once_focus():
    r = add_next_step({"response": "Answer.", "sources": []}, "7(a) loan", None, "s-next")
    assert r["response"].count("Next step") == 1
    assert "inference" in r and r["focus"]["label"].startswith("Step")
    assert r["concierge"] == nt.CONCIERGE_NAME


def test_start_and_compose_wifi_shape():
    start = (ROOT / "start.sh").read_text()
    assert "localhost" not in start
    assert "[step $1]" in start and "network link (share via WiFi)" in start
    assert start.index("network link (share via WiFi)") < start.index("local link: http://127.0.0.1")
    assert "LAN_IP" in start and "Total start time" in start
    for name in ("docker-compose.yml", "docker-compose.dev.yml"):
        text = (ROOT / name).read_text()
        assert '"0.0.0.0:${FRONTEND_HOST_PORT:-3000}:80"' in text
        assert '"0.0.0.0:${BACKEND_HOST_PORT:-5000}:5000"' in text
        assert '"127.0.0.1:${CHROMA_HOST_PORT:-8000}:8000"' in text
        assert '"${FRONTEND_HOST_PORT' not in text  # no bare publish


def test_denise_verbose_and_preflight_docs():
    cl = nt.make_checklist(["a"])
    v = nt.denise_verbose(["btn"], ["check"], [], cl)
    assert "Controls walked: 1" in v and "NOT HAPPY" in v
    assert (ROOT / "scripts/workflow_preflight.py").exists()
    assert "unchecked box" in (ROOT / "docs/CHECKLIST.md").read_text()
    assert "one merge" in (ROOT / "docs/BUILD_WORKFLOW.md").read_text().lower()
