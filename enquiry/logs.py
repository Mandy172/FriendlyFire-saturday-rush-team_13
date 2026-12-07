"""The chat's server log (structured, secrets and phone numbers removed)."""
from logs import get_logger

_logger = get_logger("chat")



def _log(text: str) -> None:
    """Server log only (structured, secrets and phone numbers removed). Raw errors go here, never to the customer."""
    _logger.info(text)
