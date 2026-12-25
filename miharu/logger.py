"""The one logger every miharu module uses: haashi's Logger, whose errors can be saved with
their tracebacks to the error log.

    from miharu.logger import logger, report_error
    logger.info("summary sent")
    report_error("check failed", exc, context="alarm: http")

Lines go to stderr as `2026-12-17 20:30:06 [INFO] miharu: message`. The error log is one JSON
object per line in <data>/errors/errors_log.jsonl, rotated at 5 MB with 5 old files kept.
"""

from __future__ import annotations

from functools import lru_cache

from haashi.utility import JsonlErrorLogger, Logger

from miharu.config.settings import get_settings

MAX_BYTES = 5_000_000
BACKUPS = 5


@lru_cache(maxsize=1)
def get_error_log() -> JsonlErrorLogger:
    log_dir = get_settings().data_dir.expanduser().resolve() / "errors"
    return JsonlErrorLogger(log_dir, max_bytes=MAX_BYTES, backups=BACKUPS)


def make_logger() -> Logger:
    settings = get_settings()
    return Logger(level=settings.log_level, name="miharu", show_time=True, json=settings.log_json)


logger = make_logger()


def report_error(message: str, exc: BaseException, context: str) -> None:
    """Shows the error and saves it to the error log. Never raises: a problem with the log
    must not hide the real error."""
    try:
        logger.error(message, exception=exc, save_to_json=True, context=context, error_logger=get_error_log())
    except Exception as problem:
        logger.error(f"{message}: {type(exc).__name__} (not saved to the error log: {problem})")
