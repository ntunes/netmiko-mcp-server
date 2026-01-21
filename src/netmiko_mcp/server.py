"""FastMCP server for Netmiko network device management."""

import logging
from pathlib import Path

from fastmcp import FastMCP

from netmiko_mcp.config import load_config
from netmiko_mcp.connection.pool import ConnectionPoolManager
from netmiko_mcp.tools import (
    register_command_tools,
    register_config_tools,
    register_discovery_tools,
)

logger = logging.getLogger(__name__)

mcp = FastMCP(
    "netmiko-mcp",
    instructions="""
    Network device management server using Netmiko.

    Available capabilities:
    - Execute CLI commands on network devices (send_command, send_command_parallel)
    - Push configuration changes (send_config, send_config_parallel)
    - Query device inventory (list_devices, get_device_info, list_groups)
    - Test connectivity (test_connection)
    - Monitor connection pools (get_pool_status)

    Devices are configured in config/devices.yaml. Use @group_name to target
    device groups in parallel operations.
    """,
)

_pool_manager: ConnectionPoolManager | None = None
_config = None


def initialize_server(config_path: str | Path | None = None) -> None:
    """Initialize the server with configuration.

    Args:
        config_path: Path to devices.yaml configuration file.
    """
    global _pool_manager, _config

    _config = load_config(config_path)
    _pool_manager = ConnectionPoolManager(_config)

    register_command_tools(mcp, _pool_manager, _config)
    register_config_tools(mcp, _pool_manager, _config)
    register_discovery_tools(mcp, _pool_manager, _config)

    logger.info(
        f"Initialized Netmiko MCP server with {len(_config.devices)} devices, "
        f"{len(_config.groups)} groups"
    )


@mcp.on_event("startup")
async def on_startup() -> None:
    """Handle server startup."""
    if _pool_manager:
        _pool_manager.start_health_checks()
        logger.info("Started connection pool health checks")


@mcp.on_event("shutdown")
async def on_shutdown() -> None:
    """Handle server shutdown."""
    if _pool_manager:
        await _pool_manager.close_all()
        logger.info("Closed all connections")


def get_server() -> FastMCP:
    """Get the MCP server instance."""
    return mcp


def get_pool_manager() -> ConnectionPoolManager | None:
    """Get the connection pool manager."""
    return _pool_manager
