"""Command execution tools for MCP server."""

import asyncio
import json
import logging
from typing import Annotated

from fastmcp import Context, FastMCP
from pydantic import Field

from netmiko_mcp.config.models import Config
from netmiko_mcp.connection.pool import ConnectionPoolManager
from netmiko_mcp.output.formatters import OutputFormatter

logger = logging.getLogger(__name__)


def register_command_tools(
    mcp: FastMCP,
    pool_manager: ConnectionPoolManager,
    config: Config,
) -> None:
    """Register command execution tools with the MCP server."""

    @mcp.tool()
    async def send_command(
        ctx: Context,
        device: Annotated[str, Field(description="Device name from inventory")],
        command: Annotated[str, Field(description="CLI command to execute")],
        use_textfsm: Annotated[
            bool,
            Field(description="Parse output with TextFSM if template available"),
        ] = False,
        read_timeout: Annotated[
            float,
            Field(description="Timeout for command response in seconds"),
        ] = 30.0,
    ) -> str:
        """Execute a single CLI command on a network device.

        Returns the command output as text. Use use_textfsm=true to get
        structured JSON output when a TextFSM template is available.
        """
        await ctx.info(f"Executing command on {device}: {command}")

        try:
            async with pool_manager.get_connection(device) as conn:
                loop = asyncio.get_event_loop()
                output = await loop.run_in_executor(
                    pool_manager._executor,
                    lambda: conn.send_command(
                        command,
                        use_textfsm=use_textfsm,
                        read_timeout=read_timeout,
                    ),
                )

            if use_textfsm and isinstance(output, list):
                result = OutputFormatter.format_structured(
                    output, device, command, parsed=True
                )
            else:
                result = OutputFormatter.format_raw(str(output), device, command)

            return OutputFormatter.to_text(result)

        except Exception as e:
            await ctx.error(f"Command failed on {device}: {e}")
            result = OutputFormatter.format_error(device, command, str(e))
            return OutputFormatter.to_text(result)

    @mcp.tool()
    async def send_command_parallel(
        ctx: Context,
        devices: Annotated[
            list[str],
            Field(description="List of device names or @group references"),
        ],
        command: Annotated[str, Field(description="CLI command to execute on all devices")],
        max_concurrent: Annotated[
            int,
            Field(description="Maximum concurrent connections"),
        ] = 10,
        use_textfsm: Annotated[
            bool,
            Field(description="Parse output with TextFSM"),
        ] = False,
    ) -> str:
        """Execute a command on multiple devices concurrently.

        Use @group_name to target all devices in a group.
        Returns aggregated results from all devices.
        """
        resolved_devices = config.resolve_device_names(devices)
        await ctx.info(f"Executing command on {len(resolved_devices)} devices: {command}")

        semaphore = asyncio.Semaphore(max_concurrent)

        async def execute_on_device(dev: str) -> dict:
            async with semaphore:
                try:
                    async with pool_manager.get_connection(dev) as conn:
                        loop = asyncio.get_event_loop()
                        output = await loop.run_in_executor(
                            pool_manager._executor,
                            lambda: conn.send_command(
                                command,
                                use_textfsm=use_textfsm,
                            ),
                        )
                    if use_textfsm and isinstance(output, list):
                        return OutputFormatter.format_structured(
                            output, dev, command, parsed=True
                        )
                    return OutputFormatter.format_raw(str(output), dev, command)
                except Exception as e:
                    await ctx.warning(f"Command failed on {dev}: {e}")
                    return OutputFormatter.format_error(dev, command, str(e))

        tasks = [execute_on_device(dev) for dev in resolved_devices]
        results = await asyncio.gather(*tasks)

        await ctx.info(
            f"Completed: {sum(1 for r in results if 'error' not in r)}/{len(results)} successful"
        )

        formatted = OutputFormatter.format_parallel_results(list(results), command)
        return OutputFormatter.to_text(formatted)

    @mcp.tool()
    async def send_commands_sequence(
        ctx: Context,
        device: Annotated[str, Field(description="Device name from inventory")],
        commands: Annotated[list[str], Field(description="List of CLI commands to execute")],
        stop_on_error: Annotated[
            bool,
            Field(description="Stop execution if a command fails"),
        ] = False,
    ) -> str:
        """Execute multiple CLI commands sequentially on a device.

        Commands are executed in order using the same connection.
        """
        await ctx.info(f"Executing {len(commands)} commands on {device}")

        results = []
        try:
            async with pool_manager.get_connection(device) as conn:
                for cmd in commands:
                    try:
                        loop = asyncio.get_event_loop()
                        output = await loop.run_in_executor(
                            pool_manager._executor,
                            lambda c=cmd: conn.send_command(c),
                        )
                        results.append(OutputFormatter.format_raw(str(output), device, cmd))
                    except Exception as e:
                        results.append(OutputFormatter.format_error(device, cmd, str(e)))
                        if stop_on_error:
                            break

        except Exception as e:
            await ctx.error(f"Connection failed to {device}: {e}")
            return json.dumps(OutputFormatter.format_error(device, None, str(e)), indent=2)

        formatted = OutputFormatter.format_parallel_results(results)
        formatted["device"] = device
        return OutputFormatter.to_text(formatted)
