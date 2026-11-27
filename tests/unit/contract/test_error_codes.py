from redis_enterprise_services.contract.error_codes import ERROR_CODE_RULES
from redis_enterprise_services.enums.errors import ApiErrorCode, PublicErrorCode


def test_every_public_and_api_error_code_has_a_rule() -> None:
    assert set(ERROR_CODE_RULES) == {*PublicErrorCode, *ApiErrorCode}
