import logging
import os
import sys
import structlog


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    """
    Returns a structlog logger instance.

    If name is None, the name of the calling module will be used.
    This provides a convenient way to get a logger without boilerplate.

    Usage:
        # At the top of your module
        from upbot.log import get_logger
        log = get_logger()

        # In a function or method
        log.info("Something happened", key="value")
    """
    if name is None:
        # Magic to get the name of the calling module
        name = sys._getframe(1).f_globals.get("__name__", "unknown")
    return structlog.get_logger(name)


def setup_logging():
    """
    Configures logging for the entire application.

    This function should be called once at the very beginning of the application's
    lifecycle (e.g., in your main.py or app.py).

    Configuration is controlled by environment variables:
    - LOG_LEVEL: The minimum level of logs to display (e.g., DEBUG, INFO, WARNING).
                 Defaults to "INFO".
    - LOG_FORMAT: The format of the logs ("console" for human-readable, "json" for machine-readable).
                  Defaults to "console".
    """
    log_level = os.environ.get("LOG_LEVEL", "INFO").upper()
    log_format = os.environ.get("LOG_FORMAT", "console").lower()

    # Define the shared processors that apply to all logs
    shared_processors = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
    ]

    # Configure the standard logging library to be the sink
    logging.basicConfig(level=log_level, stream=sys.stdout, format="%(message)s")

    # Configure structlog to wrap the standard logger
    structlog.configure(
        processors=shared_processors
        + [
            # This processor must be last, as it formats the event dict for the final renderer
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    # Determine the final renderer based on the format
    if log_format == "json":
        renderer = structlog.processors.JSONRenderer()
    else:
        # Use a colored console renderer for development
        renderer = structlog.dev.ConsoleRenderer(colors=True)

    # Configure the formatter for the standard library sink
    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=shared_processors,
        processor=renderer,
    )

    # Get the root handler and apply the new formatter
    handler = logging.StreamHandler()
    handler.setFormatter(formatter)
    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(log_level)

    # Initial log to confirm configuration
    log = get_logger("upbot.log")
    log.info("Logging configured", level=log_level, format=log_format)


SETUP = False
if not SETUP:
    setup_logging()
    SETUP = True
