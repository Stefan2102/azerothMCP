"""Runs one MCP tool from the command line, without a server and without an AI"""

import asyncio
import json
import sys

from mcp.server.mcpserver import MCPServer

from .tools import register_all_tools

USAGE = """Usage: python -m azerothmcp <tool> [name=value ...]
       python -m azerothmcp <tool> --help
Example: python -m azerothmcp search_spells name=fireball limit=5
"""


def _parse_arguments(parts: list[str], known: dict) -> dict[str, str]:
    arguments = {}
    for part in parts:
        name, separator, value = part.partition("=")
        if not separator:
            raise ValueError(f"'{part}' is not in the form name=value")
        if name not in known:
            raise ValueError(f"Unknown option '{name}'. Options: {', '.join(known)}")
        arguments[name] = value
    return arguments


def _format(text: str) -> str:
    try:
        return json.dumps(json.loads(text), indent=2, ensure_ascii=False)
    except ValueError:
        return text


async def _run(tool_name: str, parts: list[str]) -> str:
    # The connection messages of the libraries do not belong in the answer
    server = MCPServer("AzerothCore", log_level="WARNING")
    register_all_tools(server)
    tools = {tool.name: tool for tool in await server.list_tools()}
    if tool_name in ("", "-h", "--help"):
        return f"{USAGE}\nTools:\n  " + "\n  ".join(sorted(tools))
    if tool_name not in tools:
        raise ValueError(f"Unknown tool '{tool_name}'. Run without a tool name to list all tools")

    tool = tools[tool_name]
    options = tool.input_schema.get("properties", {})
    if parts and parts[0] in ("-h", "--help"):
        return f"{tool.description}\n\nOptions: {', '.join(options) or 'none'}"
    result = await server.call_tool(tool_name, _parse_arguments(parts, options))
    return "\n".join(_format(content.text) for content in result.content)


def main() -> int:
    # A Windows console cannot show every character
    sys.stdout.reconfigure(errors="backslashreplace")
    try:
        print(asyncio.run(_run("".join(sys.argv[1:2]), sys.argv[2:])))
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
