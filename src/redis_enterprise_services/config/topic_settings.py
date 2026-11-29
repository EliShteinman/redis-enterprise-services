from typing import ClassVar, Self

from pydantic_settings import BaseSettings, InitSettingsSource, PydanticBaseSettingsSource, SettingsConfigDict

from redis_enterprise_services.config.config_files import config_section

ENV_PREFIX: str = "RES_"
ENV_NESTED_DELIMITER: str = "__"


def topic_config(*, section: str) -> SettingsConfigDict:
    return SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        dotenv_filtering="only_existing",
        env_prefix=f"{ENV_PREFIX}{section.upper()}{ENV_NESTED_DELIMITER}",
        env_nested_delimiter=ENV_NESTED_DELIMITER,
        extra="forbid",
        hide_input_in_errors=True,
    )


class TopicSettings(BaseSettings):
    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(extra="forbid")
    section: ClassVar[str]

    @classmethod
    def load(cls) -> Self:
        return cls()

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        yaml_settings: InitSettingsSource = InitSettingsSource(
            settings_cls, init_kwargs=config_section(section=cls.section)
        )
        return (init_settings, env_settings, dotenv_settings, yaml_settings)
