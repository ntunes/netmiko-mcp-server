"""Tests for configuration loading and models."""

import os
import tempfile
from pathlib import Path

import pytest

from netmiko_mcp.config.loader import load_config, substitute_env_vars
from netmiko_mcp.config.models import (
    Config,
    Credentials,
    DeviceConfig,
    DeviceDefaults,
    PoolSettings,
)


class TestSubstituteEnvVars:
    """Tests for environment variable substitution."""

    def test_substitute_single_var(self, monkeypatch):
        monkeypatch.setenv("TEST_VAR", "test_value")
        result = substitute_env_vars("${TEST_VAR}")
        assert result == "test_value"

    def test_substitute_multiple_vars(self, monkeypatch):
        monkeypatch.setenv("USER", "admin")
        monkeypatch.setenv("PASS", "secret")
        result = substitute_env_vars("user=${USER}, pass=${PASS}")
        assert result == "user=admin, pass=secret"

    def test_missing_var_raises(self):
        with pytest.raises(ValueError, match="not set"):
            substitute_env_vars("${NONEXISTENT_VAR_12345}")

    def test_no_vars_unchanged(self):
        result = substitute_env_vars("plain text")
        assert result == "plain text"


class TestDeviceConfig:
    """Tests for DeviceConfig model."""

    def test_get_netmiko_params(self):
        device = DeviceConfig(
            host="192.168.1.1",
            device_type="cisco_ios",
            credential_profile="prod",
        )
        credentials = Credentials(
            username="admin",
            password="secret",
            secret="enable_secret",
        )
        defaults = DeviceDefaults()

        params = device.get_netmiko_params(credentials, defaults)

        assert params["host"] == "192.168.1.1"
        assert params["device_type"] == "cisco_ios"
        assert params["username"] == "admin"
        assert params["password"] == "secret"
        assert params["secret"] == "enable_secret"
        assert params["timeout"] == 30
        assert params["fast_cli"] is True

    def test_device_specific_timeout_overrides_default(self):
        device = DeviceConfig(
            host="192.168.1.1",
            device_type="cisco_ios",
            timeout=60,
        )
        credentials = Credentials(username="admin", password="secret")
        defaults = DeviceDefaults(timeout=30)

        params = device.get_netmiko_params(credentials, defaults)
        assert params["timeout"] == 60


class TestConfig:
    """Tests for Config model."""

    def test_get_devices_by_tag(self):
        config = Config(
            devices={
                "router1": DeviceConfig(
                    host="1.1.1.1",
                    device_type="cisco_ios",
                    tags=["production", "core"],
                ),
                "router2": DeviceConfig(
                    host="2.2.2.2",
                    device_type="cisco_ios",
                    tags=["production"],
                ),
                "switch1": DeviceConfig(
                    host="3.3.3.3",
                    device_type="cisco_ios",
                    tags=["lab"],
                ),
            }
        )

        prod_devices = config.get_devices_by_tag("production")
        assert set(prod_devices) == {"router1", "router2"}

        core_devices = config.get_devices_by_tag("core")
        assert core_devices == ["router1"]

    def test_resolve_device_names_with_groups(self):
        config = Config(
            devices={
                "router1": DeviceConfig(host="1.1.1.1", device_type="cisco_ios"),
                "router2": DeviceConfig(host="2.2.2.2", device_type="cisco_ios"),
                "switch1": DeviceConfig(host="3.3.3.3", device_type="cisco_ios"),
            },
            groups={
                "routers": ["router1", "router2"],
            },
        )

        resolved = config.resolve_device_names(["@routers", "switch1"])
        assert set(resolved) == {"router1", "router2", "switch1"}

    def test_resolve_unknown_device_raises(self):
        config = Config()
        with pytest.raises(KeyError, match="not found"):
            config.resolve_device_names(["unknown_device"])


class TestLoadConfig:
    """Tests for configuration loading."""

    def test_load_config_from_file(self, monkeypatch, tmp_path):
        monkeypatch.setenv("TEST_USER", "admin")
        monkeypatch.setenv("TEST_PASS", "password123")

        config_content = """
defaults:
  timeout: 45

credentials:
  default:
    username: "${TEST_USER}"
    password: "${TEST_PASS}"

devices:
  test-router:
    host: "10.0.0.1"
    device_type: "cisco_ios"
    credential_profile: "default"
    tags:
      - test
"""
        config_file = tmp_path / "devices.yaml"
        config_file.write_text(config_content)

        config = load_config(config_file)

        assert config.defaults.timeout == 45
        assert "default" in config.credentials
        assert config.credentials["default"].username == "admin"
        assert "test-router" in config.devices
        assert config.devices["test-router"].host == "10.0.0.1"

    def test_load_config_not_found_raises(self):
        with pytest.raises(FileNotFoundError):
            load_config("/nonexistent/path/devices.yaml")


class TestPoolSettings:
    """Tests for PoolSettings model."""

    def test_default_values(self):
        settings = PoolSettings()
        assert settings.max_connections_per_device == 3
        assert settings.connection_timeout == 300
        assert settings.health_check_interval == 60

    def test_custom_values(self):
        settings = PoolSettings(
            max_connections_per_device=5,
            connection_timeout=600,
        )
        assert settings.max_connections_per_device == 5
        assert settings.connection_timeout == 600
