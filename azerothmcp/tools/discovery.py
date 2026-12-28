"""Lists of the enabled tools, for AI apps that cannot search tools themselves"""

import json


def register_discovery_tools(mcp, catalog: dict[str, dict]):
    """Register minimal tool discovery."""

    @mcp.tool(structured_output=False)
    def list_tool_categories() -> str:
        """List all available tool categories."""
        categories = [
            {
                "category": cat,
                "description": info["description"],
                "tool_count": len(info["tools"])
            }
            for cat, info in catalog.items()
        ]
        return json.dumps(categories)

    @mcp.tool(structured_output=False)
    def list_tools_in_category(category: str) -> str:
        """List tools in a specific category."""
        if category not in catalog:
            return json.dumps({
                "error": f"Unknown category '{category}'",
                "available": list(catalog.keys())
            })

        return json.dumps({
            "category": category,
            "description": catalog[category]["description"],
            "tools": catalog[category]["tools"]
        })

    @mcp.tool(structured_output=False)
    def search_tools(query: str) -> str:
        """Search for tools by keyword."""
        query_lower = query.lower()
        results = []

        for category, info in catalog.items():
            tools = info["tools"]
            if query_lower not in category.lower() and query_lower not in info["description"].lower():
                tools = [tool for tool in tools if query_lower in tool]
            if tools:
                results.append({
                    "category": category,
                    "description": info["description"],
                    "tools": tools
                })

        return json.dumps({
            "query": query,
            "matches": len(results),
            "results": results
        })
