"""Integration points for optional services."""

def e2b_status() -> str:
    return (
        "E2B integration is not activated in this starter. "
        "Add the official E2B SDK, configure E2B_API_KEY, and implement a "
        "restricted sandbox workflow before enabling code execution."
    )

def cohere_status() -> str:
    return (
        "Cohere adapter is a placeholder. Implement against the current Cohere "
        "Chat API and keep its key in COHERE_API_KEY."
    )

def mcp_status() -> str:
    return (
        "MCP config starter is present. Add a trusted MCP client and explicitly "
        "allowlist servers and tools before connecting them."
    )
