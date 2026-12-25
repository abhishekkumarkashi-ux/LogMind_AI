import json
import re
import traceback
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from .redaction import redact, sanitize

ID = re.compile(r"[A-Za-z0-9_.:-]{1,128}")
FIELDS = {
    "request_id",
    "span_id",
    "trace_id",
    "environment",
    "source",
    "error_type",
    "status_code",
    "response_time_ms",
    "stack_trace",
}


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


def validate(value, depth=0):
    if depth > 8:
        raise ValueError
    if isinstance(value, dict):
        if len(value) > 100:
            raise ValueError
        for key, item in value.items():
            if not isinstance(key, str) or len(key) > 128:
                raise ValueError
            validate(item, depth + 1)
    elif isinstance(value, list):
        if len(value) > 100:
            raise ValueError
        for item in value:
            validate(item, depth + 1)
    elif value is not None and not isinstance(value, (str, int, float, bool)):
        raise ValueError


def event(
    level,
    message,
    service,
    *,
    event_id=None,
    metadata=None,
    timestamp=None,
    exc_info=None,
    **fields,
):
    identifier = uuid4().hex if event_id is None else event_id
    if not ID.fullmatch(identifier) or redact(identifier) != identifier:
        raise ValueError
    if level not in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"):
        raise ValueError
    if not isinstance(message, str) or not message.strip():
        raise ValueError
    stamp = timestamp if timestamp is not None else datetime.now(UTC)
    if (
        stamp.utcoffset() is None
        or stamp.astimezone(UTC).year < 1970
        or stamp > datetime.now(UTC) + timedelta(minutes=5)
    ):
        raise ValueError
    if exc_info and exc_info[1] is not None:
        fields["error_type"] = type(exc_info[1]).__name__
        fields["stack_trace"] = "".join(traceback.format_exception(*exc_info))
    if metadata is None:
        metadata = {}
    if not isinstance(metadata, dict):
        raise ValueError
    extra = {**metadata, **{k: v for k, v in fields.items() if k not in FIELDS}}
    validate(extra)
    extra = sanitize(extra)
    if len(encode(extra)) > 16384:
        raise ValueError
    data = dict(
        event_id=identifier,
        level=level,
        message=redact(message)[:8192],
        timestamp=stamp.astimezone(UTC).isoformat(),
        metadata=extra,
        service=service,
    )
    for name in FIELDS:
        value = fields.get(name)
        if value is None:
            continue
        if name == "status_code":
            if type(value) is not int or not 100 <= value <= 599:
                raise ValueError
        elif name == "response_time_ms":
            if type(value) not in (int, float) or not 0 <= value <= 86400000:
                raise ValueError
        elif name.endswith("_id"):
            if not ID.fullmatch(value) or redact(value) != value:
                raise ValueError
        else:
            if not isinstance(value, str) or not value.strip():
                raise ValueError
            value = redact(value)[: 16384 if name == "stack_trace" else 100]
        data[name] = value
    return identifier, encode(data)
