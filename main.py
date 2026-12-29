"""Starkpy Voice Agent. A single command runs tomorrow's simulated calls."""
import argparse
import json
import sys
from pathlib import Path

from agents.flow import MENU, QUESTION
from scenarios import CASES, DEMO
from service import Simulator, tomorrow
from storage import Database

ROOT = Path(__file__).resolve().parent


def save_json(name, contents):
    path = ROOT / "evidence" / name
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(contents, ensure_ascii=False, indent=2) + "\n", encoding="utf8")


def show(doc):
    print(f"{doc['visit_id']}  {doc['event']:<12} {doc['decision']:<22} {doc['reason']}")
    if doc["reply"]:
        print("     " + doc["reply"])


def run_cases(db, mode, record):
    results = []
    for n, (name, vid, key, text, expected) in enumerate(CASES, 1):
        sim = Simulator(db, mode=mode)
        doc = sim.call(vid, key, text, event_id=f"case-{n}")
        unchanged = all(doc["before"][k] == doc["after"][k] for k in ("status", "technician_id", "slot_id"))
        passed = doc["decision"] == expected and unchanged
        if db:
            passed = passed and db.report(sim.sid)["responses"][0]["mirrored"]
        print(f"{n}  {name:<20} {doc['decision']:<22} {'PASS' if passed else 'FAIL'}")
        results.append({"case": name, "expected": expected, "passed": passed, "actual": doc})
    if record:
        save_json("cases.json", results)
        rows = ["# Eight simulated calls", "",
                f"Visit date {tomorrow()} IST. Each case starts from the same independent seed.",
                "See [the recorded calls](cases.json) for input, transcript, before/after and routing details.", "",
                "| Case | Key | Expected | Actual | Handoff | Reason | Result |",
                "|---|---|---|---|---|---|---|"]
        for case in results:
            doc = case["actual"]
            rows.append(f"| {case['case']} | {doc['key'] or 'No answer'} | {case['expected']} | "
                        f"{doc['decision']} | {doc['human_handoff']} | {doc['reason']} | "
                        f"{'PASS' if case['passed'] else 'FAIL'} |")
        (ROOT / "evidence/results.md").write_text("\n".join(rows) + "\n", encoding="utf8")
    if not all(case["passed"] for case in results):
        raise SystemExit(1)


def interact(sim):
    print("Slots S1 10-12, S2 12-14, S3 14-16, S4 16-18. Use fictional inputs only.")
    while True:
        vid = input("Visit ID (V01 to V10, Enter to quit) > ").upper().strip()
        if not vid:
            return
        target = next((v for v in sim.data["visits"] if v["visit_id"] == vid), None)
        if not target:
            print("Unknown visit")
            continue
        if target["customer_id"] in sim.data["opt_out"]:
            print("Call suppressed by customer request.")
            continue
        print(MENU)
        key = input("Key or Enter for no answer > ").strip()
        text = input(QUESTION + " > ") if key in ("1", "3") else ""
        doc = sim.call(vid, key, text)
        show(doc)
        if doc["decision"] in ("ask_details", "faq_answer"):
            follow_up = input("Follow-up > ")
            if follow_up:
                show(sim.call(vid, key, follow_up))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", action="store_true", help="Persist to PostgreSQL and MongoDB")
    parser.add_argument("--mode", choices=["rules", "local", "auto"], default="rules")
    parser.add_argument("--session", help="Reuse a named database simulation")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--web", action="store_true")
    actions.add_argument("--play", action="store_true")
    actions.add_argument("--cases", action="store_true")
    actions.add_argument("--record", action="store_true", help="Write fresh demo and case evidence")
    args = parser.parse_args()
    if args.record and (not args.db or args.session):
        parser.error("--record requires --db and a fresh session")
    db = Database() if args.db else None
    print(f"Starkpy Voice Agent | Visit date {tomorrow()} IST | {args.mode}")
    if args.web:
        from webapp import serve
        return serve(db, args.mode)
    if args.cases:
        return run_cases(db, args.mode, False)
    sim = Simulator(db, args.session, args.mode)
    print("Session", sim.sid)
    if args.play:
        return interact(sim)
    calls = []
    for i, event in enumerate(DEMO, 1):
        doc = sim.call(*event, event_id=f"evt-{i:02}")
        show(doc)
        calls.append(doc)
    if db:
        report = db.report(sim.sid)
        print("\nTomorrow's PostgreSQL schedule")
        for row in report["schedule"]:
            print(" | ".join(row.values()))
        print("\nMongoDB handoffs", json.dumps(report["handoffs"], indent=2))
        if args.record:
            save_json("simulation.json", {"session_id": sim.sid, "mode": args.mode, "calls": calls, "final": sim.data})
            save_json("database.json", report)
            run_cases(db, args.mode, True)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
