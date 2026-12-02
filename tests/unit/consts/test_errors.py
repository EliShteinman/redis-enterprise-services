from redis_enterprise_services.consts.errors import ERROR_CODE_RULES, ERROR_KIND_MEANINGS
from redis_enterprise_services.enums.errors import ApiErrorCode, ErrorKind, PublicErrorCode


def test_every_error_code_has_a_rule() -> None:
    assert set(ERROR_CODE_RULES) == {*PublicErrorCode, *ApiErrorCode}


def test_every_error_kind_has_a_meaning() -> None:
    assert set(ERROR_KIND_MEANINGS) == set(ErrorKind)
