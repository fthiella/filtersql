import pytest
from filtersql import filtersql as fq, Datasource, ValidationError, ConfigurationError

P = {"action": "select", "source": "users", "columns": ["id"]}

@pytest.mark.parametrize("op", [["="], {"x": 1}, 5])
def test_non_string_operator(op):
    with pytest.raises(ValidationError):
        fq({**P, "filters": [{"field": "a", "operator": op, "value": 1}]}, dbms="sqlite")

def test_non_string_value_type_pg_jsonb():
    with pytest.raises(ValidationError):
        fq({**P, "filters": [{"field": "a->>b", "operator": "=", "value": 1, "value_type": 5}]}, dbms="pg")

def test_kwargs_splat_always_typeerror():
    with pytest.raises(TypeError):
        fq(**{"dbms": "pg"})

def test_max_limit_default_applied_when_missing():
    q, _ = fq(P, dbms="sqlite", max_limit=50)
    assert "limit 0, 50" in q

def test_max_limit_default_never_above_cap():
    q, _ = fq({**P, "limit": {}}, dbms="sqlite", max_limit=20)
    assert "limit 0, 20" in q

def test_max_limit_rejects_larger_length():
    with pytest.raises(ValidationError):
        fq({**P, "limit": {"length": 51}}, dbms="sqlite", max_limit=50)

def test_max_limit_allows_smaller_length():
    q, _ = fq({**P, "limit": {"length": 5}}, dbms="sqlite", max_limit=50)
    assert "limit 0, 5" in q

def test_max_limit_not_from_payload():
    with pytest.raises(ValidationError):
        fq({**P, "max_limit": 10**9}, dbms="sqlite")

@pytest.mark.parametrize("bad", [0, -1, True, "10", 2.5])
def test_max_limit_config_validated(bad):
    with pytest.raises(ConfigurationError):
        Datasource(source="t", dbms="sqlite", max_limit=bad)

def test_no_max_limit_means_no_limit_clause():
    q, _ = fq(P, dbms="sqlite")
    assert "limit" not in q
