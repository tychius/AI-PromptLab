from __future__ import annotations

import re
from typing import Any

from app.models import PromptVariant, TaskItem

from .utils import stable_hash


VARIABLE_RE = re.compile(r"{{\s*([a-zA-Z0-9_]+)\s*}}")


class PromptRenderError(ValueError):
    pass


def task_variables(task_item: TaskItem) -> dict[str, Any]:
    payload = task_item.input_payload or {}
    variables = dict(payload)
    if "input_text" not in variables:
        variables["input_text"] = payload.get("text", "")
    variables["task_external_id"] = task_item.external_id
    return variables


def _replace(template: str, variables: dict[str, Any]) -> str:
    missing: list[str] = []

    def replacer(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in variables:
            missing.append(key)
            return match.group(0)
        value = variables[key]
        if isinstance(value, (dict, list)):
            from .utils import stable_json

            return stable_json(value)
        return "" if value is None else str(value)

    rendered = VARIABLE_RE.sub(replacer, template or "")
    if missing:
        raise PromptRenderError(f"Missing prompt variable(s): {', '.join(sorted(set(missing)))}")
    return rendered


def render_prompt(prompt_variant: PromptVariant, task_item: TaskItem) -> dict[str, Any]:
    variables = task_variables(task_item)
    messages = [
        {"role": "system", "content": _replace(prompt_variant.system_message, variables)},
        {"role": "developer", "content": _replace(prompt_variant.developer_message, variables)},
        {"role": "user", "content": _replace(prompt_variant.user_message_template, variables)},
    ]
    payload = {
        "messages": messages,
        "examples": prompt_variant.examples or [],
        "output_schema": prompt_variant.output_schema or {},
        "task_item_id": task_item.id,
        "prompt_variant_id": prompt_variant.id,
    }
    payload["hash"] = stable_hash(payload)
    return payload

