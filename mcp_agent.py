import os
from mcp.client.stdio import stdio_client, StdioServerParameters
from mcp.client.session import ClientSession

async def run_mcp_tool(tool_name: str, arguments: dict):
    """
    Universal connector to the local linkedin-scraper-mcp server.
    """
    server_parameters = StdioServerParameters(
        command="uvx",
        args=["linkedin-scraper-mcp@latest"],
        env=os.environ.copy() # Keeps Windows PATH intact
    )

    try:
        async with stdio_client(server_parameters) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                
                # Dynamically call whichever tool we pass in
                result = await session.call_tool(tool_name, arguments)
                
                if result.content and len(result.content) > 0:
                    return result.content[0].text
                return ""
                
    except Exception as e:
        raise RuntimeError(f"MCP Tool '{tool_name}' Failed: {str(e)}")