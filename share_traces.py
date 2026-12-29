"""Replay two fictional calls. Hosted tracing and public sharing require --share."""
import argparse
import json
import os
from pathlib import Path
import time
from uuid import uuid4

from langsmith import Client, tracing_context
from service import GRAPH, new_state

EVIDENCE = Path(__file__).resolve().parent / "evidence"


def run(mode, publish=False):
    EVIDENCE.mkdir(exist_ok=True)
    if publish and not os.getenv("LANGSMITH_API_KEY"):
        raise SystemExit("Add LANGSMITH_API_KEY to .env locally before using --share.")
    client = Client() if publish else None
    project = os.getenv("LANGSMITH_PROJECT", "starkpy-voice-agent")
    links = {}
    for label, selected in (("success", mode), ("failure", "fail")):
        rid = uuid4()
        state = {"visit_id": "V01", "key": "1", "text": "Fridge not cooling, near Red Gate, 10 to 12",
                 "data": new_state(), "mode": selected}
        record = {"kind": "local LangGraph execution", "run_id": str(rid),
                  "input": {k: v for k, v in state.items() if k != "data"}, "events": []}
        started = time.monotonic()
        try:
            with tracing_context(enabled=publish, project_name=project, client=client):
                for packet in GRAPH.stream(state, stream_mode="updates",
                                           config={"run_id": rid, "run_name": f"Mock repair visit - {label}"}):
                    for node, change in packet.items():
                        record["events"].append({"node": node, "elapsed_ms": round(1000*(time.monotonic()-started)),
                                                 "update": {k: v for k, v in change.items() if k != "data"}})
            if label != "success" or record["events"][-1]["update"].get("decision") != "confirmed":
                raise RuntimeError("Unexpected trace result")
            record["status"] = "confirmed"
        except TimeoutError as exc:
            if label != "failure":
                raise
            record.update(status="failed", failure_node="detail", error=str(exc),
                          note="Deliberately injected model timeout. No database commit.")
        (EVIDENCE / f"trace-{label}.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf8")
        print(label, record["status"], rid)
        if publish:
            client.flush(timeout=15)
            for retry in range(10):
                try:
                    observed = client.read_run(rid)
                    if observed.end_time and bool(observed.error) == (label == "failure"):
                        break
                except Exception:
                    pass
                time.sleep(2)
            else:
                raise RuntimeError("Could not verify the hosted run. No share link created.")
            links[label] = client.share_run(rid)
            print(links[label])
    if links:
        (EVIDENCE / "langsmith.md").write_text(
            "# Shared LangSmith runs\n\n"
            f"- [Successful confirmation]({links['success']})\n"
            f"- [Failed extraction with simulated timeout]({links['failure']})\n", encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--share", action="store_true", help="Upload and publicly share both synthetic runs")
    parser.add_argument("--mode", choices=("rules", "local", "auto"), default="rules")
    args = parser.parse_args()
    run(args.mode, args.share)
