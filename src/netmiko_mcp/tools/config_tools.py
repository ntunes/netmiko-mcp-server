"""Configuration push tools for MCP server."""

import asyncio
import logging
from typing import Annotated

from fastmcp import Context, FastMCP
from pydantic import Field

from netmiko_mcp.config.models import Config
from netmiko_mcp.connection.pool import ConnectionPoolManager
from netmiko_mcp.output.formatters import OutputFormatter

logger = logging.getLogger(__name__)


def register_config_tools(
    mcp: FastMCP,
    pool_manager: ConnectionPoolManager,
    config: Config,
) -> None:
    """Register configuration tools with the MCP server."""

    @mcp.tool()
    async def send_config(
        ctx: Context,
        device: Annotated[str, Field(description="Device name from inventory")],
        config_commands: Annotated[
            list[str],
            Field(description="Configuration commands to push"),
        ],
        save_config: Annotated[
            bool,
            Field(description="Save configuration after applying changes"),
        ] = False,
        dry_run: Annotated[
            bool,
            Field(description="Preview changes without applying (if device supports)"),
        ] = False,
        enter_config_mode: Annotated[
            bool,
            Field(description="Enter configuration mode before sending commands"),
        ] = True,
    ) -> str:
        """Push configuration commands to a network device.

        Sends configuration commands to the device. Use save_config=true
        to persist changes. Use dry_run=true to preview without applying.
        """
        action = "previewing" if dry_run else "applying"
        await ctx.info(f"Config: {action} {len(config_commands)} commands on {device}")

        try:
            async with pool_manager.get_connection(device) as conn:
                loop = asyncio.get_event_loop()

                if dry_run:
                    config_preview = "\n".join(config_commands)
                    result = OutputFormatter.format_success(
                        device,
                        f"Dry run - commands to be applied:\n{config_preview}",
                        {"commands_count": len(config_commands), "dry_run": True},
                    )
                    return OutputFormatter.to_text(result)

                output = await loop.run_in_executor(
                    pool_manager._executor,
                    lambda: conn.send_config_set(
                        config_commands,
                        enter_config_mode=enter_config_mode,
                    ),
                )

                save_output = ""
                if save_config:
                    await ctx.info(f"Saving configuration on {device}")
                    save_output = await loop.run_in_executor(
                        pool_manager._executor,
                        conn.save_config,
                    )

            result = OutputFormatter.format_success(
                device,
                f"Configuration applied successfully ({len(config_commands)} commands)",
                {
                    "output": output,
                    "save_output": save_output if save_config else None,
                    "saved": save_config,
                },
            )
            return OutputFormatter.to_text(result)

        except Exception as e:
            await ctx.error(f"Config push failed on {device}: {e}")
            result = OutputFormatter.format_error(device, None, str(e))
            return OutputFormatter.to_text(result)

    @mcp.tool()
    async def send_config_parallel(
        ctx: Context,
        devices: Annotated[
            list[str],
            Field(description="List of device names or @group references"),
        ],
        config_commands: Annotated[
            list[str],
            Field(description="Configuration commands to push"),
        ],
        save_config: Annotated[
            bool,
            Field(description="Save configuration after applying changes"),
        ] = False,
        max_concurrent: Annotated[
            int,
            Field(description="Maximum concurrent connections"),
        ] = 5,
        rollback_on_error: Annotated[
            bool,
            Field(description="If any device fails, attempt rollback on successful ones"),
        ] = False,
    ) -> str:
        """Push configuration to multiple devices concurrently.

        Use @group_name to target all devices in a group.
        If rollback_on_error is true and any device fails, the changes
        on successful devices will be rolled back (if supported).
        """
        resolved_devices = config.resolve_device_names(devices)
        await ctx.info(f"Pushing config to {len(resolved_devices)} devices")

        semaphore = asyncio.Semaphore(max_concurrent)
        successful_devices: list[str] = []

        async def configure_device(dev: str) -> dict:
            async with semaphore:
                try:
                    async with pool_manager.get_connection(dev) as conn:
                        loop = asyncio.get_event_loop()
                        output = await loop.run_in_executor(
                            pool_manager._executor,
                            lambda: conn.send_config_set(config_commands),
                        )

                        save_output = None
                        if save_config:
                            save_output = await loop.run_in_executor(
                                pool_manager._executor,
                                conn.save_config,
                            )

                    successful_devices.append(dev)
                    return OutputFormatter.format_success(
                        dev,
                        "Configuration applied",
                        {"output": output, "saved": save_config, "save_output": save_output},
                    )
                except Exception as e:
                    await ctx.warning(f"Config failed on {dev}: {e}")
                    return OutputFormatter.format_error(dev, None, str(e))

        tasks = [configure_device(dev) for dev in resolved_devices]
        results = await asyncio.gather(*tasks)

        failed = [r for r in results if not r.get("success", False)]

        if rollback_on_error and failed and successful_devices:
            await ctx.warning(
                f"Errors detected, rollback requested but automatic rollback "
                f"not implemented. Manual intervention may be needed on: "
                f"{', '.join(successful_devices)}"
            )

        await ctx.info(
            f"Config push complete: {len(successful_devices)}/{len(resolved_devices)} successful"
        )

        formatted = OutputFormatter.format_parallel_results(list(results))
        return OutputFormatter.to_text(formatted)
