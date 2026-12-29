"""A replay-safe simulation. No telephony provider is contacted."""
import copy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
from uuid import uuid4

from dotenv import load_dotenv
from langsmith import tracing_context

from agents.flow import MENU, build_graph
from data.mock_data import build_mock_data
from storage import Conflict

load_dotenv(Path(__file__).with_name(".env"))
IST = timezone(timedelta(hours=5, minutes=30))
GRAPH = build_graph()


def tomorrow():
    return (datetime.now(IST).date() + timedelta(days=1)).isoformat()


def new_state():
    return {**build_mock_data(tomorrow()), "opt_out": [], "retries": {}}


def validate(data):
    reserved = set()
    for v in data["visits"]:
        if v["status"] == "cancelled":
            continue
        slot = v["technician_id"], v["visit_date"], v["slot_id"]
        if slot in reserved:
            raise ValueError(f"Double booking rejected: {slot}")
        reserved.add(slot)


def visit_of(data, vid):
    for v in data["visits"]:
        if v["visit_id"] == vid:
            return v
    raise ValueError("Unknown visit ID")


class Simulator:
    def __init__(self, database=None, sid=None, mode="rules"):
        self.db = database
        self.sid = sid or uuid4().hex[:12]
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", self.sid):
            raise ValueError("Use a simple session ID")
        self.mode = mode
        self.data = new_state()
        self.history = {}
        if self.db:
            self.db.seed(self.sid, self.data)
            self.data, _ = self.db.load(self.sid)

    def call(self, vid, key, text="", event_id=None, *, trace=False):
        event_id = event_id or uuid4().hex
        if len(text) > 1200 or len(key) > 10 or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", event_id):
            raise ValueError("Invalid event ID or oversized input")
        key = key.strip()
        text = text.strip() if key else ""
        for _ in range(3):
            if self.db:
                self.data, rev = self.db.load(self.sid)
                existing = self.db.lookup(self.sid, event_id)
            else:
                existing = self.history.get(event_id)
            if existing:
                if existing["visit_id"] != vid:
                    raise ValueError("This event ID belongs to another visit")
                return copy.deepcopy(existing)
            before = copy.deepcopy(visit_of(self.data, vid))
            state = {"visit_id": vid, "data": copy.deepcopy(self.data), "key": key,
                     "text": text, "mode": self.mode}
            with tracing_context(enabled=trace):
                out = GRAPH.invoke(state, config={"run_name": "Starkpy visit"})
            validate(out["data"])
            blocked = out["event"] == "suppressed"
            transcript = [] if blocked else [MENU, key or "[no answer]", out["ack"]]
            if not blocked and out["event"] in ("confirm", "reschedule") and text:
                transcript.append("What is the issue, landmark and preferred time?")
            if not blocked:
                transcript.extend([text, out["reply"]])
            doc = {
                "session_id": self.sid, "event_id": event_id, "visit_id": vid,
                "at": datetime.now(IST).isoformat(), "key": "" if blocked else key,
                "event": out["event"], "ack": out["ack"], "transcript": [s for s in transcript if s],
                "extracted": out["details"], "source": out["source"], "path": out["path"],
                "faq_id": out.get("evidence"), "decision": out["decision"], "reason": out["reason"],
                "human_handoff": out["handoff"], "ticket": out.get("ticket"),
                "reply": out["reply"], "before": before, "after": visit_of(out["data"], vid),
            }
            if self.db:
                try:
                    self.db.commit(self.sid, rev, out["data"], doc)
                except Conflict:
                    continue
            self.data = out["data"]
            self.history[event_id] = copy.deepcopy(doc)
            return copy.deepcopy(doc)
        raise Conflict("Repeated concurrent changes. Please retry with the same event ID.")
