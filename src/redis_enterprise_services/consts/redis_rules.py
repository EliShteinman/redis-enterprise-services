SHARDS_COUNT_MAX: int = 512
PASSWORD_MIN_LENGTH: int = 8
PASSWORD_MAX_LENGTH: int = 100
ACL_SELECTOR_WORDS: tuple[str, ...] = (
    r"[+-]@[A-Za-z0-9_-]+",
    r"[+-][A-Za-z0-9_.-]+(?:\|[A-Za-z0-9_.-]+)?",
    r"%(?:[Rr][Ww]?|[Ww][Rr]?)~\S+",
    r"~\S*",
    r"&\S*",
    "allkeys",
    "allcommands",
    "nocommands",
    "resetkeys",
    "allchannels",
    "resetchannels",
)
ACL_USER_FLAGS: tuple[str, ...] = ("on", "off")
CRDB_COMPRESSION_MIN: int = 0
CRDB_COMPRESSION_MAX: int = 6
