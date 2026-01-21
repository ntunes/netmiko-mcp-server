"""Connection pool manager for Netmiko connections."""

import asyncio
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import AsyncIterator

from netmiko.base_connection import BaseConnection

from netmiko_mcp.config.models import Config, PoolSettings
from netmiko_mcp.connection.factory import ConnectionFactory

logger = logging.getLogger(__name__)


@dataclass
class PooledConnection:
    """Wrapper for a pooled connection with metadata."""

    connection: BaseConnection
    device_name: str
    created_at: float = field(default_factory=time.time)
    last_used: float = field(default_factory=time.time)
    usage_count: int = 0
    in_use: bool = False

    def mark_used(self) -> None:
        """Mark connection as being used."""
        self.last_used = time.time()
        self.usage_count += 1
        self.in_use = True

    def mark_released(self) -> None:
        """Mark connection as released."""
        self.in_use = False

    def is_alive(self) -> bool:
        """Check if the connection is still alive."""
        try:
            return self.connection.is_alive()
        except Exception:
            return False

    def age(self) -> float:
        """Get connection age in seconds."""
        return time.time() - self.created_at

    def idle_time(self) -> float:
        """Get time since last use in seconds."""
        return time.time() - self.last_used


@dataclass
class DevicePool:
    """Pool of connections for a single device."""

    device_name: str
    max_connections: int
    connections: list[PooledConnection] = field(default_factory=list)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    async def acquire(
        self,
        factory: ConnectionFactory,
        timeout: float,
    ) -> PooledConnection:
        """Acquire a connection from the pool."""
        deadline = time.time() + timeout

        while True:
            async with self._lock:
                for conn in self.connections:
                    if not conn.in_use:
                        if conn.is_alive():
                            conn.mark_used()
                            return conn
                        else:
                            self.connections.remove(conn)
                            try:
                                conn.connection.disconnect()
                            except Exception:
                                pass
                            break

                if len(self.connections) < self.max_connections:
                    new_conn = await factory.create_connection(self.device_name)
                    pooled = PooledConnection(
                        connection=new_conn,
                        device_name=self.device_name,
                    )
                    pooled.mark_used()
                    self.connections.append(pooled)
                    return pooled

            if time.time() >= deadline:
                raise TimeoutError(
                    f"Timeout waiting for connection to {self.device_name}"
                )

            await asyncio.sleep(0.1)

    async def release(self, conn: PooledConnection) -> None:
        """Release a connection back to the pool."""
        async with self._lock:
            conn.mark_released()

    async def close_all(self, executor: ThreadPoolExecutor) -> None:
        """Close all connections in the pool."""
        async with self._lock:
            for conn in self.connections:
                try:
                    loop = asyncio.get_event_loop()
                    await loop.run_in_executor(
                        executor,
                        conn.connection.disconnect,
                    )
                except Exception as e:
                    logger.warning(f"Error closing connection to {self.device_name}: {e}")
            self.connections.clear()

    def get_stats(self) -> dict:
        """Get pool statistics."""
        return {
            "device": self.device_name,
            "total_connections": len(self.connections),
            "in_use": sum(1 for c in self.connections if c.in_use),
            "available": sum(1 for c in self.connections if not c.in_use),
            "max_connections": self.max_connections,
        }


class ConnectionPoolManager:
    """Central manager for all device connection pools."""

    def __init__(
        self,
        config: Config,
        executor: ThreadPoolExecutor | None = None,
    ):
        self.config = config
        self.settings: PoolSettings = config.pool_settings
        self._executor = executor or ThreadPoolExecutor(max_workers=20)
        self._owns_executor = executor is None
        self._factory = ConnectionFactory(config, self._executor)
        self._pools: dict[str, DevicePool] = {}
        self._pools_lock = asyncio.Lock()
        self._health_check_task: asyncio.Task | None = None

    async def _get_or_create_pool(self, device_name: str) -> DevicePool:
        """Get or create a pool for a device."""
        async with self._pools_lock:
            if device_name not in self._pools:
                self._pools[device_name] = DevicePool(
                    device_name=device_name,
                    max_connections=self.settings.max_connections_per_device,
                )
            return self._pools[device_name]

    @asynccontextmanager
    async def get_connection(self, device_name: str) -> AsyncIterator[BaseConnection]:
        """Context manager for acquiring a connection."""
        if device_name not in self.config.devices:
            raise KeyError(f"Device '{device_name}' not found in configuration")

        pool = await self._get_or_create_pool(device_name)
        conn = await pool.acquire(self._factory, self.settings.connection_timeout)
        try:
            yield conn.connection
        finally:
            await pool.release(conn)

    async def execute_on_device(
        self,
        device_name: str,
        operation: str,
        *args,
        **kwargs,
    ):
        """Execute a Netmiko operation on a device.

        Args:
            device_name: Name of the device.
            operation: Name of the Netmiko method to call.
            *args: Positional arguments for the method.
            **kwargs: Keyword arguments for the method.

        Returns:
            Result of the operation.
        """
        async with self.get_connection(device_name) as conn:
            method = getattr(conn, operation)
            loop = asyncio.get_event_loop()
            return await loop.run_in_executor(
                self._executor,
                lambda: method(*args, **kwargs),
            )

    async def test_connection(self, device_name: str) -> dict:
        """Test connectivity to a device."""
        start_time = time.time()
        try:
            async with self.get_connection(device_name) as conn:
                loop = asyncio.get_event_loop()
                prompt = await loop.run_in_executor(
                    self._executor,
                    conn.find_prompt,
                )
            elapsed = time.time() - start_time
            return {
                "device": device_name,
                "success": True,
                "prompt": prompt,
                "response_time_ms": round(elapsed * 1000, 2),
            }
        except Exception as e:
            elapsed = time.time() - start_time
            return {
                "device": device_name,
                "success": False,
                "error": str(e),
                "response_time_ms": round(elapsed * 1000, 2),
            }

    async def _health_check_loop(self) -> None:
        """Background task for connection health checks."""
        while True:
            await asyncio.sleep(self.settings.health_check_interval)
            async with self._pools_lock:
                pools = list(self._pools.values())

            for pool in pools:
                async with pool._lock:
                    for conn in list(pool.connections):
                        if not conn.in_use:
                            if conn.idle_time() > self.settings.connection_timeout:
                                pool.connections.remove(conn)
                                try:
                                    loop = asyncio.get_event_loop()
                                    await loop.run_in_executor(
                                        self._executor,
                                        conn.connection.disconnect,
                                    )
                                except Exception:
                                    pass
                                logger.debug(
                                    f"Closed idle connection to {conn.device_name}"
                                )

    def start_health_checks(self) -> None:
        """Start background health check task."""
        if self._health_check_task is None:
            self._health_check_task = asyncio.create_task(self._health_check_loop())

    def stop_health_checks(self) -> None:
        """Stop background health check task."""
        if self._health_check_task is not None:
            self._health_check_task.cancel()
            self._health_check_task = None

    async def close_all(self) -> None:
        """Close all connections and shutdown."""
        self.stop_health_checks()
        async with self._pools_lock:
            for pool in self._pools.values():
                await pool.close_all(self._executor)
            self._pools.clear()
        self._factory.close()
        if self._owns_executor:
            self._executor.shutdown(wait=False)

    def get_pool_status(self) -> dict:
        """Get status of all connection pools."""
        pools_stats = [pool.get_stats() for pool in self._pools.values()]
        total_connections = sum(p["total_connections"] for p in pools_stats)
        total_in_use = sum(p["in_use"] for p in pools_stats)
        return {
            "total_devices": len(self._pools),
            "total_connections": total_connections,
            "connections_in_use": total_in_use,
            "connections_available": total_connections - total_in_use,
            "pools": pools_stats,
        }
