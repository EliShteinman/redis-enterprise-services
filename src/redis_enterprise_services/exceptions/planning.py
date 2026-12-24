from typing import ClassVar

from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError


class NoMatchingClusterError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "no_matching_cluster"


class MixedNetworksError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "mixed_networks"


class DuplicateSitesError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "duplicate_sites"


class InvalidNameError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "invalid_name"


class NameTakenError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "name_taken"


class InvalidRequestValueError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "invalid_request_value"


class ResourceMismatchError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "resource_mismatch"


class ForeignResourcesError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "foreign_resources"


class CrdbMembersMismatchError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "crdb_members_mismatch"


class LocalDatabaseMissingError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "local_database_missing"


class ResourceMissingError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "resource_missing"


class InvalidChangeError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "invalid_change"


class ValueAlreadyHeldError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "already_held"


class ResourceNotReadyError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "resource_not_ready"


class SitesDivergedError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "sites_diverged"


class SiteStillAnswersError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "site_still_answers"
