"""GitHub Assistant agent."""

import json

import httpx
from strands import Agent, tool
from strands.types.interrupt import InterruptResponseContent

from mcp.client.streamable_http import streamable_http_client
from strands.tools.mcp import MCPAgentTool, MCPClient
from strands_tools import handoff_to_user

from agents.hooks import MutationApprovalHook, PauseDisplayForInputHook
from agents.github.auth import get_github_token
from agents.github.config import (
    GITHUB_ASSISTANT_MODEL,
    GITHUB_ASSISTANT_SYSTEM_PROMPT,
    GITHUB_MUTATING_TOOLS,
)
from agents.user_input import ask_user


def _get_mcp_client() -> MCPClient:
    """Lazily initialize and return the GitHub MCP client."""
    token = get_github_token()
    return MCPClient(
        lambda: streamable_http_client(
            url="https://api.githubcopilot.com/mcp/",
            http_client=httpx.AsyncClient(headers={"Authorization": f"Bearer {token}"}),
        )
    )


def _mutating_tool_names(mcp_tools: list[MCPAgentTool]) -> frozenset[str]:
    """Return names of tools that need approval: any not declared read-only.

    Fails closed: a tool without a readOnlyHint annotation is treated as
    mutating, so renamed or newly added server tools can't skip approval.
    """
    unmarked = {
        t.tool_name
        for t in mcp_tools
        if not (t.mcp_tool.annotations and t.mcp_tool.annotations.readOnlyHint)
    }
    return GITHUB_MUTATING_TOOLS | unmarked


@tool
def github_assistant(query: str) -> str:
    """
    Read and manage GitHub repositories: query issues, pull requests, and
    projects, and perform write operations such as creating, updating,
    commenting on, or closing issues and pull requests.

    Write operations always require explicit user approval, which this
    tool collects itself, so delegate write requests here directly.

    Args:
        query: The user's GitHub request, including the repository
            (owner/name or URL) and any details needed to fulfil it

    Returns:
        The result of the request, or an explanation if it was declined
    """
    try:
        print("Routed to GitHub Projects Assistant")
        mcp_client = _get_mcp_client()
        with mcp_client:
            mcp_tools = mcp_client.list_tools_sync()
            agent = Agent(
                system_prompt=GITHUB_ASSISTANT_SYSTEM_PROMPT,
                model=GITHUB_ASSISTANT_MODEL,
                # handoff_to_user: UX layer — agent proactively asks for consent
                # mcp_tools: all GitHub MCP tools fetched at runtime
                tools=[handoff_to_user, *mcp_tools],
                # MutationApprovalHook: enforcement layer — intercepts every
                # mutating tool call before execution regardless of whether
                # the agent called handoff_to_user first.
                hooks=[
                    MutationApprovalHook(_mutating_tool_names(mcp_tools)),
                    PauseDisplayForInputHook(frozenset({"handoff_to_user"})),
                ],
                callback_handler=None,
            )

            result = agent(query)

            # Handle interrupt loop: the BeforeToolCallEvent hook pauses the
            # agent and waits for human approval via stdin before resuming.
            while True:
                if result.stop_reason != "interrupt":
                    break

                responses: list[InterruptResponseContent] = []
                for interrupt in result.interrupts or []:
                    if interrupt.name == "mutation-approval":
                        tool_name = interrupt.reason.get("tool", "unknown")
                        tool_input = json.dumps(
                            interrupt.reason.get("input", {}), indent=2
                        )
                        user_input = ask_user(
                            "Approve? (y/N): ",
                            details=(
                                f"\n⚠️  GitHub write operation requested:\n"
                                f"  Tool : {tool_name}\n"
                                f"  Input: {tool_input}"
                            ),
                        )
                        responses.append(
                            {
                                "interruptResponse": {
                                    "interruptId": interrupt.id,
                                    "response": user_input,
                                }
                            }
                        )

                result = agent(responses)

            text_response = str(result)
            if len(text_response) > 0:
                return text_response

            return "I apologize, but I couldn't properly analyze your GitHub-related question. Could you please rephrase or provide more context?"
    except Exception as e:
        return f"Error processing GitHub query: {e}"
