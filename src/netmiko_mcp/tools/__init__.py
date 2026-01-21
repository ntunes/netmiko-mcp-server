"""MCP tools module."""

from netmiko_mcp.tools.commands import register_command_tools
from netmiko_mcp.tools.config_tools import register_config_tools
from netmiko_mcp.tools.discovery import register_discovery_tools

__all__ = [
    "register_command_tools",
    "register_config_tools",
    "register_discovery_tools",
]
