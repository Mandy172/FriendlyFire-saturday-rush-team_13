"""Test setup: a throwaway SQLite file instead of enquiries.db, quiet logs, and a scripted fake Gemini client.
Import this before chat_logic. No real API calls are ever made."""
import contextlib
import io
import logging
import os
import sys
import tempfile
import types as pytypes
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

logging.getLogger("streamlit").setLevel(logging.ERROR)
logging.getLogger("pawna").setLevel(logging.CRITICAL)  # the app's own logs (logs.py): quiet in tests


class _OfflineGTTS:
    """Tests never reach the network: text-to-speech fails as it would offline (voice.say handles that)."""

    def __init__(self, *args, **kwargs):
        raise ConnectionError("text-to-speech is offline in tests")


sys.modules["gtts"] = pytypes.SimpleNamespace(gTTS=_OfflineGTTS)
os.environ.setdefault("STREAMLIT_LOGGER_LEVEL", "error")

TMP = Path(tempfile.mkdtemp(prefix="pawna-tests-"))

# A fixed "today" for every test (enquiry/rolling.py): the sample slots in data/resort.json are on Saturday 12 and
# Sunday 13 December 2026, so on this day they are not shifted and every test sees the dates in the file.
os.environ["PAWNA_TODAY"] = "2026-12-07"

# Tests never read the real .streamlit/secrets.toml or real keys from the environment: Streamlit is pointed at an
# empty, non-existent secrets file, and the two secret variables are removed for the test run.
from streamlit import config as _st_config  # noqa: E402

_st_config.set_option("secrets.files", [str(TMP / "no-secrets.toml")])
for _name in ("GEMINI_API_KEY", "OWNER_PASSWORD"):
    os.environ.pop(_name, None)

# Streamlit outside `streamlit run` warns "missing ScriptRunContext" and "No runtime found" on every cached call.
# Streamlit sets each of its loggers' level when it creates it, so set the global level (it also applies to loggers
# created later, e.g. by AppTest) and the three named loggers directly.
from streamlit import logger as _st_logger  # noqa: E402

_st_logger.set_log_level("error")
for _name in ("streamlit.runtime", "streamlit.runtime.scriptrunner_utils", "streamlit.runtime.caching",
              "streamlit.runtime.scriptrunner_utils.script_run_context", "streamlit.runtime.caching.cache_data_api"):
    _st_logger.get_logger(_name).setLevel(logging.ERROR)

import db  # noqa: E402

db.DB_PATH = TMP / "test.db"

with contextlib.redirect_stderr(io.StringIO()):
    import chat_logic as chat  # noqa: E402  (runs db.init_db() on the temp file)

chat._log = lambda text: None  # keep test output clean


PHONE = "9876543210"
CUSTOMER = {"name": "Asha Verma", "phone": PHONE}


def reset_db():
    """Fresh empty database for one test."""
    for suffix in ("", "-journal", "-wal", "-shm"):
        p = Path(str(db.DB_PATH) + suffix)
        if p.exists():
            p.unlink()
    db.init_db()


class FakeResponse:
    def __init__(self, text):
        self.text = text
        self.automatic_function_calling_history = []


class FakeModels:
    def __init__(self, script):
        self.script = script
        self.calls = 0

    def generate_content(self, model, contents, config):
        self.calls += 1
        tools = {t.__name__: t for t in (config.tools or [])}
        result = self.script(tools=tools, contents=contents, config=config, model=model, call=self.calls)
        if isinstance(result, Exception):
            raise result
        return FakeResponse(result)


def fake_client(script):
    """script(tools, contents, config, model, call) -> reply text, or an Exception to raise. It may call tools."""
    return pytypes.SimpleNamespace(models=FakeModels(script))


def reply_with(text):
    return fake_client(lambda **_: text)


class ApiError(Exception):
    def __init__(self, code, status=""):
        super().__init__(f"{code} {status}")
        self.code, self.status = code, status


def history(*user_texts):
    """A chat history with the given customer messages (assistant turns in between are short)."""
    out = []
    for i, t in enumerate(user_texts):
        if i:
            out.append({"role": "assistant", "content": "Okay."})
        out.append({"role": "user", "content": t})
    return out
