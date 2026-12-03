from collections.abc import Callable
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.enums.saga import FailureCategory
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError

type ErrorMatcher = Callable[[RedisEnterpriseServicesError], bool]


class FailureRule(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    matches: ErrorMatcher
    category: FailureCategory


def instance_of(*error_types: type[RedisEnterpriseServicesError]) -> ErrorMatcher:
    return lambda error: isinstance(error, error_types)


def first_matching_category(
    *, rules: tuple[FailureRule, ...], error: RedisEnterpriseServicesError, otherwise: FailureCategory
) -> FailureCategory:
    return next((rule.category for rule in rules if rule.matches(error)), otherwise)
