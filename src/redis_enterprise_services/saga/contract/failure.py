from typing import Protocol

from redis_enterprise_services.enums.saga import FailureCategory
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError


class FailureClassifier(Protocol):
    def classify_step_error(self, *, error: RedisEnterpriseServicesError) -> FailureCategory: ...

    def classify_find_outcome_error(self, *, error: RedisEnterpriseServicesError) -> FailureCategory: ...
