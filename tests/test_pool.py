"""Tests for connection pool manager."""

import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from netmiko_mcp.connection.pool import DevicePool, PooledConnection


class TestPooledConnection:
    """Tests for PooledConnection."""

    def test_mark_used(self):
        mock_conn = MagicMock()
        pooled = PooledConnection(
            connection=mock_conn,
            device_name="router1",
        )

        assert pooled.usage_count == 0
        assert pooled.in_use is False

        pooled.mark_used()

        assert pooled.usage_count == 1
        assert pooled.in_use is True

    def test_mark_released(self):
        mock_conn = MagicMock()
        pooled = PooledConnection(
            connection=mock_conn,
            device_name="router1",
        )
        pooled.mark_used()
        pooled.mark_released()

        assert pooled.in_use is False

    def test_is_alive(self):
        mock_conn = MagicMock()
        mock_conn.is_alive.return_value = True
        pooled = PooledConnection(connection=mock_conn, device_name="router1")

        assert pooled.is_alive() is True
        mock_conn.is_alive.assert_called_once()

    def test_is_alive_exception_returns_false(self):
        mock_conn = MagicMock()
        mock_conn.is_alive.side_effect = Exception("Connection error")
        pooled = PooledConnection(connection=mock_conn, device_name="router1")

        assert pooled.is_alive() is False

    def test_age(self):
        mock_conn = MagicMock()
        pooled = PooledConnection(
            connection=mock_conn,
            device_name="router1",
            created_at=time.time() - 10,
        )

        assert pooled.age() >= 10

    def test_idle_time(self):
        mock_conn = MagicMock()
        pooled = PooledConnection(
            connection=mock_conn,
            device_name="router1",
            last_used=time.time() - 5,
        )

        assert pooled.idle_time() >= 5


class TestDevicePool:
    """Tests for DevicePool."""

    def test_get_stats(self):
        pool = DevicePool(
            device_name="router1",
            max_connections=3,
        )

        stats = pool.get_stats()

        assert stats["device"] == "router1"
        assert stats["total_connections"] == 0
        assert stats["max_connections"] == 3
        assert stats["in_use"] == 0
        assert stats["available"] == 0

    def test_get_stats_with_connections(self):
        mock_conn1 = MagicMock()
        mock_conn2 = MagicMock()

        pool = DevicePool(device_name="router1", max_connections=3)
        pool.connections = [
            PooledConnection(connection=mock_conn1, device_name="router1"),
            PooledConnection(connection=mock_conn2, device_name="router1"),
        ]
        pool.connections[0].mark_used()

        stats = pool.get_stats()

        assert stats["total_connections"] == 2
        assert stats["in_use"] == 1
        assert stats["available"] == 1
