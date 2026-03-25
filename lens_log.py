"""
lens_log.py — Structured logging for Redshift Lens.

Usage:
    from lens_log import log
    log.info('Loaded 640 objects')
    log.warn('No core objects in file')
    log.error('Parse failed', exc=e, context={'file': 'sp_output.json'})
    log.debug('DDL assembly', context={'type': 'VIEW', 'count': 99})

Log file: lens.log (next to app.py), rotates at 5 MB, keeps 3 backups.
Also prints to console with colour.
"""

import logging
import json
import traceback
from logging.handlers import RotatingFileHandler
from pathlib import Path
from datetime import datetime

_HERE = Path(__file__).parent
_LOG_FILE = _HERE / 'lens.log'

# ── Colour codes for console ──────────────────────────────────────────────────
_C = {
    'DEBUG':   '\033[90m',   # grey
    'INFO':    '\033[36m',   # cyan
    'WARNING': '\033[33m',   # yellow
    'ERROR':   '\033[31m',   # red
    'OK':      '\033[32m',   # green
    'RESET':   '\033[0m',
}


class _ColourFormatter(logging.Formatter):
    def format(self, record):
        lvl = record.levelname
        colour = _C.get(lvl, '')
        ts = datetime.fromtimestamp(record.created).strftime('%H:%M:%S.%f')[:-3]
        base = f"{colour}[{ts}] [{lvl:<7}]{_C['RESET']} {record.getMessage()}"
        if hasattr(record, '_ctx') and record._ctx:
            base += f"  {_C['DEBUG']}{json.dumps(record._ctx)}{_C['RESET']}"
        if record.exc_info:
            base += '\n' + self.formatException(record.exc_info)
        return base


class _JsonFormatter(logging.Formatter):
    """Writes structured JSON lines to the log file."""
    def format(self, record):
        entry = {
            'ts':    datetime.fromtimestamp(record.created).isoformat(timespec='milliseconds'),
            'level': record.levelname,
            'msg':   record.getMessage(),
        }
        if hasattr(record, '_ctx') and record._ctx:
            entry['ctx'] = record._ctx
        if record.exc_info:
            entry['traceback'] = traceback.format_exception(*record.exc_info)
        return json.dumps(entry)


def _build_logger():
    logger = logging.getLogger('redshift_lens')
    logger.setLevel(logging.DEBUG)
    if logger.handlers:
        return logger  # already configured

    # Console handler — coloured, INFO+
    ch = logging.StreamHandler()
    ch.setLevel(logging.DEBUG)
    ch.setFormatter(_ColourFormatter())
    logger.addHandler(ch)

    # File handler — JSON lines, DEBUG+, rotate 5 MB × 3
    fh = RotatingFileHandler(_LOG_FILE, maxBytes=5*1024*1024, backupCount=3, encoding='utf-8')
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(_JsonFormatter())
    logger.addHandler(fh)

    return logger


_logger = _build_logger()


class _LensLog:
    """Thin wrapper — adds context dict support and an .ok() level."""

    def _emit(self, level, msg, exc=None, context=None):
        record = _logger.makeRecord(
            _logger.name, level, '(lens)', 0, msg, (), exc_info=exc
        )
        record._ctx = context or {}
        _logger.handle(record)

    def debug(self, msg, **ctx):  self._emit(logging.DEBUG,   msg, context=ctx or None)
    def info(self,  msg, **ctx):  self._emit(logging.INFO,    msg, context=ctx or None)
    def warn(self,  msg, **ctx):  self._emit(logging.WARNING, msg, context=ctx or None)
    def error(self, msg, exc=None, **ctx): self._emit(logging.ERROR, msg, exc=exc, context=ctx or None)
    def ok(self,    msg, **ctx):
        # Custom OK level — piggybacked on INFO with green colour label
        record = _logger.makeRecord(_logger.name, logging.INFO, '(lens)', 0, msg, (), None)
        record.levelname = 'OK'
        record._ctx = ctx or {}
        _logger.handle(record)


log = _LensLog()
