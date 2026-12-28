import pytest
from pydantic import ValidationError

from redis_enterprise_services.config.defaults.database_defaults_settings import CrdbCreationSettings
from redis_enterprise_services.models.crdb_values import CrdbValues

DEFAULTS: CrdbCreationSettings = CrdbCreationSettings(
    causal_consistency=True, encryption=False, compression=3
)


def test_only_the_values_that_were_given_replace_the_defaults() -> None:
    assert DEFAULTS.overridden_by(other=CrdbValues(compression=0)) == CrdbCreationSettings(
        causal_consistency=True, encryption=False, compression=0
    )


def test_an_overriding_value_outside_the_limits_is_refused() -> None:
    with pytest.raises(expected_exception=ValidationError):
        DEFAULTS.overridden_by(other=CrdbValues.model_construct(compression=99))
