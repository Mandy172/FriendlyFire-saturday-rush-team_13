"""Structured logging for the app. One logger per area ("pawna.chat", "pawna.voice", ...), written to stderr as
text or JSON lines (config.LOG_JSON). A filter removes secrets and phone numbers from every record, so a log line can
never carry the API key, the owner password or a customer's full number."""
from __future__ import annotations

import json
import logging
import re
import sys
from datetime import datetime, timezone

import config

ROOT_LOGGER = "pawna"
# A 10-digit mobile, optionally +91 and one space or dash in the middle ("98765 43210").
PHONE_RE = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?([6-9]\d)(\d{3}[\s-]?\d{2})(\d{3})(?!\d)")


def redact(text: str) -> str:
    """Remove secret values and mask 10-digit phone numbers (98XXXXX210)."""
    text = str(text)
    for name in config.SECRET_NAMES:
        value = config.secret(name)
        if value and len(value) >= 4:
            text = text.replace(value, "***")
    return PHONE_RE.sub(lambda m: f"{m.group(1)}XXXXX{m.group(3)}", text)


class RedactFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        """Rewrite the record's message with secrets and phone numbers removed."""
        record.msg = redact(record.getMessage())
        record.args = ()
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        """One JSON object per line: time, level, logger, message and any extra fields."""
        entry = {"time": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="seconds"),
                 "level": record.levelname.lower(), "logger": record.name, "message": record.getMessage()}
        entry.update(getattr(record, "fields", {}) or {})
        return json.dumps(entry, ensure_ascii=False)


def _setup() -> logging.Logger:
    root = logging.getLogger(ROOT_LOGGER)
    if not root.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(JsonFormatter() if config.LOG_JSON
                             else logging.Formatter("[%(asctime)s] %(name)s %(levelname)s: %(message)s",
                                                    "%Y-%m-%d %H:%M:%S"))
        handler.addFilter(RedactFilter())
        root.addHandler(handler)
        if root.level == logging.NOTSET:  # tests may have set it already
            root.setLevel(getattr(logging, config.LOG_LEVEL, logging.INFO))
        root.propagate = False
    return root


def get_logger(area: str) -> logging.Logger:
    """Logger for one area of the app, e.g. get_logger("chat")."""
    _setup()
    return logging.getLogger(f"{ROOT_LOGGER}.{area}")
