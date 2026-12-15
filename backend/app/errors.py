"""Georgian error messages and exception handlers.

Every error response has the same shape so the frontend can always show `detail`:

    {"detail": "<human readable Georgian text>",
     "errors": [{"field": "age", "message": "...", "type": "greater_than_equal"}]}   # 422 only
"""
from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

PLAYER_NOT_FOUND = "ფეხბურთელი ვერ მოიძებნა"
MODEL_UNAVAILABLE = "მოდელი დროებით მიუწვდომელია, სცადეთ მოგვიანებით"
INTERNAL_ERROR = "სერვერზე მოხდა შეცდომა"

# Georgian labels of request fields (body + query parameters)
FIELD_LABELS: dict[str, str] = {
    # PlayerInput
    "age": "ასაკი",
    "position": "პოზიცია",
    "sub_position": "ქვეპოზიცია",
    "league_id": "ლიგა",
    "league_strength": "ლიგის სიძლიერე",
    "minutes": "სათამაშო წუთები",
    "appearances": "მატჩების რაოდენობა",
    "goals": "გოლები",
    "assists": "საგოლე გადაცემები",
    "yellow_cards": "ყვითელი ბარათები",
    "red_cards": "წითელი ბარათები",
    "height_cm": "სიმაღლე",
    "foot": "წამყვანი ფეხი",
    "contract_months_left": "კონტრაქტის დარჩენილი თვეები",
    "international_caps": "მატჩები ნაკრებში",
    "peak_market_value_eur": "პიკური საბაზრო ღირებულება",
    "prev_value_eur": "წინა საბაზრო ღირებულება",
    "fc_overall": "FC საერთო რეიტინგი",
    "fc_potential": "FC პოტენციალი",
    "fc_pace": "სისწრაფე (FC)",
    "fc_shooting": "დარტყმა (FC)",
    "fc_passing": "პასი (FC)",
    "fc_dribbling": "დრიბლინგი (FC)",
    "fc_defending": "დაცვა (FC)",
    "fc_physic": "ფიზიკა (FC)",
    "market_value_eur": "ფაქტობრივი საბაზრო ღირებულება",
    # query parameters
    "q": "საძიებო ტექსტი",
    "club_id": "კლუბი",
    "age_min": "მინიმალური ასაკი",
    "age_max": "მაქსიმალური ასაკი",
    "value_min": "მინიმალური ღირებულება",
    "value_max": "მაქსიმალური ღირებულება",
    "status": "სტატუსი",
    "sort": "დალაგების ველი",
    "order": "დალაგების მიმართულება",
    "page": "გვერდი",
    "page_size": "გვერდის ზომა",
    "k": "მსგავსი ფეხბურთელების რაოდენობა",
    "ids": "ფეხბურთელების ID-ები",
    "limit": "ლიმიტი",
    "budget_max": "მაქსიმალური ბიუჯეტი",
    "include_low_minutes": "ცოტა წუთის მქონე ფეხბურთელების ჩართვა",
    "player_id": "ფეხბურთელის ID",
}

# Whole-range messages for fields whose bounds are best explained together
RANGE_MESSAGES: dict[str, str] = {
    "age": "ასაკი უნდა იყოს 15-დან 45 წლამდე",
    "age_min": "ასაკი უნდა იყოს 15-დან 45 წლამდე",
    "age_max": "ასაკი უნდა იყოს 15-დან 45 წლამდე",
    "height_cm": "სიმაღლე უნდა იყოს 140-დან 220 სმ-მდე",
    "page_size": "გვერდის ზომა უნდა იყოს 1-დან 100-მდე",
    **{
        f: f"{FIELD_LABELS[f]} უნდა იყოს 1-დან 99-მდე"
        for f in ("fc_overall", "fc_potential", "fc_pace", "fc_shooting",
                  "fc_passing", "fc_dribbling", "fc_defending", "fc_physic")
    },
}


# Cross-field rules of PlayerInput (schemas.py) -> form field the message belongs to,
# so the calculator can show it next to the right input.
CROSS_FIELD_ERRORS: dict[str, str] = {
    "league_required": "league_id",
    "sub_position_mismatch": "sub_position",
    "no_appearances": "appearances",
    "minutes_vs_appearances": "minutes",
    "goals_vs_appearances": "goals",
    "assists_vs_appearances": "assists",
    "red_cards_vs_appearances": "red_cards",
    "yellow_cards_vs_appearances": "yellow_cards",
    "peak_lt_prev": "peak_market_value_eur",
    "potential_lt_overall": "fc_potential",
}


class ApiError(Exception):
    """Domain error with a Georgian message, rendered as {"detail": message}."""

    def __init__(self, status_code: int, message: str, field: str | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.message = message
        self.field = field


def fmt_num(x: Any) -> str:
    """15.0 -> '15', 0.5 -> '0.5', 500000000 -> '500000000'."""
    if isinstance(x, float) and x.is_integer():
        return str(int(x))
    return str(x)


def translate_error(err: dict[str, Any]) -> dict[str, str]:
    """Convert one pydantic error dict into {"field", "message", "type"} with Georgian text."""
    loc = [str(p) for p in err.get("loc", ()) if p not in ("body", "query", "path")]
    field = loc[-1] if loc else ""
    # list items, e.g. ("ids", 0) -> use the parent name
    if field.isdigit() and len(loc) > 1:
        field = loc[-2]
    etype = err.get("type", "")
    field = field or CROSS_FIELD_ERRORS.get(etype, "")
    label = FIELD_LABELS.get(field, field or "მოთხოვნა")
    ctx = err.get("ctx") or {}

    if etype in ("greater_than_equal", "less_than_equal", "greater_than", "less_than") \
            and field in RANGE_MESSAGES:
        msg = RANGE_MESSAGES[field]
    elif etype == "greater_than_equal":
        msg = f"{label} უნდა იყოს მინიმუმ {fmt_num(ctx.get('ge'))}"
    elif etype == "greater_than":
        msg = f"{label} უნდა იყოს {fmt_num(ctx.get('gt'))}-ზე მეტი"
    elif etype == "less_than_equal":
        msg = f"{label} არ უნდა აღემატებოდეს {fmt_num(ctx.get('le'))}-ს"
    elif etype == "less_than":
        msg = f"{label} უნდა იყოს {fmt_num(ctx.get('lt'))}-ზე ნაკლები"
    elif etype == "missing":
        msg = f"სავალდებულო ველი „{label}“ არ არის მითითებული"
    elif etype in ("int_type", "int_parsing", "int_from_float"):
        msg = f"{label} უნდა იყოს მთელი რიცხვი"
    elif etype in ("float_type", "float_parsing", "decimal_parsing"):
        msg = f"{label} უნდა იყოს რიცხვი"
    elif etype == "finite_number":
        msg = f"{label} უნდა იყოს სასრული რიცხვი"
    elif etype == "string_type":
        msg = f"{label} უნდა იყოს ტექსტი"
    elif etype in ("string_too_long",):
        msg = f"{label} ძალიან გრძელია (მაქს. {ctx.get('max_length')} სიმბოლო)"
    elif etype in ("string_too_short",):
        msg = f"{label} არ შეიძლება იყოს ცარიელი"
    elif etype in ("literal_error", "enum"):
        expected = str(ctx.get("expected", "")).replace(" or ", " ან ")
        msg = f"{label}: დაუშვებელი მნიშვნელობა. დასაშვებია: {expected}"
    elif etype == "json_invalid":
        msg = "მოთხოვნის სხეული არ არის ვალიდური JSON"
    elif etype in ("model_attributes_type", "dict_type", "model_type"):
        msg = "მოთხოვნის სხეული უნდა იყოს JSON ობიექტი"
    else:
        # PydanticCustomError from our own validators already carries Georgian text
        raw = str(err.get("msg", ""))
        msg = raw if _is_georgian(raw) else f"{label}: არასწორი მნიშვნელობა"
    return {"field": field, "message": msg, "type": etype}


def _is_georgian(text: str) -> bool:
    return any("Ⴀ" <= ch <= "ჿ" for ch in text)


def install_error_handlers(app: FastAPI) -> None:
    """Register handlers so that every error body is {"detail": <Georgian text>, ...}."""

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [translate_error(e) for e in exc.errors()]
        # de-duplicate (e.g. same message for ge and le) while keeping order
        seen: set[str] = set()
        unique = [e for e in errors if not (e["message"] in seen or seen.add(e["message"]))]
        return JSONResponse(
            status_code=422,
            content={"detail": "; ".join(e["message"] for e in unique), "errors": unique},
        )

    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        content: dict[str, Any] = {"detail": exc.message}
        if exc.status_code == 422:
            content["errors"] = [{"field": exc.field or "", "message": exc.message, "type": "value_error"}]
        return JSONResponse(status_code=exc.status_code, content=content)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        # Unknown routes etc. -> Georgian text instead of "Not Found"
        default = {404: "მოთხოვნილი რესურსი ვერ მოიძებნა", 405: "მეთოდი არ არის დაშვებული"}
        detail = exc.detail if isinstance(exc.detail, str) and _is_georgian(exc.detail) \
            else default.get(exc.status_code, str(exc.detail))
        return JSONResponse(status_code=exc.status_code, content={"detail": detail},
                            headers=getattr(exc, "headers", None))

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:  # pragma: no cover
        import logging

        logging.getLogger("scoutvalue").exception("Unhandled error: %s", exc)
        return JSONResponse(status_code=500, content={"detail": INTERNAL_ERROR})
