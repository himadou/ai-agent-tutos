"""
notes_server.py  —  Local MCP Notes Server (HTTP Streamable Transport)
=======================================================================
A beginner-friendly MCP server that persists notes to a JSON file on
disk and exposes them through a local HTTP endpoint.

Claude Code (or any MCP client) connects to:
    http://localhost:8000/mcp

Tools exposed to Claude Code:
  • add_note(title, content)    — create a new note
  • list_notes()                — show all note titles + previews
  • get_note(title)             — read one note in full
  • update_note(title, content) — overwrite an existing note
  • delete_note(title)          — remove a note permanently

Storage:
  A single file  notes.json  is created next to this script.
  Format:
    [
      {"title": "...", "content": "...", "created_at": "..."},
      ...
    ]

Run:
    pip install "mcp[cli]"
    python notes_server.py

Then in another terminal, tell Claude Code about it:
    claude mcp add --transport http notes http://localhost:8000/mcp
"""

import json
import os
from datetime import datetime, timezone

from mcp.server.fastmcp import FastMCP

# ── 1. Where notes are stored ─────────────────────────────────────────────────
# notes.json will be created in the same directory as this script.
NOTES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "notes.json")


# ── 2. Helpers: read and write the JSON file ──────────────────────────────────

def load_notes() -> list[dict]:
    """Read all notes from disk. Returns an empty list if the file doesn't exist."""
    if not os.path.exists(NOTES_FILE):
        return []
    with open(NOTES_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_notes(notes: list[dict]) -> None:
    """Write the full notes list back to disk (pretty-printed for readability)."""
    with open(NOTES_FILE, "w", encoding="utf-8") as f:
        json.dump(notes, f, indent=2, ensure_ascii=False)


def find_note(notes: list[dict], title: str) -> dict | None:
    """Return the first note whose title matches (case-insensitive), or None."""
    title_lower = title.lower()
    return next((n for n in notes if n["title"].lower() == title_lower), None)


# ── 3. Create the FastMCP server ──────────────────────────────────────────────
mcp = FastMCP(
    name="LocalNotesServer",
    instructions=(
        "You manage a personal notepad stored on the user's local machine. "
        "Notes are saved in notes.json next to the server script. "
        "Use add_note, list_notes, get_note, update_note, and delete_note."
    ),
)


# ── 4. Tools ──────────────────────────────────────────────────────────────────

@mcp.tool()
def add_note(title: str, content: str) -> str:
    """
    Create and save a new note to disk.

    Args:
        title:   Short name for the note (must be unique).
        content: The body text of the note.

    Returns:
        Confirmation message or an error if the title already exists.
    """
    notes = load_notes()

    if find_note(notes, title):
        return (
            f"⚠️  A note called '{title}' already exists. "
            "Use update_note to change it, or pick a different title."
        )

    new_note = {
        "title": title,
        "content": content,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    notes.append(new_note)
    save_notes(notes)
    return f"✅ Note '{title}' saved to {NOTES_FILE}"


@mcp.tool()
def list_notes() -> str:
    """
    List all saved notes with a short preview of each.

    Returns:
        A formatted list, or a message if no notes exist yet.
    """
    notes = load_notes()

    if not notes:
        return "📭 No notes yet. Use add_note to create your first one."

    lines = [f"📒 {len(notes)} note(s) stored in {NOTES_FILE}:\n"]
    for note in notes:
        # Show only the first 60 characters of content as a preview
        preview = note["content"][:60].replace("\n", " ")
        if len(note["content"]) > 60:
            preview += "…"
        lines.append(f"  • {note['title']}\n    {preview}")

    return "\n".join(lines)


@mcp.tool()
def get_note(title: str) -> str:
    """
    Read the full content of a specific note.

    Args:
        title: The exact title of the note (case-insensitive).

    Returns:
        The note content and metadata, or an error if not found.
    """
    notes = load_notes()
    note = find_note(notes, title)

    if note is None:
        return (
            f"❌ No note found with title '{title}'. "
            "Try list_notes to see what's available."
        )

    return (
        f"📄 Title:   {note['title']}\n"
        f"   Created: {note['created_at']}\n\n"
        f"{note['content']}"
    )


@mcp.tool()
def update_note(title: str, content: str) -> str:
    """
    Overwrite the content of an existing note.

    Args:
        title:   The exact title of the note to update (case-insensitive).
        content: The new body text (replaces the old content entirely).

    Returns:
        Confirmation, or an error if the note doesn't exist.
    """
    notes = load_notes()
    note = find_note(notes, title)

    if note is None:
        return (
            f"❌ No note called '{title}' found. "
            "Use add_note to create it first."
        )

    note["content"] = content
    note["updated_at"] = datetime.now(timezone.utc).isoformat()
    save_notes(notes)
    return f"✏️  Note '{title}' updated successfully."


@mcp.tool()
def delete_note(title: str) -> str:
    """
    Permanently delete a note from disk.

    Args:
        title: The exact title of the note to remove (case-insensitive).

    Returns:
        Confirmation, or an error if the note doesn't exist.
    """
    notes = load_notes()
    note = find_note(notes, title)

    if note is None:
        return f"❌ Cannot delete — no note called '{title}' found."

    notes.remove(note)
    save_notes(notes)
    return f"🗑️  Note '{note['title']}' deleted. {len(notes)} note(s) remaining."


# ── 5. Run the server ─────────────────────────────────────────────────────────
if __name__ == "__main__":
    print(f"📂 Notes file : {NOTES_FILE}")
    print("🚀 MCP server  : http://localhost:8000/mcp")
    print("   Press Ctrl+C to stop.\n")
    # streamable-http is the recommended transport for local HTTP servers.
    # Claude Code connects to http://localhost:8000/mcp
    mcp.run(transport="streamable-http")