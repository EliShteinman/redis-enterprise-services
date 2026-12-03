from enum import StrEnum


class LogLevel(StrEnum):
    CRITICAL = "CRITICAL"
    ERROR = "ERROR"
    WARNING = "WARNING"
    INFO = "INFO"
    DEBUG = "DEBUG"


class LogFormat(StrEnum):
    LINE = "line"
    JSON = "json"


class LogStream(StrEnum):
    STDOUT = "ext://sys.stdout"
    STDERR = "ext://sys.stderr"
