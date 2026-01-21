"""Output formatting with TextFSM support."""

import json
import logging
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


class OutputFormat(str, Enum):
    """Output format options."""

    RAW = "raw"
    JSON = "json"
    STRUCTURED = "structured"


class OutputFormatter:
    """Format command output with optional TextFSM parsing."""

    @staticmethod
    def format_raw(output: str, device: str, command: str) -> dict[str, Any]:
        """Format output as raw text."""
        return {
            "device": device,
            "command": command,
            "format": "raw",
            "output": output,
        }

    @staticmethod
    def format_structured(
        output: str | list[dict],
        device: str,
        command: str,
        parsed: bool = False,
    ) -> dict[str, Any]:
        """Format output as structured data."""
        return {
            "device": device,
            "command": command,
            "format": "structured" if parsed else "raw",
            "parsed": parsed,
            "output": output,
        }

    @staticmethod
    def format_error(
        device: str,
        command: str | None,
        error: str,
    ) -> dict[str, Any]:
        """Format an error response."""
        result: dict[str, Any] = {
            "device": device,
            "success": False,
            "error": error,
        }
        if command:
            result["command"] = command
        return result

    @staticmethod
    def format_success(
        device: str,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Format a success response."""
        result = {
            "device": device,
            "success": True,
            "message": message,
        }
        if details:
            result.update(details)
        return result

    @staticmethod
    def format_parallel_results(
        results: list[dict[str, Any]],
        command: str | None = None,
    ) -> dict[str, Any]:
        """Format results from parallel execution."""
        successful = [r for r in results if r.get("success", True) and "error" not in r]
        failed = [r for r in results if not r.get("success", True) or "error" in r]

        response: dict[str, Any] = {
            "total_devices": len(results),
            "successful": len(successful),
            "failed": len(failed),
            "results": results,
        }
        if command:
            response["command"] = command
        return response

    @staticmethod
    def to_text(result: dict[str, Any]) -> str:
        """Convert structured result to human-readable text."""
        if "results" in result:
            lines = [
                f"Executed on {result['total_devices']} devices "
                f"({result['successful']} successful, {result['failed']} failed)",
                "",
            ]
            for r in result["results"]:
                lines.append(f"--- {r.get('device', 'unknown')} ---")
                if "error" in r:
                    lines.append(f"ERROR: {r['error']}")
                elif "output" in r:
                    output = r["output"]
                    if isinstance(output, list):
                        lines.append(json.dumps(output, indent=2))
                    else:
                        lines.append(str(output))
                elif "message" in r:
                    lines.append(r["message"])
                lines.append("")
            return "\n".join(lines)
        elif "output" in result:
            output = result["output"]
            if isinstance(output, list):
                return json.dumps(output, indent=2)
            return str(output)
        elif "error" in result:
            return f"ERROR ({result.get('device', 'unknown')}): {result['error']}"
        elif "message" in result:
            return result["message"]
        else:
            return json.dumps(result, indent=2)
