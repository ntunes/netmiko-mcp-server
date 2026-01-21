"""Tests for output formatters."""

import json

import pytest

from netmiko_mcp.output.formatters import OutputFormatter


class TestOutputFormatter:
    """Tests for OutputFormatter class."""

    def test_format_raw(self):
        result = OutputFormatter.format_raw(
            "show version output",
            "router1",
            "show version",
        )
        assert result["device"] == "router1"
        assert result["command"] == "show version"
        assert result["format"] == "raw"
        assert result["output"] == "show version output"

    def test_format_structured_parsed(self):
        parsed_data = [{"hostname": "router1", "version": "15.1"}]
        result = OutputFormatter.format_structured(
            parsed_data,
            "router1",
            "show version",
            parsed=True,
        )
        assert result["format"] == "structured"
        assert result["parsed"] is True
        assert result["output"] == parsed_data

    def test_format_error(self):
        result = OutputFormatter.format_error(
            "router1",
            "show version",
            "Connection timeout",
        )
        assert result["device"] == "router1"
        assert result["success"] is False
        assert result["error"] == "Connection timeout"
        assert result["command"] == "show version"

    def test_format_success(self):
        result = OutputFormatter.format_success(
            "router1",
            "Configuration applied",
            {"commands_count": 5},
        )
        assert result["device"] == "router1"
        assert result["success"] is True
        assert result["message"] == "Configuration applied"
        assert result["commands_count"] == 5

    def test_format_parallel_results(self):
        results = [
            {"device": "router1", "output": "ok", "success": True},
            {"device": "router2", "error": "timeout", "success": False},
            {"device": "router3", "output": "ok", "success": True},
        ]
        formatted = OutputFormatter.format_parallel_results(results, "show version")

        assert formatted["total_devices"] == 3
        assert formatted["successful"] == 2
        assert formatted["failed"] == 1
        assert formatted["command"] == "show version"

    def test_to_text_raw_output(self):
        result = OutputFormatter.format_raw("output text", "router1", "show ver")
        text = OutputFormatter.to_text(result)
        assert "output text" in text

    def test_to_text_error(self):
        result = OutputFormatter.format_error("router1", "show ver", "timeout")
        text = OutputFormatter.to_text(result)
        assert "ERROR" in text
        assert "timeout" in text

    def test_to_text_parallel_results(self):
        results = [
            {"device": "r1", "output": "output1"},
            {"device": "r2", "error": "failed"},
        ]
        formatted = OutputFormatter.format_parallel_results(results)
        text = OutputFormatter.to_text(formatted)
        assert "r1" in text
        assert "r2" in text
        assert "output1" in text
        assert "ERROR: failed" in text
