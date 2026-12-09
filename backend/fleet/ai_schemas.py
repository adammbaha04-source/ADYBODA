"""Groq/OpenAI-compatible function schemas for read-only AdyBoda analytics."""

DATE = {"type": "string", "description": "Tarehe YYYY-MM-DD. Hiari; ikiwa haipo tumia leo."}
RANGE_PROPS = {
    "date_from": {"type": "string", "description": "Tarehe ya kuanzia YYYY-MM-DD."},
    "date_to": {"type": "string", "description": "Tarehe ya mwisho YYYY-MM-DD."},
}

TOOLS = [
    {"type": "function", "function": {"name": "get_today_challenges", "description": "Pata changamoto zilizoripotiwa leo kwenye magari ambayo mtumiaji anaruhusiwa kuona.", "parameters": {"type": "object", "properties": {}, "additionalProperties": False}}},
    {"type": "function", "function": {"name": "get_today_services", "description": "Pata service zilizorekodiwa leo kwenye magari yanayoonekana kwa mtumiaji.", "parameters": {"type": "object", "properties": {}, "additionalProperties": False}}},
    {"type": "function", "function": {"name": "get_services", "description": "Chambua gharama za service zilizotokea kwa kipindi. Jibu lina jumla ya gharama, kiasi kilicholipwa na kiasi ambacho hakijalipwa. Usizidi siku 366.", "parameters": {"type": "object", "properties": RANGE_PROPS, "required": ["date_from", "date_to"], "additionalProperties": False}}},
    {"type": "function", "function": {"name": "get_income_summary", "description": "Jumla ya marejesho ya mapato yaliyorekodiwa kwa kipindi cha tarehe.", "parameters": {"type": "object", "properties": RANGE_PROPS, "required": ["date_from", "date_to"], "additionalProperties": False}}},
    {"type": "function", "function": {"name": "get_payments_summary", "description": "Tofautisha fedha zilizolipwa, malipo ya deni la zamani, madereva kurejesha deni kwa mmiliki, na madeni ambayo bado hayajalipwa.", "parameters": {"type": "object", "properties": RANGE_PROPS, "required": ["date_from", "date_to"], "additionalProperties": False}}},
    {"type": "function", "function": {"name": "get_financial_summary", "description": "Muhtasari mmoja wa fedha unaotumia injini ileile ya Budget na Reports: target, mapato, gharama zilizotambuliwa, faida, deni, bajeti na kiasi kilicholipwa. Owner pekee. Tumia kwa maswali ya faida, bajeti dhidi ya matumizi, au muhtasari wa fedha.", "parameters": {"type": "object", "properties": {"from_month": {"type": "string", "description": "Mwezi wa kuanzia YYYY-MM."}, "to_month": {"type": "string", "description": "Mwezi wa mwisho YYYY-MM."}, "vehicle_id": {"type": "integer", "description": "ID ya chombo maalumu; acha bila kuweka kwa biashara nzima."}}, "required": ["from_month", "to_month"], "additionalProperties": False}}},
    {"type": "function", "function": {"name": "get_open_challenges", "description": "Pata changamoto ambazo bado hazijatatuliwa.", "parameters": {"type": "object", "properties": {}, "additionalProperties": False}}},
    {"type": "function", "function": {"name": "get_vehicle_overview", "description": "Pata orodha ya magari yanayoonekana kwa mtumiaji, target ya siku na dereva wa sasa ikiwa anapatikana.", "parameters": {"type": "object", "properties": {}, "additionalProperties": False}}},
    {"type": "function", "function": {"name": "get_personal_expenses", "description": "Pata matumizi binafsi ya mmiliki kwa kipindi. Owner pekee; manager/driver hawaruhusiwi.", "parameters": {"type": "object", "properties": RANGE_PROPS, "required": ["date_from", "date_to"], "additionalProperties": False}}},
]
