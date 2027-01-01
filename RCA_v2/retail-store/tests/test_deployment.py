import pytest

from config import deployment_role


@pytest.fixture
def simulation(monkeypatch):
    monkeypatch.setenv("PARLANT_ENV", "development")
    monkeypatch.setenv("PARLANT_ADMIN_API_KEY", "test-admin")
    monkeypatch.setenv("PARLANT_CUSTOMER_JWT_SECRET", "test-secret")
    monkeypatch.setenv("RETAIL_DEPLOYMENT", "prod")
    monkeypatch.delenv("RETAIL_TRACE", raising=False)
    monkeypatch.delenv("RETAIL_EXPERIMENT", raising=False)
    return monkeypatch


def test_simulated_roles(simulation):
    assert deployment_role() == "prod"
    simulation.setenv("RETAIL_DEPLOYMENT", "sandbox")
    assert deployment_role() == "sandbox"
    simulation.setenv("RETAIL_EXPERIMENT", "1")
    simulation.setenv("PARLANT_ENV", "test")
    assert deployment_role() == "sandbox"
    simulation.delenv("RETAIL_DEPLOYMENT")
    assert deployment_role() is None


@pytest.mark.parametrize("key,value", [
    ("RETAIL_DEPLOYMENT", "unknown"),
    ("PARLANT_ENV", "production"),
    ("RETAIL_EXPERIMENT", "1"),
    ("RETAIL_TRACE", "1"),
    ("PARLANT_ADMIN_API_KEY", ""),
    ("PARLANT_CUSTOMER_JWT_SECRET", ""),
])
def test_reject_invalid_simulation(simulation, key, value):
    simulation.setenv(key, value)
    with pytest.raises(RuntimeError):
        deployment_role()
