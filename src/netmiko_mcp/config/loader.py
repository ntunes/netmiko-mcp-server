"""YAML configuration loader with environment variable substitution."""

import os
import re
from pathlib import Path

import yaml

from netmiko_mcp.config.models import Config

ENV_VAR_PATTERN = re.compile(r"\$\{([^}]+)\}")


def substitute_env_vars(value: str) -> str:
    """Substitute environment variables in a string.

    Supports ${VAR_NAME} and ${VAR_NAME:-default} syntax.
    Raises ValueError if variable is not set and no default provided.
    """

    def replacer(match: re.Match[str]) -> str:
        expr = match.group(1)
        if ":-" in expr:
            var_name, default = expr.split(":-", 1)
            return os.environ.get(var_name, default)
        else:
            env_value = os.environ.get(expr)
            if env_value is None:
                raise ValueError(f"Environment variable '{expr}' is not set")
            return env_value

    return ENV_VAR_PATTERN.sub(replacer, value)


def process_env_vars(obj: dict | list | str | int | float | bool | None) -> (
    dict | list | str | int | float | bool | None
):
    """Recursively process environment variables in a data structure."""
    if isinstance(obj, dict):
        return {k: process_env_vars(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [process_env_vars(item) for item in obj]
    elif isinstance(obj, str):
        return substitute_env_vars(obj)
    return obj


def load_config(config_path: str | Path | None = None) -> Config:
    """Load configuration from YAML file.

    Args:
        config_path: Path to config file. If None, searches for:
            1. NETMIKO_MCP_CONFIG environment variable
            2. ./config/devices.yaml
            3. ~/.config/netmiko-mcp/devices.yaml

    Returns:
        Validated Config object.

    Raises:
        FileNotFoundError: If no config file found.
        ValueError: If environment variables are missing.
        ValidationError: If config is invalid.
    """
    if config_path is None:
        env_path = os.environ.get("NETMIKO_MCP_CONFIG")
        if env_path:
            config_path = Path(env_path)
        else:
            search_paths = [
                Path("config/devices.yaml"),
                Path.home() / ".config" / "netmiko-mcp" / "devices.yaml",
            ]
            for path in search_paths:
                if path.exists():
                    config_path = path
                    break

    if config_path is None:
        raise FileNotFoundError(
            "No configuration file found. Set NETMIKO_MCP_CONFIG or create config/devices.yaml"
        )

    config_path = Path(config_path)
    if not config_path.exists():
        raise FileNotFoundError(f"Configuration file not found: {config_path}")

    with open(config_path) as f:
        raw_config = yaml.safe_load(f)

    if raw_config is None:
        raw_config = {}

    processed_config = process_env_vars(raw_config)
    return Config.model_validate(processed_config)
