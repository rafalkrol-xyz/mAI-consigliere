"""Tests for agents/github/main.py."""

from typing import Any
from unittest.mock import MagicMock, patch

from mcp.types import Tool, ToolAnnotations
from strands.tools.mcp import MCPAgentTool

from agents.github.config import GITHUB_MUTATING_TOOLS
from agents.github.main import _get_mcp_client, _mutating_tool_names


class TestGetMcpClient:
    """Tests for the _get_mcp_client() factory function."""

    def test_returns_new_instance_on_every_call(self) -> None:
        """_get_mcp_client() must NOT cache its result.

        The MCPClient context manager closes (and tears down) the connection on
        __exit__.  If the same instance were returned on a second call the MCP
        session would already be closed, causing RuntimeError / MCPClientInitializationError
        on every subsequent tool invocation.  Each call must therefore return a
        distinct object.
        """
        with patch("agents.github.main.get_github_token", return_value="ghp_test"):
            client_1 = _get_mcp_client()
            client_2 = _get_mcp_client()

        assert client_1 is not client_2


def _mcp_tool(name: str, annotations: ToolAnnotations | None = None) -> MCPAgentTool:
    tool = Tool(name=name, inputSchema={"type": "object"}, annotations=annotations)
    client: Any = MagicMock()
    return MCPAgentTool(tool, client)


class TestMutatingToolNames:
    """Tests for _mutating_tool_names()."""

    def test_read_only_tool_is_excluded(self) -> None:
        tools = [_mcp_tool("list_issues", ToolAnnotations(readOnlyHint=True))]

        assert "list_issues" not in _mutating_tool_names(tools)

    def test_unannotated_tool_requires_approval(self) -> None:
        tools = [_mcp_tool("issue_write")]

        assert "issue_write" in _mutating_tool_names(tools)

    def test_tool_marked_not_read_only_requires_approval(self) -> None:
        tools = [_mcp_tool("issue_write", ToolAnnotations(readOnlyHint=False))]

        assert "issue_write" in _mutating_tool_names(tools)

    def test_static_backstop_list_always_included(self) -> None:
        assert _mutating_tool_names([]) >= GITHUB_MUTATING_TOOLS
