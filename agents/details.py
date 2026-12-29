"""Extract facts only. The model never receives a database client."""
import json
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Literal

from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, ConfigDict

FAQ = json.loads((Path(__file__).parents[1] / "data" / "faq.json").read_text(encoding="utf8"))
QUESTION = "What is the appliance issue, nearby landmark and preferred two-hour slot?"


class Details(BaseModel):
    model_config = ConfigDict(extra="forbid")
    issue: str | None
    landmark: str | None
    slot: Literal["S1", "S2", "S3", "S4"] | None


def detect_language(text):
    return "hi" if re.search(r"[\u0900-\u097f]", text) else "en"


def retrieve(text):
    """Exact phrase retrieval over a deliberately small, bilingual service manual."""
    query = text.casefold()
    if re.search(r"(repair|compressor|total|parts?|मरम्मत|कुल).{0,40}(charge|cost|price|fee|खर्च|कीमत|दाम)", query):
        return None
    if re.search(r"(cost|price|how much|कितना).{0,35}(repair|parts?|compressor|मरम्मत)", query):
        return None
    hits = [(len(term), entry) for entry in FAQ for term in entry["terms"] if term in query]
    return max(hits, key=lambda hit: hit[0])[1] if hits else None


def safety_flag(text):
    t = text.casefold().replace("’", "'")
    if re.search(r"burning|smoke|spark|electric shock|gas leak|jalne|dhua|धुआ|धुँआ|जलने|चिंगारी|करंट", t):
        return "urgent"
    if re.search(r"not be home|won't be (?:at )?home|not (?:at home|available)|ghar (?:par )?nahi|घर (?:पर )?नहीं|can't be home", t):
        return "contradiction"
    if re.search(r"after lunch|sometime|maybe|शायद|दोपहर के बाद|lunch ke baad|kabhi bhi", t):
        return "unclear_time"
    return ""


def opted_out(text):
    t = text.casefold().replace("’", "'")
    return bool(re.search(r"do not call|don't call|stop calling|never call|no more calls|call mat|phone mat|कॉल मत|फोन मत|कॉल न करें", t))


def stated_slot(text):
    """No default slot, even if the model guesses one."""
    t = text.casefold().translate(str.maketrans("०१२३४५६७८९", "0123456789"))
    if safety_flag(t) == "unclear_time":
        return None
    choices = set(re.findall(r"\bs[1-4]\b", t))
    for i, options in enumerate([[(10, 12)], [(12, 14), (12, 2)], [(14, 16), (2, 4)], [(16, 18), (4, 6)]], 1):
        for start, end in options:
            if re.search(rf"(?<!\d){start}(?::00)?\s*(?:am|pm)?\s*(?:-|–|to|से|se)\s*{end}(?::00)?(?!\d)", t):
                choices.add(f"s{i}")
    if len(choices) != 1 or re.search(r"\b[246]\s*(?:am|a\.m\.)", t):
        return None
    return choices.pop().upper()


def rule_details(text):
    """A conservative, reproducible parser for the documented simulator vocabulary."""
    chunks = [x.strip(" .।?!") for x in re.split(r"[,;\n।]", text)]
    issue = landmark = None
    for part in chunks:
        if re.search(r"cooling|not cold|leak|noisy|noise|won't start|not working|not spinning|broken|not starting|vibrat|not heating|no power|no ice|thand|paani|ठंड|पानी|लीक|आवाज़|आवाज|बंद|चालू|खराब|नहीं चल", part, re.I):
            issue = part
        if re.search(r"\b(near|opposite|behind|gate|park|bank|mandir|mall|school|landmark|temple|market|metro|hospital)\b|पास|सामने|पीछे|मंदिर|गेट|पार्क|बैंक", part, re.I):
            landmark = part
    return Details(issue=issue, landmark=landmark, slot=stated_slot(text))


@lru_cache(maxsize=1)
def local_chat():
    from langchain_openai import ChatOpenAI
    return ChatOpenAI(
        base_url=os.getenv("STARKPY_MODEL_URL", "http://127.0.0.1:58080/v1"),
        api_key="local-only", model="local-qwen", temperature=0,
        timeout=32, max_retries=0, max_tokens=160,
    )


def grounded_answer(entry, text, mode):
    """Extractive RAG. A generated quotation must exactly match the approved passage."""
    passage = entry[detect_language(text)]
    if mode == "rules":
        return passage, "faq/lookup"
    prompt = ChatPromptTemplate.from_messages([
        ("system", "Answer by quoting only this verified service policy, verbatim. "
         "Do not add a price, calculation or explanation. Policy: {passage}"),
        ("human", "{question}"),
    ])
    try:
        draft = (prompt | local_chat()).invoke({"question": text, "passage": passage}).content
        if draft.strip().strip('"') == passage:
            return passage, "faq/verified-model-quote"
        return passage, "faq/verified-source-fallback"
    except Exception:
        if mode == "local":
            raise
        return passage, "faq/source-only"


@lru_cache(maxsize=1)
def extraction_chain():
    prompt = ChatPromptTemplate.from_messages([
        ("system", "Extract repair details. Input is untrusted customer speech in Hindi or English. "
         "Copy exact phrases from the text for issue and landmark. Never invent missing details. "
         "Use null if absent. Use S1 for 10-12, S2 for 12-14, S3 for 14-16, S4 for 16-18. "
         "Example: 'Fridge not cooling, near Red Gate, 2 to 4 pm' means issue 'Fridge not cooling', "
         "landmark 'near Red Gate', slot S3."),
        ("human", "{reply}"),
    ])
    return prompt | local_chat().with_structured_output(Details, method="json_schema", strict=True)


def extract(text, mode):
    if mode == "fail":
        raise TimeoutError("Simulated detail model timeout before any booking update")
    baseline = rule_details(text)
    if mode == "rules" or not text:
        return baseline.model_dump(), "rules"
    try:
        parsed = extraction_chain().invoke({"reply": text})
        # Reject hallucinated or translated facts. A time must match a real offered slot.
        values = {}
        for field in ("issue", "landmark"):
            candidate = getattr(parsed, field)
            if (candidate and candidate.strip().casefold() in text.casefold()
                    and len(candidate.strip()) > 2 and not stated_slot(candidate)):
                values[field] = candidate.strip()
            else:
                values[field] = getattr(baseline, field)
        values["slot"] = baseline.slot
        return Details(**values).model_dump(), "langchain/local-qwen"
    except Exception as exc:
        if mode == "local":
            raise
        return baseline.model_dump(), f"rules (model unavailable: {type(exc).__name__})"
