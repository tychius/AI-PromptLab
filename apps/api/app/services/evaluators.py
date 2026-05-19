from __future__ import annotations

import json
from typing import Any


SCHEMA_FIELDS = ["person_name", "company", "date", "requested_action", "urgency"]
URGENCY_VALUES = {"low", "medium", "high", "unknown"}


def parse_json_raw(raw_text: str) -> tuple[dict[str, Any] | None, str | None]:
    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        return None, str(exc)
    if not isinstance(parsed, dict):
        return None, "JSON output is not an object."
    return parsed, None


def evaluate_structured_output(raw_text: str, expected: dict[str, Any] | None) -> dict[str, Any]:
    parsed, parse_error = parse_json_raw(raw_text)
    expected = expected or {}
    valid_json = parsed is not None
    keys = set(parsed.keys()) if parsed else set()
    missing = [field for field in SCHEMA_FIELDS if field not in keys]
    extra = sorted(keys - set(SCHEMA_FIELDS))
    urgency_valid = parsed is not None and parsed.get("urgency") in URGENCY_VALUES
    type_valid = parsed is not None and all(parsed.get(field) is None or isinstance(parsed.get(field), str) for field in SCHEMA_FIELDS)
    schema_compliant = valid_json and not missing and not extra and urgency_valid and type_valid
    exact_matches = 0
    comparable = 0
    if parsed:
      for field in SCHEMA_FIELDS:
          if field in expected:
              comparable += 1
              if normalize(parsed.get(field)) == normalize(expected.get(field)):
                  exact_matches += 1
    field_accuracy = exact_matches / comparable if comparable else 0.0
    required_present_rate = (len(SCHEMA_FIELDS) - len(missing)) / len(SCHEMA_FIELDS)
    overall = round((0.25 * float(valid_json)) + (0.25 * float(schema_compliant)) + (0.35 * field_accuracy) + (0.15 * required_present_rate), 4)
    return {
        "valid_json": valid_json,
        "schema_compliant": schema_compliant,
        "required_fields_present": required_present_rate,
        "hallucinated_extra_fields": len(extra),
        "field_exact_match_accuracy": round(field_accuracy, 4),
        "missing_field_count": len(missing),
        "extra_field_count": len(extra),
        "missing_fields": missing,
        "extra_fields": extra,
        "parse_error": parse_error,
        "overall_score": overall,
    }


def normalize(value: Any) -> str:
    if value is None:
        return "null"
    return str(value).strip().lower()


def aggregate_results(metrics: list[dict[str, Any]]) -> dict[str, Any]:
    if not metrics:
        return {
            "run_count": 0,
            "valid_json_rate": 0,
            "schema_compliance_rate": 0,
            "field_accuracy": 0,
            "missing_field_count": 0,
            "extra_field_count": 0,
            "overall_score": 0,
        }

    def avg(key: str) -> float:
        return round(sum(float(item.get(key, 0)) for item in metrics) / len(metrics), 4)

    return {
        "run_count": len(metrics),
        "valid_json_rate": avg("valid_json"),
        "schema_compliance_rate": avg("schema_compliant"),
        "field_accuracy": avg("field_exact_match_accuracy"),
        "missing_field_count": avg("missing_field_count"),
        "extra_field_count": avg("extra_field_count"),
        "overall_score": avg("overall_score"),
    }

