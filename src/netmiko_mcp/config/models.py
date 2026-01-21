"""Pydantic models for configuration validation."""

from typing import Any

from pydantic import BaseModel, Field


class Credentials(BaseModel):
    """Device credentials configuration."""

    username: str
    password: str
    secret: str | None = None


class DeviceDefaults(BaseModel):
    """Default settings applied to all devices."""

    timeout: int = 30
    fast_cli: bool = True
    session_log: str | None = None


class DeviceConfig(BaseModel):
    """Individual device configuration."""

    host: str
    device_type: str
    credential_profile: str = "default"
    port: int = 22
    tags: list[str] = Field(default_factory=list)
    timeout: int | None = None
    fast_cli: bool | None = None
    session_log: str | None = None

    def get_netmiko_params(
        self,
        credentials: Credentials,
        defaults: DeviceDefaults,
    ) -> dict[str, Any]:
        """Generate Netmiko connection parameters."""
        params: dict[str, Any] = {
            "host": self.host,
            "device_type": self.device_type,
            "username": credentials.username,
            "password": credentials.password,
            "port": self.port,
            "timeout": self.timeout if self.timeout is not None else defaults.timeout,
            "fast_cli": self.fast_cli if self.fast_cli is not None else defaults.fast_cli,
        }
        if credentials.secret:
            params["secret"] = credentials.secret
        session_log = self.session_log or defaults.session_log
        if session_log:
            params["session_log"] = session_log
        return params


class PoolSettings(BaseModel):
    """Connection pool configuration."""

    max_connections_per_device: int = 3
    connection_timeout: int = 300
    health_check_interval: int = 60
    max_retries: int = 3
    retry_delay: float = 1.0


class Config(BaseModel):
    """Root configuration model."""

    defaults: DeviceDefaults = Field(default_factory=DeviceDefaults)
    credentials: dict[str, Credentials] = Field(default_factory=dict)
    groups: dict[str, list[str]] = Field(default_factory=dict)
    devices: dict[str, DeviceConfig] = Field(default_factory=dict)
    pool_settings: PoolSettings = Field(default_factory=PoolSettings)

    def get_device(self, name: str) -> DeviceConfig:
        """Get device configuration by name."""
        if name not in self.devices:
            raise KeyError(f"Device '{name}' not found in configuration")
        return self.devices[name]

    def get_credentials(self, profile: str) -> Credentials:
        """Get credentials by profile name."""
        if profile not in self.credentials:
            raise KeyError(f"Credential profile '{profile}' not found")
        return self.credentials[profile]

    def get_devices_by_tag(self, tag: str) -> list[str]:
        """Get device names that have a specific tag."""
        return [name for name, device in self.devices.items() if tag in device.tags]

    def get_devices_by_type(self, device_type: str) -> list[str]:
        """Get device names with a specific device type."""
        return [
            name for name, device in self.devices.items() if device.device_type == device_type
        ]

    def get_group_devices(self, group: str) -> list[str]:
        """Get device names in a group."""
        if group not in self.groups:
            raise KeyError(f"Group '{group}' not found")
        return self.groups[group]

    def resolve_device_names(self, names: list[str]) -> list[str]:
        """Resolve device names, expanding group references."""
        resolved: list[str] = []
        for name in names:
            if name.startswith("@"):
                group_name = name[1:]
                resolved.extend(self.get_group_devices(group_name))
            else:
                if name not in self.devices:
                    raise KeyError(f"Device '{name}' not found")
                resolved.append(name)
        return list(dict.fromkeys(resolved))
