PUBLIC_CODE_DESCRIPTION: str = "What kind of failure: {meanings}."
PUBLIC_KIND_DESCRIPTION: str = (
    "What to do with it: {kinds}. Every requires_manual_intervention is needs_investigation. "
    "A kind added later should be read as needs_investigation."
)
REJECTION_CODE_DESCRIPTION: str = "What kind of failure: {meanings}."
REJECTION_KIND_DESCRIPTION: str = (
    "What to do with it: {kinds}. A kind added later should be read as needs_investigation."
)
ROUTE_REJECTION_DESCRIPTIONS: dict[str, dict[int, str]] = {
    "/v1/databases/create": {
        422: (
            "The request does not match the contract or the traceparent header is missing or "
            "malformed (validation_error), a name breaks the naming rules (invalid_name), or the "
            "target has no configured cluster (no_matching_cluster)."
        ),
        500: (
            "configuration_error (the service configuration cannot serve the request, and the "
            "message says what in the configuration is wrong or missing) or internal_error (a "
            "fixed message; the details are in the service log, by trace_id)."
        ),
    },
    "/v1/crdbs/create": {
        422: (
            "The request does not match the contract or the traceparent header is missing or "
            "malformed (validation_error), a name breaks the naming rules (invalid_name), a site "
            "has no configured cluster (no_matching_cluster), the sites are on more than one "
            "network (mixed_networks), or two of them resolve to the same cluster "
            "(duplicate_sites)."
        ),
        500: (
            "configuration_error (the service configuration cannot serve the request, and the "
            "message says what in the configuration is wrong or missing; when it names fields "
            "whose defaults differ between the sites, usually because the request mixes "
            "environments, sending those fields in the request avoids it) or internal_error (a "
            "fixed message; the details are in the service log, by trace_id)."
        ),
    },
    "/v1/databases/delete": {
        422: (
            "The request does not match the contract or the traceparent header is missing or "
            "malformed (validation_error), or no configured cluster has the FQDN of "
            "target.cluster (no_matching_cluster)."
        ),
        500: "internal_error (a fixed message; the details are in the service log, by trace_id).",
    },
    "/v1/crdbs/delete": {
        422: (
            "The request does not match the contract or the traceparent header is missing or "
            "malformed (validation_error), no configured cluster has the FQDN of a site's cluster "
            "(no_matching_cluster), or two sites name the same cluster (duplicate_sites)."
        ),
        500: "internal_error (a fixed message; the details are in the service log, by trace_id).",
    },
    "/v1/databases/permissions/update": {
        422: (
            "The request does not match the contract or the traceparent header is missing or "
            "malformed (validation_error; also an added user without a password, a password shorter "
            "than 8 or longer than 100 characters, or an acl_rule outside Redis's ACL syntax), the name "
            "of an added user or the ACL or role name built from it breaks the naming rules "
            "(invalid_name), or no configured cluster has the FQDN of target.cluster (no_matching_cluster)."
        ),
        500: "internal_error (a fixed message; the details are in the service log, by trace_id).",
    },
    "/v1/crdbs/permissions/update": {
        422: (
            "The request does not match the contract or the traceparent header is missing or "
            "malformed (validation_error; also a user added on any site without a password, a password "
            "shorter than 8 or longer than 100 characters, or an acl_rule outside Redis's ACL syntax), "
            "the name of an added user or the ACL or role name built from it breaks the naming rules "
            "(invalid_name), no configured cluster has the FQDN of a site's cluster (no_matching_cluster), "
            "or two sites name the same cluster (duplicate_sites)."
        ),
        500: "internal_error (a fixed message; the details are in the service log, by trace_id).",
    },
    "/v1/operations/{trace_id}": {
        404: "The trace_id is not known, or its result has expired (operation_not_found).",
        422: (
            "The traceparent header is missing or malformed, or the trace_id is not 32 lowercase "
            "hex characters, or it is all zeros (validation_error)."
        ),
        500: "internal_error (a fixed message; the details are in the service log, by trace_id).",
    },
}
