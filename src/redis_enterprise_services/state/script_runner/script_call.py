from typing import ClassVar, cast

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.enums.redis_script import ScriptValueRole


class ScriptCall(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    script_name: ClassVar[str]
    lua_library_names: ClassVar[tuple[str, ...]] = ()

    @property
    def script_keys(self) -> list[str]:
        return self._values_in_role(role=ScriptValueRole.KEY)

    @property
    def script_arguments(self) -> list[str]:
        return self._values_in_role(role=ScriptValueRole.ARGUMENT)

    def _values_in_role(self, *, role: ScriptValueRole) -> list[str]:
        values: list[str] = []
        for name, field in type(self).model_fields.items():
            if role in field.metadata:
                values.extend(as_value_list(value=cast(str | list[str], getattr(self, name))))
        return values


def as_value_list(*, value: str | list[str]) -> list[str]:
    return value if isinstance(value, list) else [value]
