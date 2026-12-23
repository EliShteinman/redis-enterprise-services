from typing import Annotated, ClassVar

from pydantic import AfterValidator, SecretStr

from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config
from redis_enterprise_services.consts.authentication import BASIC_SEPARATOR
from redis_enterprise_services.models.non_empty import NonEmptySecret


def reject_unreadable_in_basic(value: SecretStr) -> SecretStr:
    text: str = value.get_secret_value()
    if not (text.isascii() and text.isprintable()):
        raise ValueError("HTTP Basic credentials hold only printable ASCII characters")
    return value


def reject_separator(value: SecretStr) -> SecretStr:
    if BASIC_SEPARATOR in value.get_secret_value():
        raise ValueError(f"an HTTP Basic username cannot hold '{BASIC_SEPARATOR}'")
    return value


type BasicSecret = Annotated[NonEmptySecret, AfterValidator(reject_unreadable_in_basic)]


class AuthSettings(TopicSettings):
    section: ClassVar[str] = "auth"
    model_config = topic_config(section=section)

    username: Annotated[BasicSecret, AfterValidator(reject_separator)]
    password: BasicSecret
