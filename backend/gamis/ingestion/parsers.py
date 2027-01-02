"""Size-bounded adapters and an fd-relative reader for an operator's intake directory."""
from __future__ import annotations

import csv
import io
import json
import os
import re
import stat
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePath

from pydantic import ValidationError

from .models import EventInput, ImportOptions, IngestionError

_REQUIRED = frozenset({"timestamp", "host", "service", "event_type", "severity", "message"})
_SEVERITY = "emergency alert critical error warning notice info debug".split()
_LEVEL = {"warn": "warning", "fatal": "critical", "severe": "error", "err": "error"}
_TIMESTAMP = re.compile(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-]\d\d:\d\d)?\Z")
_SYSLOG = re.compile(r"^<(?P<pri>[0-9]{1,3})>1 (?P<timestamp>[^ ]+) (?P<host>[^ ]+) (?P<service>[^ ]+) "
                     r"(?P<pid>[^ ]+) (?P<event>[^ ]+) - (?P<message>.+)$")


@dataclass(frozen=True)
class ParsedRow:
    reference: str
    value: dict | None
    reason: str | None = None


def read_authorized(root: Path, name: str, limit: int) -> bytes:
    """Open each path component without following links. Snapshot only bounded regular files."""
    if not hasattr(os, "O_NOFOLLOW") or os.open not in os.supports_dir_fd:
        raise IngestionError("SAFE_FILE_OPEN_UNAVAILABLE")
    parts = PurePath(name).parts
    if not parts or PurePath(name).is_absolute() or ".." in parts or "\x00" in name:
        raise IngestionError("INPUT_PATH_DENIED")
    anchor = root.absolute()
    if ".." in anchor.parts:
        raise IngestionError("INPUT_PATH_DENIED")
    directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    directory = os.open(anchor.anchor, directory_flags)
    try:
        for part in (*anchor.parts[1:], *parts[:-1]):
            child = os.open(part, directory_flags, dir_fd=directory)
            os.close(directory)
            directory = child
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        with os.fdopen(fd, "rb") as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
                raise IngestionError("INPUT_NOT_REGULAR")
            if before.st_size > limit:
                raise IngestionError("INPUT_TOO_LARGE")
            data = stream.read(limit + 1)
            after = os.fstat(stream.fileno())
            if len(data) > limit:
                raise IngestionError("INPUT_TOO_LARGE")
            if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
                    after.st_size, after.st_mtime_ns, after.st_ctime_ns) or before.st_size != len(data):
                raise IngestionError("INPUT_CHANGED_DURING_READ")
            return data
    except OSError:
        raise IngestionError("INPUT_PATH_DENIED") from None
    finally:
        os.close(directory)


def parse_json(text: str, max_depth: int):
    depth, quoted, escaped = 0, False, False
    for char in text:
        if quoted:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                quoted = False
        elif char == '"':
            quoted = True
        elif char in "[{":
            depth += 1
            if depth > max_depth:
                raise IngestionError("JSON_DEPTH_LIMIT")
        elif char in "]}":
            depth -= 1
            if depth < 0:
                raise IngestionError("INVALID_JSON")

    def object_from_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise IngestionError("DUPLICATE_JSON_KEY")
            result[key] = value
        return result

    def invalid_constant(_constant):
        raise IngestionError("INVALID_JSON_NUMBER")

    try:
        return json.loads(text, object_pairs_hook=object_from_pairs, parse_constant=invalid_constant)
    except (ValueError, RecursionError):
        raise IngestionError("INVALID_JSON") from None


def rows(content: bytes, options: ImportOptions):
    """Yield logical rows, bounding input bytes independently from parser field sizes."""
    try:
        decoded = content.decode(options.encoding, errors="strict")
    except UnicodeError:
        raise IngestionError("INVALID_ENCODING") from None
    if not decoded.strip():
        return
    lines = io.StringIO(decoded, newline="")
    adapter = _csv_rows if options.format == "csv" else _structured_rows
    for index, row in enumerate(adapter(lines, decoded, options), 1):
        if index > options.max_records:
            raise IngestionError("RECORD_COUNT_LIMIT")
        yield row


def _csv_rows(lines, _decoded, options):
    reader = csv.reader(lines, strict=True)
    try:
        headers = next(reader)
        if (not headers or len(set(headers)) != len(headers) or any(not column or len(column) > 256 for column in headers)):
            raise IngestionError("INVALID_CSV_HEADER")
        columns = options.columns or {name: name for name in headers}
        if (not _REQUIRED <= columns.keys() or not columns.keys() <= EventInput.model_fields.keys()
                or not set(columns.values()) <= set(headers)):
            raise IngestionError("INVALID_CSV_HEADER")
        end = reader.line_num
        for fields in reader:
            reference = f"lines:{end + 1}-{reader.line_num}"
            end = reader.line_num
            if len(fields) != len(headers):
                yield ParsedRow(reference, None, "CSV_COLUMN_COUNT")
                continue
            if sum(len(value.encode("utf-8")) for value in fields) > options.max_record_bytes:
                yield ParsedRow(reference, None, "RECORD_SIZE_LIMIT")
                continue
            raw = dict(zip(headers, fields))
            item = {name: raw[column] for name, column in columns.items()}
            if not item.get("record_id"):
                item.pop("record_id", None)
            if "schema_version" in item and item["schema_version"] == "1":
                item["schema_version"] = 1
            if "attributes" in item:
                try:
                    item["attributes"] = parse_json(item["attributes"] or "{}", options.max_depth)
                except IngestionError as exc:
                    yield ParsedRow(reference, None, str(exc))
                    continue
            yield ParsedRow(reference, item)
    except csv.Error:
        raise IngestionError("CSV_STRUCTURE_INVALID") from None


def _structured_rows(lines, decoded, options):
    if options.format == "json":
        value = parse_json(decoded, options.max_depth)
        if isinstance(value, dict) and "events" in value:
            if set(value) != {"schema_version", "events"} or type(value["schema_version"]) is not int or value["schema_version"] != 1:
                raise IngestionError("UNSUPPORTED_DOCUMENT_SCHEMA")
            value = value["events"]
            if not isinstance(value, list):
                raise IngestionError("INVALID_JSON_DOCUMENT")
        values = value if isinstance(value, list) else [value]
        for index, entry in enumerate(values, 1):
            reference = f"record:{index}"
            if not isinstance(entry, dict):
                yield ParsedRow(reference, None, "EXPECTED_OBJECT")
            elif len(json.dumps(entry, ensure_ascii=True).encode("ascii")) > options.max_record_bytes:
                yield ParsedRow(reference, None, "RECORD_SIZE_LIMIT")
            else:
                yield ParsedRow(reference, entry)
        return
    for index, raw in enumerate(lines, 1):
        reference = f"line:{index}"
        if len(raw.encode("utf-8")) > options.max_record_bytes:
            yield ParsedRow(reference, None, "RECORD_SIZE_LIMIT")
            continue
        try:
            entry = _syslog(raw.rstrip("\r\n")) if options.format == "syslog" else parse_json(raw, options.max_depth)
            if not isinstance(entry, dict):
                raise IngestionError("EXPECTED_OBJECT")
            yield ParsedRow(reference, entry)
        except IngestionError as exc:
            yield ParsedRow(reference, None, str(exc))


def _syslog(line):
    match = _SYSLOG.fullmatch(line)
    if match is None or int(match["pri"]) > 191:
        raise IngestionError("INVALID_SYSLOG_FRAME")
    pri = int(match["pri"])
    if match["host"] == "-" or match["service"] == "-":
        raise IngestionError("MISSING_FIELD")
    return {"timestamp": match["timestamp"], "host": match["host"], "service": match["service"],
            "event_type": match["event"] if match["event"] != "-" else "syslog-event",
            "severity": _SEVERITY[pri % 8], "message": match["message"], "attributes": {"facility": pri // 8}}


def normalize(raw: dict, options: ImportOptions) -> tuple[EventInput, str, str, str]:
    if not _REQUIRED <= raw.keys():
        raise IngestionError("MISSING_FIELD")
    if "schema_version" in raw and (type(raw["schema_version"]) is not int or raw["schema_version"] != 1):
        raise IngestionError("UNSUPPORTED_RECORD_SCHEMA")
    try:
        event = EventInput.model_validate(raw)
    except ValidationError:
        raise IngestionError("INVALID_RECORD_SCHEMA") from None
    value = event.timestamp
    if not _TIMESTAMP.fullmatch(value):
        raise IngestionError("INVALID_TIMESTAMP")
    offset = "+00:00" if value.endswith("Z") else value[-6:] if value[-6] in "+-" else options.assumed_offset
    if offset is None or offset == "-00:00":
        raise IngestionError("TIMEZONE_REQUIRED")
    if not re.fullmatch(r"[+-](?:0[0-9]|1[0-3]):[0-5][0-9]|[+-]14:00", offset):
        raise IngestionError("INVALID_TIMESTAMP")
    try:
        aware = datetime.fromisoformat(value if value.endswith("Z") or value[-6] in "+-" else value + offset)
        timestamp = aware.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")
    except (ValueError, OverflowError):
        raise IngestionError("INVALID_TIMESTAMP") from None
    severity = event.severity.strip().lower()
    severity = _LEVEL.get(severity, severity)
    if severity not in _SEVERITY:
        raise IngestionError("INVALID_SEVERITY")
    return event, timestamp, offset, severity
