# Starkpy Voice Agent

**Kapil Kumar · AI/ML internship project**

**[Watch the 3-minute demo](https://raw.githubusercontent.com/Thegreatkk04/stark-voice-agent/main/docs/demo.mp4)** · [English captions](docs/demo.srt) · [Flow diagram](docs/flow.pdf)

The video replays a recorded run with synthetic English narration. Jump to 0:30 for extraction, 1:00 for scheduling, 1:30 for FAQ and handoffs, 2:00 for the PostgreSQL query and schema, 2:15 for MongoDB and 2:30 for local traces and test results.

A text simulator for tomorrow’s repair calls. Start with ten booked visits, three technicians and four waiting customers. Confirm a visit in Hindi or English, move it to an open slot, or cancel and see which waiting customer gets the opening. All people and prices are fictional. The software makes no calls to real phone numbers.

[Eight test results](evidence/results.md) · [Call records](evidence/simulation.json) · [Database results](evidence/database.json) · [Integration design, one page](docs/integration.pdf) · [Training examples](data/training.jsonl)

![Conditional routes from customer input to booking decisions and logging](docs/flow.png)

## Try it in two minutes

Use Python 3.12. The following commands run in PowerShell at the repository root. The quick path works without credentials or running databases.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py --web
```

Open [the local repair desk](http://127.0.0.1:18278/). Choose V01, keep **1 Confirm** selected and process the sample reply. For a cancellation, select V02 and **2 Cancel**. Isha takes the noon opening and remains pending until she confirms. The eight scenario buttons each start a new run. Use only fictional inputs.

If activation is blocked, replace `python` in subsequent commands with `.\.venv\Scripts\python.exe`. On Linux or macOS use `python3.12 -m venv .venv` and `source .venv/bin/activate`.

## Reproduce the full run

Docker Compose runs PostgreSQL 16, MongoDB 7 and a CPU-only llama.cpp server. Download the [Qwen 2.5 0.5B Instruct GGUF](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) once. The helper verifies the Q4_K_M download against the checksum of the tested file. The weights stay on the local machine. Allow disk space for the images and the 491 MB model.

```powershell
python get_model.py
docker compose --profile llm up -d --wait
python main.py --db --mode local
python main.py --db --mode local --web
```

Stop a running web server with Ctrl+C before launching another one. To stop the containers while retaining the volumes, run `docker compose --profile llm stop`. The fixed development credentials and loopback ports in [compose.yaml](compose.yaml) are for an isolated laptop only.

| Option | Purpose |
|---|---|
| No arguments | Replay ten deterministic calls in memory. No model or external service needed. |
| `--play` | Choose visits, type keypad responses and follow up interactively in the terminal. |
| `--web` | One shared browser simulation on the local machine. |
| `--mode rules` | Default. Parse the documented example vocabulary using Python. |
| `--mode local` | LangChain calls local Qwen with a structured Pydantic schema. Inference errors surface to the caller. |
| `--mode auto` | Try the local model. Fall back to the deterministic parser on errors and record the source. |
| `--db` | Persist in both databases. Without this flag everything stays in memory. |
| `--cases` | Run all eight cases in independent sessions. |
| `--db --mode local --record` | Regenerate the demo, database and test evidence from fresh sessions. |
| `--session NAME` | Resume an existing database session from the CLI on the same day. Use a fresh ID on a new day. |

## How decisions work

- **Calling** maps keys 1, 2 and 3 to confirmation, cancellation and rescheduling. A blank response means no answer. One unsuccessful attempt allows one retry. A second routes to review. A do-not-call request cancels retries without cancelling the appointment.
- **Detail** uses a LangChain prompt and structured output for issue, landmark and slot. The model cannot write to a database. A slot must be identifiable in the input. Missing fields trigger a follow-up. The model is small and benefits from short phrases separated by commas.
- **Retrieval** matches bilingual phrases in the [FAQ and sample prices](data/faq.json). Local mode asks the model to quote the matching passage. If its wording differs, the approved passage is returned verbatim. A missing answer is escalated. The inspection charge alone cannot establish a repair total.
- **Decision** checks intent and availability. Unknown prices, contradictory intent, vague timing and safety alerts create a review ticket and pause dispatch. A safety alert can bypass the model. A failed move leaves the original reservation intact.
- **Schedule assumptions** use India time and four non-overlapping two-hour windows from 10 am to 6 pm. Technicians are interchangeable in this demo. The first waiting customer who requested the released time receives a pending reservation. Waiting customers have no slot until assigned. Each simulation is isolated by session ID.
- **Boundaries** include a text keypad instead of telephony, one-day sessions, simulated retry decisions and a human queue without an external dispatch service. Real callbacks, consent, authentication, retention and production retries are covered in the [integration design](docs/integration.pdf).

## Inspect the storage

[PostgreSQL schema](db/schema.sql) · [Tomorrow by technician](db/tomorrow.sql) · [MongoDB handoff query](db/handoffs.js)

PostgreSQL holds customers, technicians, visits, slots, the ordered waitlist, call responses and active assignments. Foreign keys keep each visit tied to a known customer. A transaction records the response, releases the slot and promotes the next waiting customer together. A revision check prevents stale writes. A unique constraint on session, technician, date and slot rejects collisions. One visit can hold only one slot. Cancelled visits remain in history. The demo rewrites each small session’s schedule and waiting rows in one transaction. A larger system should update the affected rows only.

MongoDB keeps a whole conversation in one document. A missed call can have an empty transcript while an urgent case can include extracted fields, a one-line reason and a nested ticket. Reviewers can fetch a complete case without joining several tables. SQL retains the event document as an outbox until it is mirrored. Upserting the same session and event IDs makes replay safe. The next commit or report retries any pending mirror. The [recorded report](evidence/database.json) contains the actual SQL results, a saved MongoDB document and the handoff query results. To inspect your own session, use the ID printed by the CLI.

```python
from storage import Database
db = Database()
report = db.report(input("Session ID: ").strip())
print(report["schedule"])
print(report["example"])
print(report["handoffs"])
```

## Verification

```powershell
python main.py --cases
python -m unittest discover -v
docker compose up -d --wait postgres mongo
$env:STARKPY_DB_TEST = "1"
python -m unittest discover -v
```

The second test command includes database integration tests, simultaneous requests for the last slot, duplicate callbacks and a direct constraint check. See the [test log](evidence/test-run.txt) and [full case records](evidence/cases.json). The [ten JSONL examples](data/training.jsonl) use the same three output fields as the detail agent. No fine-tuning is required.

## Execution traces

[Successful local run](evidence/trace-success.json) · [Local timeout run](evidence/trace-failure.json)

The second trace injects a timeout before any change is committed. Correctly routing a customer to a person is a successful business outcome. The local event files are distinct from hosted LangSmith runs.

To create hosted links, add your own `LANGSMITH_API_KEY` to a local `.env` using [.env.example](.env.example) as a guide. With the local model running, run `python share_traces.py --mode local --share`. The command sends only two built-in synthetic examples, verifies their final statuses and enables public read links in `evidence/langsmith.md`. Run without `--share` for local files only. Keep secrets and real customer data out of the repository.

## Credits

Built with AI coding assistance. Mock records and controlled failures are included so the decisions can be reproduced.
