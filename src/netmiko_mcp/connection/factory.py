"""Connection factory for creating Netmiko connections."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from netmiko import ConnectHandler
from netmiko.base_connection import BaseConnection

from netmiko_mcp.config.models import Config


class ConnectionFactory:
    """Factory for creating Netmiko connections."""

    def __init__(self, config: Config, executor: ThreadPoolExecutor | None = None):
        self.config = config
        self._executor = executor or ThreadPoolExecutor(max_workers=10)
        self._owns_executor = executor is None

    def _create_connection_sync(self, device_name: str) -> BaseConnection:
        """Create a connection synchronously (for thread pool)."""
        device = self.config.get_device(device_name)
        credentials = self.config.get_credentials(device.credential_profile)
        params = device.get_netmiko_params(credentials, self.config.defaults)
        return ConnectHandler(**params)

    async def create_connection(self, device_name: str) -> BaseConnection:
        """Create a new connection to a device asynchronously."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            self._executor,
            self._create_connection_sync,
            device_name,
        )

    def get_device_params(self, device_name: str) -> dict[str, Any]:
        """Get Netmiko parameters for a device (for debugging/logging)."""
        device = self.config.get_device(device_name)
        credentials = self.config.get_credentials(device.credential_profile)
        params = device.get_netmiko_params(credentials, self.config.defaults)
        params["password"] = "***"
        if "secret" in params:
            params["secret"] = "***"
        return params

    def close(self) -> None:
        """Shutdown the executor if owned."""
        if self._owns_executor:
            self._executor.shutdown(wait=False)
