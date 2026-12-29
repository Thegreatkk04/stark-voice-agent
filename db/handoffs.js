// In mongosh, use the database starkpy. Set the session ID printed by the demo.
const run = "demo";
db.getSiblingDB("starkpy").calls.find(
  {session_id: run, human_handoff: true},
  {_id: 0, visit_id: 1, event_id: 1, reason: 1, "ticket.priority": 1}
).sort({event_id: 1});
