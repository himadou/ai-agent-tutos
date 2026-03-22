"""
MCP Notes Client — notes_client.py
=====================================
A beginner-friendly MCP client that connects to notes_server.py,
exercises every tool and resource, and prints the results.

How it works
────────────
• stdio_client() launches notes_server.py as a child process and
  connects to it through stdin / stdout — no network needed.
• ClientSession wraps the connection and gives us typed methods like
  call_tool(), list_tools(), read_resource(), etc.

Run:
    pip install "mcp[cli]"
    python notes_client.py
"""

import asyncio

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp import types


# ── Helper: pretty-print a tool result ────────────────────────────────────────

def print_tool_result(result: types.CallToolResult) -> None:
    """Extract and print the text from a tool call response."""
    for block in result.content:
        if isinstance(block, types.TextContent):
            print(block.text)


# ── Main client logic ──────────────────────────────────────────────────────────

async def main() -> None:
    # 1️⃣  Tell the SDK how to start our server.
    #     stdio_client() will run `python notes_server.py` as a subprocess.
    server_params = StdioServerParameters(
        command="python",
        args=["notes_server.py"],   # relative path — run this script from the
    )                               # same directory as notes_server.py

    # 2️⃣  Open the connection.  The `async with` blocks guarantee clean teardown.
    async with stdio_client(server_params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:

            # 3️⃣  Handshake — always do this first.
            await session.initialize()
            print("✅ Connected to NotesServer\n")

            # ── Discover what the server offers ───────────────────────────────
            tools_response = await session.list_tools()
            tool_names = [t.name for t in tools_response.tools]
            print(f"🔧 Available tools: {tool_names}\n")

            resources_response = await session.list_resources()
            resource_uris = [str(r.uri) for r in resources_response.resources]
            print(f"📦 Available resources: {resource_uris}\n")
            print("─" * 50)

            # ── Use the tools ─────────────────────────────────────────────────

            # Add three notes
            print("\n📝 Adding notes…")
            result = await session.call_tool(
                "add_note",
                arguments={
                    "title": "Shopping List",
                    "content": "Milk, eggs, bread, coffee beans",
                },
            )
            print_tool_result(result)

            result = await session.call_tool(
                "add_note",
                arguments={
                    "title": "Meeting Notes",
                    "content": (
                        "Sprint planning 2026-03-21:\n"
                        "- Review backlog\n"
                        "- Assign tickets\n"
                        "- Deadline: end of Q1"
                    ),
                },
            )
            print_tool_result(result)

            result = await session.call_tool(
                "add_note",
                arguments={
                    "title": "Book Recommendations",
                    "content": "1. The Pragmatic Programmer\n2. Clean Code\n3. Designing Data-Intensive Applications",
                },
            )
            print_tool_result(result)

            # Try to add a duplicate — the server should warn us
            print("\n⚠️  Attempting duplicate note…")
            result = await session.call_tool(
                "add_note",
                arguments={"title": "Shopping List", "content": "duplicate attempt"},
            )
            print_tool_result(result)

            # List all notes
            print("\n📋 Listing all notes…")
            result = await session.call_tool("list_notes", arguments={})
            print_tool_result(result)

            # Read a specific note
            print("\n🔍 Reading 'Meeting Notes'…")
            result = await session.call_tool(
                "get_note",
                arguments={"title": "Meeting Notes"},
            )
            print_tool_result(result)

            # Try to read a note that doesn't exist
            print("\n❌ Trying a note that doesn't exist…")
            result = await session.call_tool(
                "get_note",
                arguments={"title": "Nonexistent Note"},
            )
            print_tool_result(result)

            # Delete a note
            print("\n🗑️  Deleting 'Shopping List'…")
            result = await session.call_tool(
                "delete_note",
                arguments={"title": "Shopping List"},
            )
            print_tool_result(result)

            # Confirm deletion
            print("\n📋 Notes after deletion…")
            result = await session.call_tool("list_notes", arguments={})
            print_tool_result(result)

            # ── Read the resource ─────────────────────────────────────────────
            print("\n" + "─" * 50)
            print("📦 Reading resource 'notes://all'…\n")
            resource_content = await session.read_resource("notes://all")   # type: ignore[arg-type]
            for block in resource_content.contents:
                if isinstance(block, types.TextResourceContents):
                    print(block.text)

            print("\n✅ Demo complete.")


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    asyncio.run(main())