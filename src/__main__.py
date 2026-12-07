"""Generate PostgreSQL DDL from a flat subset of proto3 telemetry contracts."""

import argparse
from dataclasses import dataclass
from pathlib import Path
import re

IDENT = r"[A-Za-z_][A-Za-z_0-9]*"
SYNTAX = re.compile(r'\s*syntax\s*=\s*"proto3"\s*;')
MESSAGE = re.compile(rf"\s*message\s+({IDENT})\s*\{{([^{{}}]*)\}}")
FIELD = re.compile(rf"\s*(?:(optional|repeated)\s+)?({IDENT})\s+({IDENT})\s*=\s*([1-9][0-9]*)\s*;")
SCALARS = {"bool": "boolean", "int32": "integer", "int64": "bigint",
           "float": "real", "double": "double precision", "string": "text"}


@dataclass(frozen=True)
class Field:
    """Capture a proto3 field's type, name, and presence label."""

    label: str | None
    wire_type: str
    name: str


def parse_fields(message, body):
    """Parse, validate, and order all fields of a top-level message."""
    fields, names, cursor = {}, set(), 0
    while body[cursor:].strip():
        match = FIELD.match(body, cursor)
        if not match:
            raise ValueError(f"{message}: unsupported declaration near {body[cursor:].strip()[:40]}")
        label, wire_type, name, raw_tag = match.groups()
        tag = int(raw_tag)
        if tag in fields or name in names or tag > 536870911 or 19000 <= tag <= 19999:
            raise ValueError(f"{message}.{name}: invalid or duplicate field tag or name")
        names.add(name)
        fields[tag] = Field(label, wire_type, name)
        cursor = match.end()
    return [fields[tag] for tag in sorted(fields)]


def parse(text):
    """Parse the whole contract or reject the first unsupported declaration."""
    text = re.sub(r"//[^\n]*", "", text)
    match = SYNTAX.match(text)
    if not match:
        raise ValueError('expected syntax = "proto3";')
    cursor, messages = match.end(), {}
    while text[cursor:].strip():
        match = MESSAGE.match(text, cursor)
        if not match:
            raise ValueError(f"unsupported message declaration near {text[cursor:].strip()[:40]}")
        name, body = match.groups()
        if name in messages or name in SCALARS:
            raise ValueError(f"invalid or duplicate message {name}")
        messages[name] = parse_fields(name, body)
        cursor = match.end()
    return messages


def ident(name):
    """Quote a validated proto identifier and enforce PostgreSQL's byte limit."""
    if len(name) > 63:
        raise ValueError(f"PostgreSQL identifier exceeds 63 bytes: {name}")
    return f'"{name}"'


def attributes(root_field, child_fields):
    """Generate scalar attributes for a supported repeated message."""
    if not child_fields:
        raise ValueError(f"{root_field}: empty repeated message")
    definitions = []
    for field in child_fields:
        if field.label == "repeated" or field.wire_type not in SCALARS:
            raise ValueError(f"{root_field}.{field.name}: unsupported nested field")
        definitions.append(f"{ident(field.name)} {SCALARS[field.wire_type]}")
    return definitions


def sql(messages, root):
    """Render stable PostgreSQL definitions after validating all projected fields."""
    if not messages.get(root):
        raise ValueError(f"{root}: unknown or empty root message")
    types, columns = {}, []
    for field in messages[root]:
        kind = SCALARS.get(field.wire_type)
        if kind is None:
            path = f"{root}.{field.name}"
            child_fields = messages.get(field.wire_type)
            if field.label != "repeated" or child_fields is None:
                raise ValueError(f"{path}: unsupported field type {field.wire_type}")
            type_name = field.wire_type + "_row"
            if type_name == root:
                raise ValueError(f"{path}: generated type collides with table {root}")
            kind = ident(type_name)
            if kind not in types:
                types[kind] = attributes(path, child_fields)
        array = "[]" if field.label == "repeated" else ""
        nullability = "NULL" if field.label == "optional" else "NOT NULL"
        columns.append(f"{ident(field.name)} {kind}{array} {nullability}")
    definitions = [statement(f"CREATE TYPE {name} AS", fields) for name, fields in types.items()]
    definitions.append(statement(f"CREATE TABLE {ident(root)}", columns))
    return "\n\n".join(definitions)


def statement(prefix, items):
    """Format a SQL statement with one column or attribute per line."""
    return prefix + " (\n  " + ",\n  ".join(items) + "\n);"


def main():
    """Read the selected root contract and emit the target DDL."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("contract", type=Path)
    parser.add_argument("message")
    args = parser.parse_args()
    try:
        ddl = sql(parse(args.contract.read_text(encoding="utf-8")), args.message)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(ddl)


if __name__ == "__main__":
    main()
