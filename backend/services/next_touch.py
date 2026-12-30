"""PocketPro next-touch standards 1-11 for PocketProSBA (Deo 2026-12-30).

One concierge identity. Brain/body/face/nerves, administrative clones with
5-character task names, always-infer, checklist gate, ADD-proof focus,
Denise-verbose and optimized-workflow metadata. Pure helpers: no submit,
no pay, no external writes. Counts are always derived, never hardcoded.
"""
from __future__ import annotations

import hashlib
import re
import threading
from collections import OrderedDict

APP_NAME = "PocketProSBA"
CONCIERGE_NAME = "PocketProSBA concierge"

# 1. Brain architecture + 6. ADD-proof pillar (embedded, not a separate card)
ARCHITECTURE = {
    "brain": "concierge: inference blends cited SBA evidence, decides next step",
    "body": "Flask server + SBA/money workflows (same handlers for tap/type/voice)",
    "face": "chat is main IO on every page; clear money UI preserved",
    "nerves": "API routes under /api/sba and /api/chat",
    "food": "SBA resources consumed/digested, cited, never raw-dumped",
    "identity": CONCIERGE_NAME,
    "one_identity_only": True,
}
DESIGN_PILLARS = [
    "ADD-proof: one obvious next step embedded in the workflow surface",
    "where-am-I/resume: step X of Y, completed collapsed, upcoming minimized",
    "park a thought + recall; distraction recovery with one Continue",
    "concierge verbal one-instruction prompts; goal completion = completed/started",
    "typed = tapped = voice, same handlers",
    "prepare/check only: never submit, never pay",
]
STANDARDS = [
    "1 concierge brain architecture", "2 administrative agentic clones",
    "3 dynamic network start (WiFi primary, 127.0.0.1 second, never localhost)",
    "4 concierge always infers", "5 checklist gate", "6 ADD-proof pillar",
    "7 verbose start", "8 Denise verbose always", "9 Denise chat inspection",
    "10 clone names exactly 5 characters", "11 optimized workflow + preflight",
]

# 10. Clone names: exactly 5 chars derived from task
def clone_name(task: str, taken=()) -> str:
    words = re.findall(r"[A-Za-z0-9]+", str(task or "task").upper())
    base = "".join(w[:2] for w in words) or "TASK"
    base = (base + "XXXXX")[:5]
    taken = {str(t).upper() for t in taken}
    if base not in taken:
        return base
    for i in range(1, 10):
        cand = base[:4] + str(i)
        if cand not in taken:
            return cand
    return base[:4] + hashlib.sha1(str(task).encode()).hexdigest()[0].upper()

# 2 + 5. Clones + checklist gate
def make_checklist(actions, denise_flags=(), live_proof=False, reclaim=False):
    boxes = [{"label": str(a), "done": True, "kind": "action"} for a in actions]
    boxes += [{"label": f"Denise flag: {f}", "done": False, "kind": "denise_flag"}
              for f in denise_flags]
    boxes.append({"label": "live proof on Deo's machine", "done": bool(live_proof),
                  "kind": "live_proof"})
    boxes.append({"label": "reclaim resources + cleanup (last)",
                  "done": bool(reclaim), "kind": "reclaim"})
    done = sum(1 for b in boxes if b["done"])
    pct = round(100 * done / len(boxes)) if boxes else 0
    return {"boxes": boxes, "done": done, "total": len(boxes), "percent": pct,
            "unchecked": [b["label"] for b in boxes if not b["done"]],
            "happy": pct == 100, "reclaim_allowed": pct == 100}

def make_clone(task: str, actions=(), taken=()):
    name = clone_name(task, taken)
    checklist = make_checklist(list(actions) or [str(task)])
    return {"id": name, "name": name, "task": str(task), "reports_to": CONCIERGE_NAME,
            "checklist": checklist, "timeline": [{"clone": name, "event": "spawned"}],
            "metadata": {"task": str(task), "name_rule": "exactly 5 characters"},
            "report_prefix": f"{name}: "}

def clone_report(clone: dict, message: str) -> str:
    return f"{clone['name']}: {message}"

# 4. Always infers: cited evidence or honest none, follow-on, never dead end
def infer(message: str, sources=()):
    src = [s for s in (sources or []) if isinstance(s, dict) and (s.get("title") or s.get("url") or s.get("path"))]
    if src:
        titles = ", ".join(str(s.get("title") or s.get("path") or s.get("url")) for s in src[:3])
        return {"inference": f"Based on {titles}, the SBA path for “{str(message)[:80]}” "
                              "is to open the cited resource, check its gates, then prepare — nothing submitted or paid.",
                "cited": True, "sources": src,
                "follow_on": "Open the first cited SBA resource, or tell me your business type and location."}
    return {"inference": f"No cited SBA evidence in hand yet for “{str(message)[:80]}” — "
                          "honest none, not a guess. Tell me a business type or SBA topic and I will search SBA resources first.",
            "cited": False, "sources": [],
            "follow_on": "Name a topic (7(a), 504, microloan, laundromat…) and I will pull cited SBA resources."}

# 6. ADD-proof focus: park/recall, where-am-I, resume (per session, bounded)
_MAX = 500
_focus: "OrderedDict[str, dict]" = OrderedDict()
_lock = threading.Lock()

def _session(session_id: str) -> dict:
    sid = session_id or "default"
    with _lock:
        st = _focus.setdefault(sid, {"parked": [], "last": "", "next_step": "",
                                     "step": 1, "total_steps": 1, "completed": []})
        _focus.move_to_end(sid)
        while len(_focus) > _MAX:
            _focus.popitem(last=False)
        return st

def park(session_id: str, thought: str):
    st = _session(session_id); st["parked"].append(str(thought).strip())
    return list(st["parked"])

def recall(session_id: str):
    return list(_session(session_id)["parked"])

def remember(session_id: str, last: str, next_step: str = ""):
    st = _session(session_id)
    if last:
        st["last"] = str(last)[:200]
    if next_step:
        st["next_step"] = str(next_step)[:200]
    return dict(st)

def where_am_i(session_id: str) -> dict:
    st = _session(session_id)
    return {"step": st["step"], "total_steps": st["total_steps"],
            "label": f"Step {st['step']} of {st['total_steps']}",
            "last": st["last"], "next_step": st["next_step"] or "Tell me a business type or SBA topic.",
            "parked_count": len(st["parked"]),
            "completed_collapsed": list(st["completed"])}

def goal_completion(completed: int, started: int):
    return round(completed / started, 4) if started else None

# 8. Denise verbose (dynamic counts from the actual walk)
def denise_verbose(controls, checks, flags, checklist, starting_state="Deo's real starting state"):
    verdict = "HAPPY" if checklist.get("percent") == 100 and not flags else "NOT HAPPY"
    lines = [f"Denise verbose — PocketProSBA, starting state: {starting_state}.",
             f"Controls walked: {len(list(controls))}. Checks: {len(list(checks))}."]
    lines += [f"FLAG (unchecked box): {f}" for f in flags] or ["Flags: none in this walk."]
    lines.append(f"Checklist {checklist.get('done')}/{checklist.get('total')} = "
                 f"{checklist.get('percent')}%; unchecked: {checklist.get('unchecked')}.")
    lines.append(f"Denise verdict: {verdict} (HAPPY only at 100%).")
    return "\n".join(lines)

# 11. Optimized workflow metadata
WORKFLOW = {"one_repo": True, "one_batch": True, "one_merge": True,
            "fresh_main_first": True, "targeted_then_full_once": True,
            "dynamic_counts_only": True, "zero_regression": True,
            "preflight": "scripts/workflow_preflight.py",
            "live_proof": ["Git Bash: cd /d/2026build/PocketProSBA",
                           "git pull origin main", "./start.sh --build"]}

def describe_next_touch() -> dict:
    checklist = make_checklist(STANDARDS)
    return {"app": APP_NAME, "architecture": ARCHITECTURE, "pillars": DESIGN_PILLARS,
            "standards": STANDARDS, "standards_count": len(STANDARDS),
            "checklist": checklist, "workflow": WORKFLOW,
            "clone_example": make_clone("wifi start check"),
            "no_submit_no_pay": True}
