"""Connection management module."""

from netmiko_mcp.connection.factory import ConnectionFactory
from netmiko_mcp.connection.pool import ConnectionPoolManager, PooledConnection

__all__ = [
    "ConnectionFactory",
    "ConnectionPoolManager",
    "PooledConnection",
]
