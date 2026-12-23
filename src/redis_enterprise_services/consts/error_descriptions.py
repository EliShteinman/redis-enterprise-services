from http import HTTPStatus

from redis_enterprise_services.consts.api_paths import (
    CRDB_CREATION_PATH,
    CRDB_DEFAULT_USER_UPDATE_PATH,
    CRDB_DELETION_PATH,
    CRDB_FORCED_SITE_REMOVAL_PATH,
    CRDB_PERMISSIONS_UPDATE_PATH,
    CRDB_SETTINGS_UPDATE_PATH,
    CRDB_SITE_ADDITION_PATH,
    CRDB_SITE_PURGE_PATH,
    CRDB_SITE_REMOVAL_PATH,
    CRDB_UPGRADE_PATH,
    DATABASE_CREATION_PATH,
    DATABASE_DEFAULT_USER_UPDATE_PATH,
    DATABASE_DELETION_PATH,
    DATABASE_PERMISSIONS_UPDATE_PATH,
    DATABASE_SETTINGS_UPDATE_PATH,
    DATABASE_UPGRADE_PATH,
    OPERATION_PATH,
)

CODE_DESCRIPTION: str = "What kind of failure: {meanings}."
PUBLIC_KIND_DESCRIPTION: str = (
    "What to do with it: {kinds}. Every requires_manual_intervention is needs_investigation. "
    "A kind added later should be read as needs_investigation."
)
REJECTION_KIND_DESCRIPTION: str = (
    "What to do with it: {kinds}. A kind added later should be read as needs_investigation."
)
UNAUTHENTICATED_DESCRIPTION: str = (
    "unauthenticated: the Authorization header is missing, malformed or holds other credentials. "
    "The answer does not say which part is wrong."
)
ROUTE_REJECTION_DESCRIPTIONS: dict[str, dict[HTTPStatus, str]] = {
    DATABASE_CREATION_PATH: {
        HTTPStatus.UNAUTHORIZED: UNAUTHENTICATED_DESCRIPTION,
        HTTPStatus.UNPROCESSABLE_CONTENT: (
            "The request does not match the contract or the traceparent header is missing or "
            "malformed (validation_error; also memory_size, shards_count or an acl_rule outside the "
            "configured limits), a name breaks the naming rules (invalid_name), or the "
            "target has no configured cluster (no_matching_cluster)."
        ),
        HTTPStatus.INTERNAL_SERVER_ERROR: (
            "configuration_error (the service configuration cannot serve the request, and the "
            "message says what in the configuration is wrong or missing) or internal_error (a "
            "fixed message; the details are in the service log, by trace_id)."
        ),
    },
    CRDB_CREATION_PATH: {
        HTTPStatus.UNAUTHORIZED: UNAUTHENTICATED_DESCRIPTION,
        HTTPStatus.UNPROCESSABLE_CONTENT: (
            "The request does not match the contract or the traceparent header is missing or "
            "malformed (validation_error; also memory_size, shards_count or an acl_rule outside the "
            "configured limits), a name breaks the naming rules (invalid_name), a site "
            "has no configured cluster (no_matching_cluster), the sites are on more than one "
            "network (mixed_networks), or two of them resolve to the same cluster "
            "(duplicate_sites)."
        ),
        HTTPStatus.INTERNAL_SERVER_ERROR: (
            "configuration_error (the service configuration cannot serve the request, and the "
            "message says what in the configuration is wrong or missing; when it names fields "
            "whose defaults differ between the sites, usually because the request mixes "
            "environments, sending those fields in the request avoids it) or internal_error (a "
            "fixed message; the details are in the service log, by trace_id)."
        ),
    },
    DATABASE_DELETION_PATH: {
        HTTPStatus.UNAUTHORIZED: UNAUTHENTICATED_DESCRIPTION,
        HTTPStatus.UNPROCESSABLE_CONTENT: (
            "The request does not match the contract or the traceparent header is missing or "
            "malformed (validation_error), or no configured cluster has the FQDN of "
            "target.cluster (no_matching_cluster)."
        ),
        HTTPStatus.INTERNAL_SERVER_ERROR: (
            "internal_error (a fixed message; the details are in the service log, by trace_id)."
        ),
    },
    CRDB_DELETION_PATH: {
        HTTPStatus.UNAUTHORIZED: UNAUTHENTICATED_DESCRIPTION,
        HTTPStatus.UNPROCESSABLE_CONTENT: (
            "The request does not match the contract or the traceparent header is missing or "
            "malformed (validation_error), no configured cluster has the FQDN of a site's cluster "
            "(no_matching_cluster), or two sites name the same cluster (duplicate_sites)."
        ),
        HTTPStatus.INTERNAL_SERVER_ERROR: (
            "internal_error (a fixed message; the details are in the service log, by trace_id)."
        ),
    },
    DATABASE_PERMISSIONS_UPDATE_PATH: {
        HTTPStatus.UNAUTHORIZED: UNAUTHENTICATED_DESCRIPTION,
        HTTPStatus.UNPROCESSABLE_CONTENT: (
            "The request does not match the contract or the traceparent header is missing or "
            "malformed (validation_error; also an added user without a password, a password shorter "
            "than 8 or longer than 100 characters, or an acl_rule outside the configured limits or Redis's "
            "ACL syntax), the name "
            "of an added user or the ACL or role name built from it breaks the naming rules "
            "(invalid_name), or no configured cluster has the FQDN of target.cluster (no_matching_cluster)."
        ),
        HTTPStatus.INTERNAL_SERVER_ERROR: (
            "internal_error (a fixed message; the details are in the service log, by trace_id)."
        ),
    },
    CRDB_PERMISSIONS_UPDATE_PATH: {
        HTTPStatus.UNAUTHORIZED: UNAUTHENTICATED_DESCRIPTION,
        HTTPStatus.UNPROCESSABLE_CONTENT: (
            "The request does not match the contract or the traceparent header is missing or "
            "malformed (validation_error; also a user added on any site without a password, a password "
            "shorter than 8 or longer than 100 characters, or an acl_rule outside the configured limits or "
            "Redis's ACL syntax), "
            "the name of an added user or the ACL or role name built from it breaks the naming rules "
            "(invalid_name), no configured cluster has the FQDN of a site's cluster (no_matching_cluster), "
            "or two sites name the same cluster (duplicate_sites)."
        ),
        HTTPStatus.INTERNAL_SERVER_ERROR: (
            "internal_error (a fixed message; the details are in the service log, by trace_id)."
        ),
    },
    DATABASE_SETTINGS_UPDATE_PATH: {
        HTTPStatus.UNAUTHORIZED: UNAUTHENTICATED_DESCRIPTION,
        HTTPStatus.UNPROCESSABLE_CONTENT: (
            "The request does not match the contract or the traceparent header is missing or "
            "malformed (validation_error; also changes without a field, a field that is not edited here such "
            "as name, version, sharding or shard_key_regex, memory_size or shards_count above the configured "
            "limit, or aof_policy or snapshot_policy sent with "
            "another data_persistence), or no configured cluster has the FQDN of target.cluster "
            "(no_matching_cluster)."
        ),
        HTTPStatus.INTERNAL_SERVER_ERROR: (
            "configuration_error (the configured policy of a new data_persistence cannot be built, and the "
            "message says what in the configuration is wrong) or internal_error (a fixed message; the "
            "details are in the service log, by trace_id)."
        ),
    },
    CRDB_SETTINGS_UPDATE_PATH: {
        HTTPStatus.UNAUTHORIZED: UNAUTHENTICATED_DESCRIPTION,
        HTTPStatus.UNPROCESSABLE_CONTENT: (
            "The request does not match the contract or the traceparent header is missing or "
            "malformed (validation_error; also changes without a field, a field that is not edited here such "
            "as name, version, sharding or shard_key_regex, memory_size or shards_count above the configured "
            "limit, or aof_policy or snapshot_policy sent with "
            "another data_persistence), no configured cluster has the FQDN of a site's cluster "
            "(no_matching_cluster), or two sites name the same cluster (duplicate_sites)."
        ),
        HTTPStatus.INTERNAL_SERVER_ERROR: (
            "configuration_error (the configured policy of a new data_persistence cannot be built or differs "
            "between the sites, and the message says what in the configuration is wrong; sending the policy "
            "in the request avoids a difference) or internal_error (a fixed message; the details are in the "
            "service log, by trace_id)."
        ),
    },
    DATABASE_UPGRADE_PATH: {
        HTTPStatus.UNAUTHORIZED: UNAUTHENTICATED_DESCRIPTION,
        HTTPStatus.UNPROCESSABLE_CONTENT: (
            "The request does not match the contract or the traceparent header is missing or "
            "malformed (validation_error; also a version that is not major.minor), or no configured cluster "
            "has the FQDN of target.cluster (no_matching_cluster)."
        ),
        HTTPStatus.INTERNAL_SERVER_ERROR: (
            "internal_error (a fixed message; the details are in the service log, by trace_id)."
        ),
    },
    CRDB_UPGRADE_PATH: {
        HTTPStatus.UNAUTHORIZED: UNAUTHENTICATED_DESCRIPTION,
        HTTPStatus.UNPROCESSABLE_CONTENT: (
            "The request does not match the contract or the traceparent header is missing or "
            "malformed (validation_error; also a version that is not major.minor), no configured cluster "
            "has the FQDN of a site's cluster (no_matching_cluster), or two sites name the same cluster "
            "(duplicate_sites)."
        ),
        HTTPStatus.INTERNAL_SERVER_ERROR: (
            "internal_error (a fixed message; the details are in the service log, by trace_id)."
        ),
    },
    DATABASE_DEFAULT_USER_UPDATE_PATH: {
        HTTPStatus.UNAUTHORIZED: UNAUTHENTICATED_DESCRIPTION,
        HTTPStatus.UNPROCESSABLE_CONTENT: (
            "The request does not match the contract or the traceparent header is missing or "
            "malformed (validation_error; also a password shorter than 8 characters or above "
            "the configured length), or no configured cluster "
            "has the FQDN of target.cluster (no_matching_cluster)."
        ),
        HTTPStatus.INTERNAL_SERVER_ERROR: (
            "internal_error (a fixed message; the details are in the service log, by trace_id)."
        ),
    },
    CRDB_DEFAULT_USER_UPDATE_PATH: {
        HTTPStatus.UNAUTHORIZED: UNAUTHENTICATED_DESCRIPTION,
        HTTPStatus.UNPROCESSABLE_CONTENT: (
            "The request does not match the contract or the traceparent header is missing or "
            "malformed (validation_error; also a password shorter than 8 characters or above "
            "the configured length), no configured cluster "
            "has the FQDN of a site's cluster (no_matching_cluster), or two sites name the same cluster "
            "(duplicate_sites)."
        ),
        HTTPStatus.INTERNAL_SERVER_ERROR: (
            "internal_error (a fixed message; the details are in the service log, by trace_id)."
        ),
    },
    CRDB_SITE_ADDITION_PATH: {
        HTTPStatus.UNAUTHORIZED: UNAUTHENTICATED_DESCRIPTION,
        HTTPStatus.UNPROCESSABLE_CONTENT: (
            "The request does not match the contract or the traceparent header is missing or "
            "malformed (validation_error; also a user without a password, a password shorter than 8 or "
            "longer than 100 characters, or an acl_rule outside the configured limits or Redis's ACL "
            "syntax), the name of a user or the ACL or role name built from it breaks the naming rules "
            "(invalid_name), no configured cluster has the FQDN of cluster or of a site "
            "(no_matching_cluster), two sites name the same cluster or the added one is already a site "
            "(duplicate_sites), or the added cluster is on another network (mixed_networks)."
        ),
    },
    CRDB_FORCED_SITE_REMOVAL_PATH: {
        HTTPStatus.UNAUTHORIZED: UNAUTHENTICATED_DESCRIPTION,
        HTTPStatus.UNPROCESSABLE_CONTENT: (
            "The request does not match the contract or the traceparent header is missing or "
            "malformed (validation_error; also a cluster that is not a site or is the only one), no "
            "configured cluster has the FQDN of a site's cluster (no_matching_cluster), or two sites "
            "name the same cluster (duplicate_sites)."
        ),
    },
    CRDB_SITE_PURGE_PATH: {
        HTTPStatus.UNAUTHORIZED: UNAUTHENTICATED_DESCRIPTION,
        HTTPStatus.UNPROCESSABLE_CONTENT: (
            "The request does not match the contract or the traceparent header is missing or "
            "malformed (validation_error), or no configured cluster has the FQDN of site.cluster "
            "(no_matching_cluster)."
        ),
    },
    CRDB_SITE_REMOVAL_PATH: {
        HTTPStatus.UNAUTHORIZED: UNAUTHENTICATED_DESCRIPTION,
        HTTPStatus.UNPROCESSABLE_CONTENT: (
            "The request does not match the contract or the traceparent header is missing or "
            "malformed (validation_error; also a cluster that is not a site or is the only one), no "
            "configured cluster has the FQDN of a site's cluster (no_matching_cluster), or two sites "
            "name the same cluster (duplicate_sites)."
        ),
    },
    OPERATION_PATH: {
        HTTPStatus.UNAUTHORIZED: UNAUTHENTICATED_DESCRIPTION,
        HTTPStatus.NOT_FOUND: "The trace_id is not known, or its result has expired (operation_not_found).",
        HTTPStatus.UNPROCESSABLE_CONTENT: (
            "The traceparent header is missing or malformed, or the trace_id is not 32 lowercase "
            "hex characters, or it is all zeros (validation_error)."
        ),
        HTTPStatus.INTERNAL_SERVER_ERROR: (
            "internal_error (a fixed message; the details are in the service log, by trace_id)."
        ),
    },
}
