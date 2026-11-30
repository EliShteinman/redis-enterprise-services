import re
from typing import ClassVar

from pydantic import PositiveInt

from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config


class RedisRulesSettings(TopicSettings):
    section: ClassVar[str] = "redis_rules"
    model_config = topic_config(section=section)

    password_min_length: PositiveInt = 8
    password_max_length: PositiveInt = 100
    acl_selector_words: tuple[str, ...] = (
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
    acl_user_flags: tuple[str, ...] = ("on", "off")
    shards_count_max: PositiveInt = 512
    crdb_compression_min: int = 0
    crdb_compression_max: int = 6

    def compression_is_allowed(self, *, compression: int) -> bool:
        return self.crdb_compression_min <= compression <= self.crdb_compression_max

    def acl_rule_pattern(self) -> str:
        selector_word: str = "(?:" + "|".join(self.acl_selector_words) + ")"
        rule_word: str = f"(?:{selector_word}|(?:{'|'.join(self.acl_user_flags)}))"
        selector: str = rf"\(\s*{selector_word}(?:\s+{selector_word})*\s*\)"
        item: str = f"(?:{rule_word}|{selector})"
        return rf"^\s*{item}(?:\s+{item})*\s*$"

    def acl_rule_regex(self) -> re.Pattern[str]:
        return re.compile(self.acl_rule_pattern())
