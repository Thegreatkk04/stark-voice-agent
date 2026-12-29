"""Independent cases start from a fresh, fictional tomorrow."""
CASES = [
    ("Wrong key", "V01", "7", "", "repeat_menu"),
    ("No answer", "V01", "", "", "retry_later"),
    ("Changed intent", "V01", "1", "Actually, I will not be home", "clarify_intent"),
    ("Vague time", "V01", "3", "Come sometime after lunch, maybe", "clarify_time"),
    ("Full slot", "V04", "3", "Fridge not cooling, near Gate 2, 10 to 12", "slot_full"),
    ("Burning smell", "V01", "1", "There is a burning smell from the fridge", "urgent_review"),
    ("Unknown cost", "V01", "1", "How much will the repair cost?", "unknown_price_or_faq"),
    ("Opt out", "V01", "1", "Do not call me again", "do_not_call"),
]

DEMO = [
    ("V01", "1", "Fridge not cooling, near Red Gate, 10 to 12"),
    ("V02", "2", ""),
    ("V03", "3", "Water leak, near City Bank, 4 to 6 pm"),
    ("V04", "1", "What is the inspection fee?"),
    ("V05", "1", "There is a burning smell"),
    ("V06", "7", ""),
    ("V07", "", ""),
    ("V08", "1", "Do not call me again"),
    ("V09", "1", "How much will the repair cost?"),
    ("V10", "1", "एसी में पानी लीक है, मंदिर के पास, 2 से 4 बजे"),
]
