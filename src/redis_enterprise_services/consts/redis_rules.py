import re

NAME_SEPARATOR: str = "-"
SHARDS_COUNT_MAX: int = 512
PASSWORD_MIN_LENGTH: int = 8
PASSWORD_MAX_LENGTH: int = 100
ACL_WORD_SEPARATOR: str = " "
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
SELECTOR_WORD: str = "(?:" + "|".join(ACL_SELECTOR_WORDS) + ")"
RULE_WORD: str = f"(?:{SELECTOR_WORD}|(?:{'|'.join(ACL_USER_FLAGS)}))"
SELECTOR: str = rf"\(\s*{SELECTOR_WORD}(?:\s+{SELECTOR_WORD})*\s*\)"
RULE_ITEM: str = f"(?:{RULE_WORD}|{SELECTOR})"
ACL_RULE_REGEX: re.Pattern[str] = re.compile(rf"^\s*{RULE_ITEM}(?:\s+{RULE_ITEM})*\s*$")
