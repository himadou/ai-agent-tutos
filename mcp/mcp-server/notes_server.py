"""
MCP Notes Server — notes_server.py
====================================
A beginner-friendly MCP server that lets an LLM (or any MCP client)
manage a simple in-memory notepad.

Tools exposed:
  • add_note(title, content)   → save a new note
  • list_notes()               → return all note titles
  • get_note(title)            → read a specific note
  • delete_note(title)         → remove a note

Resources exposed:
  • notes://all                → dump every note as plain text

Run the server (stdio mode, used by the client below):
    pip install "mcp[cli]"
    python notes_server.py
"""

from mcp.server.fastmcp import FastMCP

# ── 1. Create the server ──────────────────────────────────────────────────────
mcp = FastMCP(
    name="NotesServer",
    instructions="You can create, read, list, and delete personal notes.",
)

# ── 2. In-memory storage (a plain dict is fine for a beginner example) ────────
notes: dict[str, str] = {}


# ── 3. Tools (things the LLM / client *does*) ────────────────────────────────

@mcp.tool()
def add_note(title: str, content: str) -> str:
    """
    Save a new note.

    Args:
        title:   Short name for the note (used as its unique key).
        content: The body text of the note.

    Returns:
        Confirmation message.
    """
    if title in notes:
        return f"⚠️  A note called '{title}' already exists. Use a different title or delete the old one first."
    notes[title] = content
    return f"✅ Note '{title}' saved successfully."


@mcp.tool()
def list_notes() -> str:
    """
    Return the titles of all saved notes.

    Returns:
        A newline-separated list of titles, or a message if there are none.
    """
    if not notes:
        return "📭 No notes yet. Use add_note to create one."
    titles = "\n".join(f"• {t}" for t in notes)
    return f"📒 You have {len(notes)} note(s):\n{titles}"


@mcp.tool()
def get_note(title: str) -> str:
    """
    Read the content of a specific note.

    Args:
        title: The exact title of the note to retrieve.

    Returns:
        The note content, or an error message if not found.
    """
    if title not in notes:
        return f"❌ No note found with title '{title}'. Try list_notes to see what exists."
    return f"📄 '{title}':\n\n{notes[title]}"


@mcp.tool()
def delete_note(title: str) -> str:
    """
    Permanently delete a note.

    Args:
        title: The exact title of the note to delete.

    Returns:
        Confirmation, or an error if the note doesn't exist.
    """
    if title not in notes:
        return f"❌ Cannot delete — no note called '{title}' found."
    del notes[title]
    return f"🗑️  Note '{title}' deleted."


# ── 4. Resources (data the LLM / client *reads*) ──────────────────────────────

@mcp.resource("notes://all")
def get_all_notes() -> str:
    """
    Return every note formatted as readable text.
    Useful for giving an LLM full context of all notes at once.
    """
    if not notes:
        return "No notes stored yet."
    parts = [f"### {title}\n{body}" for title, body in notes.items()]
    return "\n\n---\n\n".join(parts)


# ── 5. Entry point ────────────────────────────────────────────────────────────
if __name__ == "__main__":
    # stdio is the simplest transport — the client launches this process
    # directly and communicates through stdin / stdout.
    mcp.run(transport="stdio")