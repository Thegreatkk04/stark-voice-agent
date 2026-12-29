"""LangGraph nodes. All changes are proposals until the caller commits the turn."""
from typing import TypedDict
from langgraph.graph import START, END, StateGraph

from agents.details import (QUESTION, detect_language, extract, grounded_answer, opted_out, retrieve,
                            safety_flag)

MENU = "Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule."
KEYS = {"1": "confirm", "2": "cancel", "3": "reschedule", "": "no_answer"}
ACK = {"confirm": "Thanks. Let's check the details.", "cancel": "Cancellation requested.",
       "reschedule": "Let's find another slot.", "wrong_key": "Please choose 1, 2 or 3.",
       "no_answer": "", "suppressed": ""}


class Call(TypedDict, total=False):
    data: dict
    visit_id: str
    key: str
    text: str
    mode: str
    event: str
    ack: str
    path: list
    details: dict
    source: str
    flag: str
    answer: str
    evidence: str
    decision: str
    reason: str
    reply: str
    handoff: bool
    ticket: dict


def find_visit(state):
    return next(v for v in state["data"]["visits"] if v["visit_id"] == state["visit_id"])


def calling(state):
    visit = find_visit(state)
    event = KEYS.get(state["key"], "wrong_key")
    if visit["customer_id"] in state["data"]["opt_out"]:
        event = "suppressed"
    return {"event": event, "ack": ACK[event], "path": ["calling"], "handoff": False,
            "details": {}, "flag": safety_flag(state["text"]), "source": "keypad"}


def route(state):
    if state["event"] == "suppressed" or opted_out(state["text"]) or state["flag"]:
        return "decision"
    if state["event"] in ("confirm", "reschedule"):
        # Direct questions need evidence, not an attempt to parse an address.
        if is_question(state["text"]) and "," not in state["text"]:
            return "faq"
        return "detail"
    return "decision"


def detail(state):
    details, source = extract(state["text"], state["mode"])
    return {"details": details, "source": source, "path": state["path"] + ["detail"]}


def is_question(text):
    return retrieve(text) is not None or any(
        word in text.casefold() for word in ("?", "price", "cost", "charge", "kitna", "खर्च", "कितना", "कीमत", "how much")
    )


def faq(state):
    text = state["text"]
    entry = retrieve(text)
    update = {"path": state["path"] + ["faq"]}
    if entry:
        reply, source = grounded_answer(entry, text, state["mode"])
        update.update(answer=reply, evidence=entry["id"], source=source)
    elif is_question(text):
        unknown = ("मेरे पास पक्की जानकारी नहीं है। हमारी टीम आपकी मदद करेगी।"
                   if detect_language(text) == "hi" else "I don't have a verified answer. A person will follow up.")
        update.update(answer=unknown, evidence="missing", source="faq/no-match")
    return update


def fill_slot(data, cancelled):
    """One day, interchangeable technicians, exact requested slot, FIFO among matches."""
    for i, item in enumerate(data["waitlist"]):
        if item["preferred_slot_id"] != cancelled["slot_id"] or item["customer_id"] in data["opt_out"]:
            continue
        new_id = f"V{len(data['visits']) + 1:02d}"
        data["visits"].append(dict(
            visit_id=new_id, customer_id=item["customer_id"], appliance=item["appliance"],
            technician_id=cancelled["technician_id"], slot_id=cancelled["slot_id"],
            visit_date=cancelled["visit_date"], status="pending_confirmation"))
        data["waitlist"].pop(i)
        return item["customer_id"]
    return None


def free_technicians(data, visit, slot):
    busy = {v["technician_id"] for v in data["visits"] if
            v["visit_id"] != visit["visit_id"] and v["status"] != "cancelled"
            and v["slot_id"] == slot and v["visit_date"] == visit["visit_date"]}
    return [t for t in data["technicians"] if t not in busy]


def decision(state):
    data, visit, event = state["data"], find_visit(state), state["event"]
    cid, text = visit["customer_id"], state["text"]
    previous = visit["status"]

    def result(action, reason, reply, human=False):
        if human:
            visit["review"] = True
            data["retries"].pop(cid, None)
        return {"decision": action, "reason": reason, "handoff": human, "data": data, "details": state["details"],
                "path": state["path"] + ["decision"], "reply": reply}

    if event == "suppressed":
        return result("suppressed", "Contact has opted out. No call placed.", "")
    if opted_out(text):
        data["opt_out"].append(cid)
        data["retries"].pop(cid, None)
        if state["flag"] != "urgent":
            return result("do_not_call", "Contact suppressed. The appointment is unchanged.",
                          "We will not call you again. Your booking has not been cancelled.")
    if state["flag"] == "urgent":
        return result("urgent_review", "Possible appliance hazard. Pause dispatch for human review.",
                      "I am escalating this urgently to a human specialist.", True)
    if previous == "cancelled":
        return result("already_cancelled", "This cancellation was already applied.", "Already cancelled.")
    if visit.get("review"):
        return result("review_pending", "Dispatch paused until the open ticket is resolved.",
                      "A team member will review this request.", True)
    if event in ("wrong_key", "no_answer"):
        attempts = data["retries"].get(cid, 0) + 1
        data["retries"][cid] = attempts
        if attempts > 1:
            return result("review", "Two unsuccessful attempts. Stop automatic retries.",
                          "" if event == "no_answer" else "A team member will follow up.", True)
        if event == "no_answer":
            return result("retry_later", "No answer. Keep the booking and allow one later attempt.", "")
        return result("repeat_menu", "Invalid key. Repeat the menu once.", MENU)
    data["retries"].pop(cid, None)
    if state["flag"] == "contradiction":
        return result("clarify_intent", "Keypad choice conflicts with the latest statement.",
                      "Would you like to cancel or reschedule? I will ask a person to check.", True)
    if event == "cancel":
        visit["status"] = "cancelled"
        candidate = fill_slot(data, visit)
        note = f"Assigned the freed slot to {candidate}, pending confirmation." if candidate else "No compatible waitlisted request."
        return result("cancelled", note, "Your repair visit has been cancelled.")
    if state.get("evidence") == "missing":
        return result("unknown_price_or_faq", "FAQ has no supported answer. No estimate issued.", state["answer"], True)
    if state["flag"] == "unclear_time":
        return result("clarify_time", "A vague time cannot reserve a new slot.",
                      "Which exact two-hour slot works for you? A team member will help.", True)
    # Carry forward only facts that the customer supplied during this pending interaction.
    fields = dict(visit.get("pending_details", {}))
    fields.update({k: v for k, v in state["details"].items() if v})
    state["details"].update(fields)
    if state.get("answer") and not all(fields.get(k) for k in ("issue", "landmark", "slot")):
        visit["pending_details"] = fields
        return result("faq_answer", "Answered only from the matching FAQ entry.", state["answer"] + " " + QUESTION)
    if not text:
        return result("ask_details", "The keypad choice needs a spoken or typed follow-up.", QUESTION)
    slot = fields.get("slot")
    if not slot and any(w in text.lower() for w in (" am", " pm", "बजे", " o'clock")):
        return result("clarify_time", "Time did not identify one available service window.",
                      "Please select an exact listed time slot.", True)
    if slot and not free_technicians(data, visit, slot):
        choices = [label for key, label in data["slots"].items() if key != visit["slot_id"] and free_technicians(data, visit, key)]
        offer = " Available: " + ", ".join(choices) if choices else " Please contact support for alternatives."
        return result("slot_full", "All technicians are busy. Original booking retained.",
                      "That time is full. Your existing booking is safe." + offer)
    missing = [k for k in ("issue", "landmark", "slot") if not fields.get(k)]
    if missing:
        if visit.get("asked_once"):
            return result("incomplete_review", "Required details are still missing after clarification.",
                          "I will pass this to a person.", True)
        visit["asked_once"] = True
        visit["pending_details"] = fields
        return result("ask_details", "Missing " + ", ".join(missing), "Please provide " + ", ".join(missing) + ".")
    if event == "confirm" and slot != visit["slot_id"]:
        return result("clarify_reschedule", "New preference differs from reserved time.",
                      "You selected confirm. Would you like to reschedule instead?", True)
    if event == "reschedule" and slot == visit["slot_id"]:
        return result("choose_different_time", "The requested time is already held.", "Please choose another time.")
    old = dict(visit)
    if event == "reschedule":
        visit["technician_id"] = free_technicians(data, visit, slot)[0]
        visit["slot_id"] = slot
    visit.update(status="confirmed", issue=fields["issue"], landmark=fields["landmark"])
    visit.pop("pending_details", None)
    visit.pop("asked_once", None)
    replacement = fill_slot(data, old) if event == "reschedule" else None
    reason = "Customer supplied all three details. Slot available."
    if replacement:
        reason += f" Released slot assigned to {replacement}, pending confirmation."
    reply = f"Visit confirmed for {data['slots'][slot]} with {data['technicians'][visit['technician_id']]}."
    return result("rescheduled" if event == "reschedule" else "confirmed", reason,
                  (state.get("answer", "") + " " + reply).strip())


def human(state):
    return {"ticket": {"visit_id": state["visit_id"], "priority": "urgent" if state["flag"] == "urgent" else "normal",
                       "reason": state["reason"], "status": "open"},
            "path": state["path"] + ["human_handoff"]}


def build_graph():
    graph = StateGraph(Call)
    for name, fn in (("calling", calling), ("detail", detail), ("faq", faq),
                     ("decision", decision), ("human_handoff", human)):
        graph.add_node(name, fn)
    graph.add_edge(START, "calling")
    graph.add_conditional_edges("calling", route, ["detail", "faq", "decision"])
    graph.add_edge("detail", "faq")
    graph.add_edge("faq", "decision")
    graph.add_conditional_edges("decision", lambda s: "human_handoff" if s["handoff"] else END,
                                ["human_handoff", END])
    graph.add_edge("human_handoff", END)
    return graph.compile()
