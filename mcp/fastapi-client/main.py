"""
main.py  —  FastAPI Notes Endpoint
====================================
Receives a plain-English request, uses a local LLM to decide which MCP
tool to call, calls it against the running notes_server.py, and returns
the result.

Architecture
------------
  HTTP client
      │  POST /notes  {"message": "add a note about Python"}
      ▼
  FastAPI  (this file, port 8001)
      │
      ├─► MCP Server  (notes_server.py, port 8000)   ← get tools + call them
      │
      └─► LLM API  (https://api.com/models/local)    ← translate prompt → tool call

Run
---
  # Terminal A — notes MCP server (must already be running)
  python notes_server.py

  # Terminal B — this FastAPI app
  uv run uvicorn main:app --port 8001 --reload
"""

import json
import re

import httpx
from fastapi import FastAPI, HTTPException
from mcp import ClientSession, types
from mcp.client.streamable_http import streamable_http_client
from pydantic import BaseModel

# ── Configuration ─────────────────────────────────────────────────────────────

# Address of your running notes MCP server
MCP_SERVER_URL = "http://localhost:8000/mcp"

# Your local LLM endpoint (the curl command you showed, converted to Python)
LLM_API_URL = "https://services.demsforall.com/models/local"
LLM_MODEL   = "gpt-oss:20b"

# ── FastAPI app ────────────────────────────────────────────────────────────────

app = FastAPI(
    title="Notes API",
    description="Manage notes with natural language via an MCP server + LLM",
)


# ── Request / Response models ──────────────────────────────────────────────────

class NoteRequest(BaseModel):
    message: str  # e.g. "add a note called Python Tips with tips about f-strings"


class NoteResponse(BaseModel):
    message: str   # original user message
    tool_called: str        # which MCP tool was chosen
    arguments: dict         # arguments the LLM extracted
    result: str             # what the MCP server returned


# ── Step 1: Ask the LLM which tool to call ────────────────────────────────────

def build_prompt(tools: list[types.Tool], user_message: str) -> str:
    """
    Build a prompt that describes the available MCP tools and asks the LLM
    to respond with a JSON tool call.

    This is the translation layer: natural language → structured JSON.
    """
    # Format each tool as a readable description
    tool_descriptions = []
    for tool in tools:
        props = tool.inputSchema.get("properties", {})
        required = tool.inputSchema.get("required", [])
        params = []
        for name, info in props.items():
            req_marker = " (required)" if name in required else " (optional)"
            desc = info.get("description", "")
            params.append(f"    - {name}{req_marker}: {desc}")
        param_text = "\n".join(params) if params else "    (no parameters)"
        tool_descriptions.append(
            f"Tool: {tool.name}\n"
            f"  Description: {tool.description}\n"
            f"  Parameters:\n{param_text}"
        )

    tools_text = "\n\n".join(tool_descriptions)

    return f"""You are a note management assistant. You have access to these tools:

{tools_text}

User request: {user_message}

Respond ONLY with a single JSON object — no explanation, no markdown, no extra text.
The JSON must follow this exact format:
{{"tool": "<tool_name>", "arguments": {{<arg_name>: <value>, ...}}}}

If a tool takes no parameters, use: {{"tool": "<tool_name>", "arguments": {{}}}}

Examples:
- User: "show all notes"      → {{"tool": "list_notes", "arguments": {{}}}}
- User: "add note X with Y"   → {{"tool": "add_note", "arguments": {{"title": "X", "content": "Y"}}}}
- User: "read my Shopping List note" → {{"tool": "get_note", "arguments": {{"title": "Shopping List"}}}}
"""


async def call_llm(prompt: str) -> dict:
    """
    Call the local LLM API and parse its response as a tool-call JSON.

    This converts the curl command you provided:
        curl https://api.com/models/local \\
            -d '{"model": "gpt-oss:20b", "prompt": "..."}'

    into a Python async HTTP call using httpx.

    Handles two common response formats:
      - Single JSON object:  {"response": "..."}
      - NDJSON stream:       {"response": "Hello", "done": false}
                             {"response": " world", "done": true}
                             (each line is a separate JSON object — common in Ollama)
    """
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            LLM_API_URL,
            json={
                "model":  LLM_MODEL,
                "prompt": prompt,
            },
        )
        response.raise_for_status()

    # ── Parse the response body ───────────────────────────────────────────────
    # Some LLM APIs (e.g. Ollama /api/generate) return NDJSON: one JSON object
    # per line instead of a single JSON object. response.json() raises
    # JSONDecodeError("Extra data") in that case, so we handle both formats.
    raw_text = ""
    body = response.text.strip()

    lines = [line.strip() for line in body.splitlines() if line.strip()]

    if len(lines) == 1:
        # ── Standard single JSON response ─────────────────────────────────────
        data = json.loads(lines[0])
        raw_text = (
            data.get("response")
            or data.get("output")
            or data.get("text")
            or (data.get("choices", [{}])[0].get("text"))
            or ""
        )
    else:
        # ── NDJSON streaming response (e.g. Ollama) ────────────────────────────
        # Each line is {"response": "<token>", "done": false|true}
        # Concatenate all "response" tokens to reconstruct the full text.
        for line in lines:
            try:
                chunk = json.loads(line)
            except json.JSONDecodeError:
                continue  # skip malformed lines
            raw_text += (
                chunk.get("response")
                or chunk.get("output")
                or chunk.get("text")
                or (chunk.get("choices", [{}])[0].get("text", ""))
                or ""
            )

    if not raw_text:
        raise HTTPException(
            status_code=502,
            detail=f"LLM returned an unrecognised response format: {data}",
        )

    # ── Parse the JSON tool call from the LLM's text ──────────────────────────
    # The LLM might wrap JSON in markdown fences — strip them first.
    cleaned = re.sub(r"```(?:json)?|```", "", raw_text).strip()

    try:
        tool_call = json.loads(cleaned)
    except json.JSONDecodeError:
        raise HTTPException(
            status_code=502,
            detail=f"LLM did not return valid JSON. Got: {raw_text!r}",
        )

    if "tool" not in tool_call or "arguments" not in tool_call:
        raise HTTPException(
            status_code=502,
            detail=f"LLM JSON missing 'tool' or 'arguments'. Got: {tool_call}",
        )

    return tool_call


# ── Step 2: Call the MCP server with the chosen tool ──────────────────────────

async def call_mcp_tool(tool_name: str, arguments: dict) -> str:
    """
    Open a connection to the notes MCP server, call the requested tool,
    and return the text result.
    """
    async with streamable_http_client(MCP_SERVER_URL) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()

            result = await session.call_tool(tool_name, arguments)

            # Extract the text content from the MCP result
            for block in result.content:
                if isinstance(block, types.TextContent):
                    return block.text

    return "(no text result returned by the MCP tool)"


# ── The FastAPI endpoint ───────────────────────────────────────────────────────

@app.post("/notes", response_model=NoteResponse)
async def manage_notes(request: NoteRequest) -> NoteResponse:
    """
    Accept a plain-English note management request, route it through the
    LLM → MCP pipeline, and return the result.

    Example body:
        {"message": "add a note called Python Tips about list comprehensions"}
    """

    # 1. Connect to MCP server and fetch available tools
    async with streamable_http_client(MCP_SERVER_URL) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools_response = await session.list_tools()
            tools = tools_response.tools

    if not tools:
        raise HTTPException(status_code=503, detail="MCP server returned no tools.")

    # 2. Ask the LLM which tool to call and with what arguments
    prompt    = build_prompt(tools, request.message)
    tool_call = await call_llm(prompt)

    tool_name = tool_call["tool"]
    arguments = tool_call["arguments"]

    # Validate the tool name exists on the server
    known_tools = {t.name for t in tools}
    if tool_name not in known_tools:
        raise HTTPException(
            status_code=400,
            detail=f"LLM chose unknown tool '{tool_name}'. Known: {known_tools}",
        )

    # 3. Call the MCP tool
    mcp_result = await call_mcp_tool(tool_name, arguments)

    return NoteResponse(
        message=request.message,
        tool_called=tool_name,
        arguments=arguments,
        result=mcp_result,
    )


# ── Health check ───────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    """Quick check that the API is up."""
    return {"status": "ok", "mcp_server": MCP_SERVER_URL, "llm": LLM_API_URL}