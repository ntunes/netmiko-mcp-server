"""Inventory and discovery tools for MCP server."""

import json
import logging
from typing import Annotated

from fastmcp import Context, FastMCP
from pydantic import Field

from netmiko_mcp.config.models import Config
from netmiko_mcp.connection.pool import ConnectionPoolManager

logger = logging.getLogger(__name__)


def register_discovery_tools(
    mcp: FastMCP,
    pool_manager: ConnectionPoolManager,
    config: Config,
) -> None:
    """Register inventory and discovery tools with the MCP server."""

    @mcp.tool()
    async def list_devices(
        ctx: Context,
        tag: Annotated[
            str | None,
            Field(description="Filter devices by tag"),
        ] = None,
        device_type: Annotated[
            str | None,
            Field(description="Filter devices by type (e.g., cisco_ios)"),
        ] = None,
    ) -> str:
        """List all devices in the inventory with optional filtering.

        Returns device names with their basic information.
        Filter by tag (e.g., 'production') or device_type (e.g., 'cisco_ios').
        """
        await ctx.info("Listing devices from inventory")

        devices = list(config.devices.keys())

        if tag:
            devices = [d for d in devices if tag in config.devices[d].tags]
        if device_type:
            devices = [d for d in devices if config.devices[d].device_type == device_type]

        result = []
        for name in sorted(devices):
            device = config.devices[name]
            result.append({
                "name": name,
                "host": device.host,
                "device_type": device.device_type,
                "tags": device.tags,
            })

        return json.dumps({
            "total": len(result),
            "devices": result,
        }, indent=2)

    @mcp.tool()
    async def get_device_info(
        ctx: Context,
        device: Annotated[str, Field(description="Device name from inventory")],
        include_connection_status: Annotated[
            bool,
            Field(description="Test connectivity and include status"),
        ] = False,
    ) -> str:
        """Get detailed information about a specific device.

        Returns device configuration details. Use include_connection_status=true
        to also test if the device is reachable.
        """
        if device not in config.devices:
            return json.dumps({"error": f"Device '{device}' not found"}, indent=2)

        device_config = config.devices[device]
        info = {
            "name": device,
            "host": device_config.host,
            "device_type": device_config.device_type,
            "port": device_config.port,
            "credential_profile": device_config.credential_profile,
            "tags": device_config.tags,
            "timeout": device_config.timeout or config.defaults.timeout,
            "fast_cli": device_config.fast_cli if device_config.fast_cli is not None else config.defaults.fast_cli,
        }

        if include_connection_status:
            await ctx.info(f"Testing connection to {device}")
            status = await pool_manager.test_connection(device)
            info["connection_status"] = status

        return json.dumps(info, indent=2)

    @mcp.tool()
    async def list_groups(
        ctx: Context,
    ) -> str:
        """List all device groups and their members."""
        result = {
            "total_groups": len(config.groups),
            "groups": {
                name: {
                    "members": members,
                    "count": len(members),
                }
                for name, members in sorted(config.groups.items())
            },
        }
        return json.dumps(result, indent=2)

    @mcp.tool()
    async def test_connection(
        ctx: Context,
        device: Annotated[str, Field(description="Device name from inventory")],
    ) -> str:
        """Test connectivity to a specific device.

        Attempts to connect and returns success/failure with timing information.
        """
        await ctx.info(f"Testing connection to {device}")

        if device not in config.devices:
            return json.dumps({"error": f"Device '{device}' not found"}, indent=2)

        result = await pool_manager.test_connection(device)
        return json.dumps(result, indent=2)

    @mcp.tool()
    async def get_pool_status(
        ctx: Context,
    ) -> str:
        """Get connection pool statistics.

        Returns information about active connections, pool utilization,
        and per-device connection counts.
        """
        status = pool_manager.get_pool_status()
        return json.dumps(status, indent=2)

    @mcp.tool()
    async def get_device_types(
        ctx: Context,
    ) -> str:
        """List all device types in the inventory with counts.

        Useful for understanding what types of devices are configured.
        """
        type_counts: dict[str, int] = {}
        for device in config.devices.values():
            type_counts[device.device_type] = type_counts.get(device.device_type, 0) + 1

        return json.dumps({
            "total_types": len(type_counts),
            "device_types": dict(sorted(type_counts.items())),
        }, indent=2)

    @mcp.tool()
    async def get_tags(
        ctx: Context,
    ) -> str:
        """List all tags used across devices with counts.

        Useful for discovering available tags for filtering.
        """
        tag_counts: dict[str, int] = {}
        for device in config.devices.values():
            for tag in device.tags:
                tag_counts[tag] = tag_counts.get(tag, 0) + 1

        return json.dumps({
            "total_tags": len(tag_counts),
            "tags": dict(sorted(tag_counts.items())),
        }, indent=2)
