# Eight simulated calls

Visit date 2026-12-30 IST. Each case starts from the same independent seed.
See [the recorded calls](cases.json) for input, transcript, before/after and routing details.

| Case | Key | Expected | Actual | Handoff | Reason | Result |
|---|---|---|---|---|---|---|
| Wrong key | 7 | repeat_menu | repeat_menu | False | Invalid key. Repeat the menu once. | PASS |
| No answer | No answer | retry_later | retry_later | False | No answer. Keep the booking and allow one later attempt. | PASS |
| Changed intent | 1 | clarify_intent | clarify_intent | True | Keypad choice conflicts with the latest statement. | PASS |
| Vague time | 3 | clarify_time | clarify_time | True | A vague time cannot reserve a new slot. | PASS |
| Full slot | 3 | slot_full | slot_full | False | All technicians are busy. Original booking retained. | PASS |
| Burning smell | 1 | urgent_review | urgent_review | True | Possible appliance hazard. Pause dispatch for human review. | PASS |
| Unknown cost | 1 | unknown_price_or_faq | unknown_price_or_faq | True | FAQ has no supported answer. No estimate issued. | PASS |
| Opt out | 1 | do_not_call | do_not_call | False | Contact suppressed. The appointment is unchanged. | PASS |
