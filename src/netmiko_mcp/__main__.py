"""Entry point for the Netmiko MCP Server."""

import argparse
import logging
import sys
from pathlib import Path


def main() -> None:
    """Main entry point for the server."""
    parser = argparse.ArgumentParser(
        description="Netmiko MCP Server - Network device management via MCP",
    )
    parser.add_argument(
        "--config",
        "-c",
        type=Path,
        help="Path to devices.yaml configuration file",
    )
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http", "sse"],
        default="stdio",
        help="MCP transport type (default: stdio)",
    )
    parser.add_argument(
        "--host",
        default="0.0.0.0",
        help="Host for HTTP transport (default: 0.0.0.0)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8339,
        help="Port for HTTP transport (default: 8339)",
    )
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="Logging level (default: INFO)",
    )

    args = parser.parse_args()

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    from netmiko_mcp.server import initialize_server, mcp

    try:
        initialize_server(args.config)
    except FileNotFoundError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Failed to initialize server: {e}", file=sys.stderr)
        sys.exit(1)

    if args.transport == "stdio":
        mcp.run()
    elif args.transport == "streamable-http":
        mcp.run(transport="streamable-http", host=args.host, port=args.port)
    elif args.transport == "sse":
        mcp.run(transport="sse", host=args.host, port=args.port)


if __name__ == "__main__":
    main()
