"""Shared test fixtures."""

import pytest

from netmiko_mcp.config.models import (
    Config,
    Credentials,
    DeviceConfig,
    DeviceDefaults,
    PoolSettings,
)


@pytest.fixture
def sample_config() -> Config:
    """Create a sample configuration for testing."""
    return Config(
        defaults=DeviceDefaults(timeout=30, fast_cli=True),
        credentials={
            "default": Credentials(
                username="admin",
                password="password",
                secret="enable_secret",
            ),
        },
        groups={
            "routers": ["router1", "router2"],
            "switches": ["switch1"],
        },
        devices={
            "router1": DeviceConfig(
                host="192.168.1.1",
                device_type="cisco_ios",
                credential_profile="default",
                tags=["production", "core"],
            ),
            "router2": DeviceConfig(
                host="192.168.1.2",
                device_type="cisco_ios",
                credential_profile="default",
                tags=["production", "distribution"],
            ),
            "switch1": DeviceConfig(
                host="192.168.2.1",
                device_type="cisco_ios",
                credential_profile="default",
                tags=["production", "access"],
            ),
        },
        pool_settings=PoolSettings(
            max_connections_per_device=2,
            connection_timeout=60,
        ),
    )
