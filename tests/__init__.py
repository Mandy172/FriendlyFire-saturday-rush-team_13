"""Test package. Importing it sets up the test environment first (tests/_env.py: a temp SQLite file, quiet logs),
so every test module is isolated from enquiries.db whatever order its own imports are in."""
from tests import _env  # noqa: F401
