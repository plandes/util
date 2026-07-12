"""Utility classes and context managers around logging.

"""
from __future__ import annotations
from typing import Type, ClassVar
from collections.abc import Iterable
import logging
from logging import Logger, LogRecord
import sys
import threading
from io import StringIO, TextIOBase
from contextlib import contextmanager

DEFAULT_LOG_FORMAT: str = '%(message)s'


class LoggerStream(TextIOBase):
    """Each line of standard out/error becomes a logged line.

    """
    def __init__(self, logger, log_level=logging.INFO):
        self.logger = logger
        self.log_level = log_level
        self.linebuf = ''

    def write(self, message: str):
        if message == '\n':
            self.logger.log(self.log_level, self.linebuf.rstrip())
            self.linebuf = ''
        else:
            self.linebuf += message

    def flush(self):
        if len(self.linebuf) > 0:
            self.write('\n')


class LogLevelSetFilter(object):
    def __init__(self, levels):
        self.levels = levels

    def filter(self, record):
        return record.levelno in self.levels


class StreamLogDumper(threading.Thread):
    """Redirect stream output to a logger in a running thread.

    """
    REDACTED_TEXT: ClassVar[str] = '<redacted>'
    """Text used to redact sensitive information."""

    def __init__(self, stream: TextIOBase, logger: Logger, level: int,
                 out_stream: TextIOBase = None, redact: str = None):
        super().__init__()
        self.stream = stream
        self.logger = logger
        self.level = level
        self.out_stream = out_stream
        self.redact = redact

    def _redact(self, line: str) -> str:
        redact = self.redact
        if redact is not None:
            line = line.replace(redact, self.REDACTED_TEXT)
        return line

    def run(self):
        with self.stream as s:
            for line in iter(s.readline, b''):
                line = line.decode('utf-8')
                if self.out_stream is not None:
                    self.out_stream.write(line)
                line = self._redact(line.rstrip())
                self.logger.log(self.level, line)

    @staticmethod
    def dump(stdout, stderr, logger: Logger, redact: str = None):
        StreamLogDumper(stdout, logger, logging.INFO, redact=redact).start()
        StreamLogDumper(stderr, logger, logging.ERROR, redact=redact).start()


class LogConfigurer(object):
    """Configure logging to go to a handler, stream, buffer or file.

    """
    def __init__(self, logger: Logger = logging.getLogger(None),
                 log_format: str = DEFAULT_LOG_FORMAT,
                 level: int = None):
        self.log_format = log_format
        self.logger = logger
        if level is not None:
            self.logger.setLevel(level)
            self.level = level

    def config_handler(self, handler: logging.Handler) -> logging.Handler:
        """Direct to a logging handler."""
        if self.log_format is not None:
            formatter = logging.Formatter(self.log_format)
            handler.setFormatter(formatter)
        self.logger.addHandler(handler)
        return handler

    def config_stream(self, stdout_stream: TextIOBase,
                      stderr_stream: TextIOBase = None):
        """Direct to a logging to streams."""
        out = logging.StreamHandler(stdout_stream)
        if stderr_stream is not None:
            err = logging.StreamHandler(stderr_stream)
            err.addFilter(LogLevelSetFilter({logging.ERROR}))
            out.addFilter(LogLevelSetFilter(
                {logging.WARNING, logging.INFO, logging.DEBUG}))
            self.config_handler(err)
        self.config_handler(out)

    def config_buffer(self) -> StringIO:
        """Direct to a string buffer."""
        log_stream = StringIO()
        self.config_stream(log_stream)
        return log_stream

    def config_file(self, file_name) -> logging.Handler:
        """Direct to a file."""
        return self.config_handler(logging.FileHandler(file_name))

    def config_basic(self):
        """Configure logging using :meth:`logging..basicConfig`."""
        logging.basicConfig(format=self.log_format, level=self.level)

    def capture(self,
                stdout_logger=logging.getLogger('STDOUT'),
                stderr_logger=logging.getLogger('STDERR')):
        """Capture logging to standard out and error."""
        if stdout_logger is not None:
            sys.stdout = LoggerStream(stdout_logger, logging.INFO)
        if stderr_logger is not None:
            sys.stderr = LoggerStream(stderr_logger, logging.INFO)


class LogCaptureHandler(logging.Handler):
    """Capture log messages and provide them as string messages.  The class
    changes the logging system to intercept log messages and allows a client to
    iterate through them.

    """
    def __init__(self, level: int = logging.NOTSET,
                 output_format: str = '%(message)'):
        """Initialize the handler used to capture formatted log messages.

        :param level: the logging level assigned to this handler

        :param output_format: the logging formatter pattern used to render each
                              captured record as a string
        """
        super().__init__(level)
        self._records: list[LogRecord] = []
        self._output_format: str = output_format
        self._logger: logging.Logger | None = None
        self._old_handlers: list[logging.Handler] | None = None
        self._old_level: int | None = None
        self._old_propagate: bool | None = None
        self._restored: bool = False

    def emit(self, record: LogRecord):
        self._records.append(record)

    @property
    def records(self) -> tuple[LogRecord]:
        """The log records collected from the logging system so far."""
        return tuple(self._records)

    @property
    def messages(self) -> tuple[str, ...]:
        """The messages collected from the logging system so far."""
        return tuple(self.__iter__())

    def __len__(self) -> int:
        return len(self._records)

    def __iter__(self) -> Iterable[str]:
        return map(self.format, self._records)

    def restore(self):
        """Restore the logging system to the state before capture()."""
        if self._restored:
            return

        logger = self._logger
        if logger is None:
            return

        # Remove this capture handler if still installed.
        if self in logger.handlers:
            logger.removeHandler(self)

        # Remove/close any handlers installed during capture.
        for handler in logger.handlers[:]:
            logger.removeHandler(handler)
            handler.close()

        # Put the original handlers back without closing them.
        if self._old_handlers is not None:
            for handler in self._old_handlers:
                logger.addHandler(handler)

        if self._old_level is not None:
            logger.setLevel(self._old_level)

        if self._old_propagate is not None:
            logger.propagate = self._old_propagate

        self._restored = True

    @classmethod
    def capture(cls: Type, root_level: int = logging.WARNING,
                level: int = logging.NOTSET,
                output_format: str = DEFAULT_LOG_FORMAT) -> LogCaptureHandler:
        """Create a new instance with captured logs.  When finished, call
        :meth:`restore`.

        :param root_level: logging level of the root logger during the capture

        :param level: the logging level assigned to this handler

        :param output_format: the logging formatter pattern used to render each
                              captured record as a string
        """
        logger: Logger = logging.getLogger()
        old_handlers: list[Logger] = logger.handlers[:]
        old_level: int = logger.level
        old_propagate: bool = logger.propagate

        # Remove existing handlers, including stdout/stderr handlers.
        # Do not close them here because restore() will reinstall them.
        for handler in logger.handlers[:]:
            logger.removeHandler(handler)

        logger.setLevel(root_level)
        logger.propagate = False

        list_handler: LogCaptureHandler = cls()
        list_handler._logger = logger
        list_handler._old_handlers = old_handlers
        list_handler._old_level = old_level
        list_handler._old_propagate = old_propagate

        list_handler.setLevel(level)
        list_handler.setFormatter(logging.Formatter(output_format))

        logger.addHandler(list_handler)
        return list_handler


@contextmanager
def logcapture(root_level: int = logging.WARNING, level: int = logging.NOTSET,
               output_format: str = DEFAULT_LOG_FORMAT) -> \
        Iterable[LogCaptureHandler]:
    """Temporarily capture log output and restore logging state afterward.

    Example::

        with logcapture() as lc:
            logger.info('test info')
            messages: tuple[str, ...] = lc.messages

    :param root_level: the logging level assigned to the root logger while
                       capture is active

    :param level: the logging level assigned to the capture handler

    :param output_format: the logging formatter pattern used to render each
                          captured record as a string

    """
    lc = LogCaptureHandler.capture(
        root_level=root_level,
        level=level,
        output_format=output_format)
    try:
        yield lc
    finally:
        lc.restore()


class loglevel(object):
    """Object used with a ``with`` scope that sets the logging level temporarily
    and sets it back.

    Example::

        with loglevel(__name__):
            logger.debug('test')

        with loglevel(['zensols.persist', 'zensols.config'], init=True):
            logger.debug('test')

    """
    def __init__(self, name: list[str] | str | None = '',
                 level: int = logging.DEBUG, init: bool | int = None,
                 enable: bool = True):
        """Configure the temporary logging setup.

        :param name: the name of the logger to set, or if a list is passed,
                     configure all loggers in the list; if a string, configure
                     all logger names split on spaces; if ``None`` or
                     ``False``, do not configure anything (handy for REPL
                     prototyping); default to the root logger to log everything

        :param level: the logging level, which defaults to :obj:`logging.DEBUG`

        :param init: if not ``None``, initialize logging with
                     :func:`logging.basicConfig` using the given level or
                     ``True`` to use :obj:`logging.WARNING`

        :param enable: if ``False``, disable any logging configuration changes
                       for the block

        """
        if name is None or not name:
            name = ()
        elif isinstance(name, str):
            name = name.split()
        if enable:
            self.loggers = tuple(map(logging.getLogger, name))
        else:
            self.loggers = ()
        self.initial_levels = tuple(map(lambda lg: lg.level, self.loggers))
        self.level = level
        if init is not None and enable:
            if init is True:
                init = logging.WARNING
            logging.basicConfig(level=init)

    def __enter__(self):
        for lg in self.loggers:
            lg.setLevel(self.level)

    def __exit__(self, type, value, traceback):
        for lg, lvl in zip(self.loggers, self.initial_levels):
            lg.setLevel(lvl)


def add_logging_level(level_name, level_num: int, method_name: str = None):
    """Comprehensively adds a new logging level to the `logging` module and the
    currently configured logging class.

    `level_name` becomes an attribute of the `logging` module with the value
    `level_num`. `method_name` becomes a convenience method for both `logging`
    itself and the class returned by `logging.getLoggerClass()` (usually just
    `logging.Logger`). If `method_name` is not specified, `level_name.lower()`
    is used.

    To avoid accidental clobberings of existing attributes, this method will
    raise an `AttributeError` if the level name is already an attribute of the
    `logging` module or if the method name is already present.

    See `Stack Overflow <SOlog>`_ for attribution.

    .. _SOlog: http://stackoverflow.com/a/13638084/2988730

    """
    import logging

    if level_num is None:
        level_num = logging.DEBUG - 5
    if method_name is None:
        method_name = level_name.lower()

    if hasattr(logging, level_name):
        raise AttributeError(f'{level_name} already defined in logging module')
    if hasattr(logging, method_name):
        raise AttributeError(f'{method_name} already defined in logging module')
    if hasattr(logging.getLoggerClass(), method_name):
        raise AttributeError(f'{method_name} already defined in logger class')

    # This method was inspired by the answers to Stack Overflow post
    # http://stackoverflow.com/q/2183233/2988730, especially
    # http://stackoverflow.com/a/13638084/2988730
    def logForLevel(self, message, *args, **kwargs):
        if self.isEnabledFor(level_num):
            self._log(level_num, message, args, **kwargs)

    def logToRoot(message, *args, **kwargs):
        logging.log(level_num, message, *args, **kwargs)

    logging.addLevelName(level_num, level_name)
    setattr(logging, level_name, level_num)
    setattr(logging.getLoggerClass(), method_name, logForLevel)
    setattr(logging, method_name, logToRoot)


def add_trace_level():
    """Add a ``logging.TRACE`` logging level."""
    level_name = 'TRACE'
    if not hasattr(logging, level_name):
        add_logging_level(level_name, logging.DEBUG - 5)
