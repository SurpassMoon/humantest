import os
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

NAME = re.compile(r"[a-zA-Z_][\w-]*")
REFERENCE = re.compile(r"\$\{([^{}]+)\}")
ROLES = {"button", "link", "heading", "textbox", "searchbox", "checkbox",
         "radio", "combobox", "option", "tab", "listitem", "status", "alert"}
OPERATIONS = {"goto", "click", "type", "press", "scroll"}
CHECKS = {"visible", "text", "url"}


class SpecError(ValueError):
    """Invalid action or case declaration."""


@dataclass
class Case:
    name: str
    steps: list[dict]


def mapping(value, where):
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        raise SpecError(f"{where}: expected a mapping with string keys")
    return value


def sequence(value, where):
    if not isinstance(value, list) or not value:
        raise SpecError(f"{where}: expected a nonempty list")
    return value


def string(value, where):
    if not isinstance(value, str) or not value.strip():
        raise SpecError(f"{where}: expected a nonempty string")
    return value


def parse_yaml(text, where):
    try:
        return yaml.safe_load(text)
    except yaml.YAMLError as error:
        raise SpecError(f"{where}: invalid YAML ({error.problem if hasattr(error, 'problem') else type(error).__name__})") from None


def read_yaml(path):
    return parse_yaml(path.read_text(encoding="utf-8-sig"), path)


def validate_target(value, where):
    target = mapping(value, where)
    keys = set(target)
    if keys in ({"role", "name"}, {"role"}):
        if string(target["role"], where) not in ROLES:
            raise SpecError(f"{where}: unsupported role")
    elif keys not in ({"label"}, {"text"}):
        raise SpecError(f"{where}: expected role/name, label, or text")
    for item in target.values():
        string(item, where)
    return target


def validate_action(value, where):
    action = mapping(value, where)
    name = string(action.get("name"), where)
    if not NAME.fullmatch(name):
        raise SpecError(f"{where}: invalid action name")
    for key, value in mapping(action.get("inputs", {}), where).items():
        item = mapping(value, f"{where}: input {key}")
        if not NAME.fullmatch(key) or set(item) - {"required", "default", "secret"}:
            raise SpecError(f"{where}: invalid input {key}")
        if any(flag in item and type(item[flag]) is not bool for flag in ("required", "secret")):
            raise SpecError(f"{where}: input {key} flags must be boolean")
        if "default" in item and (item.get("secret") or not isinstance(item["default"], str)):
            raise SpecError(f"{where}: invalid default for {key}")
    for section, operations in (("steps", OPERATIONS), ("success", CHECKS)):
        for index, item in enumerate(sequence(action.get(section), f"{where}: {section}"), 1):
            location = f"{where}: {section} {index}"
            step = mapping(item, location)
            op = string(step.get("op"), location)
            if op not in operations:
                raise SpecError(f"{location}: unsupported operation {op}")
            if op in {"click", "type", "visible", "text"}:
                validate_target(step.get("target"), location)
            if op in {"goto", "press", "type", "text", "url"}:
                string(step.get("value"), location)
            if op == "scroll" and type(step.get("pixels")) is not int:
                raise SpecError(f"{location}: scroll requires integer pixels")
    for key, value in mapping(action.get("outputs", {}), where).items():
        if not NAME.fullmatch(key):
            raise SpecError(f"{where}: invalid output name")
        string(value, where)
    evidence = mapping(action.get("evidence", {}), where)
    if set(evidence) - {"screenshot", "trace"} or any(type(flag) is not bool for flag in evidence.values()):
        raise SpecError(f"{where}: evidence must declare boolean screenshot and trace flags")
    return action


def load_actions(directory):
    actions = {}
    for path in sorted(Path(directory).glob("*.y*ml")):
        action = validate_action(read_yaml(path), path)
        name = action["name"]
        if name in actions:
            raise SpecError(f"{path}: duplicate action {name}")
        actions[name] = action
    if not actions:
        raise SpecError(f"{directory}: no action files found")
    return actions


def validate_arguments(action, arguments):
    fields = action.get("inputs", {})
    for key in arguments.keys() - fields.keys():
        raise SpecError(f"unknown input {key}")
    for key, rule in fields.items():
        if key not in arguments:
            if rule.get("required") and "default" not in rule:
                raise SpecError(f"missing required input {key}")
            continue
        value = arguments[key]
        if not isinstance(value, str):
            raise SpecError(f"input {key} must be a string")
        match = REFERENCE.fullmatch(value)
        if rule.get("secret") and (not match or not NAME.fullmatch(match[1])):
            raise SpecError(f"secret input {key} requires an environment reference")


def validate_case(value, actions, name):
    case = mapping(value, name)
    steps = sequence(case.get("steps"), f"{name}: steps")
    for index, item in enumerate(steps, 1):
        where = f"{name}: case step {index}"
        step = mapping(item, where)
        action_name = string(step.get("use"), where)
        if action_name not in actions or set(step) - {"use", "with"}:
            raise SpecError(f"{where}: unknown action or unsupported fields ({action_name})")
        try:
            validate_arguments(actions[action_name], mapping(step.get("with", {}), where))
        except SpecError as error:
            raise SpecError(f"{where} ({action_name}): {error}") from None
    return Case(string(case.get("name", name), name), steps)


def load_case(path, actions):
    return validate_case(read_yaml(path), actions, path.stem)


def expand(value, resolver):
    return REFERENCE.sub(lambda match: resolver(match[1]), value)


def bind(action, arguments, outputs):
    validate_arguments(action, arguments)

    def resolve(reference):
        parts = reference.split(".")
        if len(parts) == 3 and parts[0] == "outputs":
            try:
                return outputs[parts[1]][parts[2]]
            except KeyError:
                raise SpecError(f"unavailable output {reference}") from None
        if not NAME.fullmatch(reference) or reference not in os.environ:
            raise SpecError(f"environment variable {reference} is unavailable")
        return os.environ[reference]

    return {key: expand(arguments[key], resolve) if key in arguments else rule.get("default", "")
            for key, rule in action.get("inputs", {}).items()}


def from_inputs(value, inputs):
    def resolve(reference):
        key = reference.removeprefix("inputs.")
        if reference == key or key not in inputs:
            raise SpecError(f"unknown input reference {reference}")
        return inputs[key]

    return expand(value, resolve)
