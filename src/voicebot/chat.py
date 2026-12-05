"""Helpers on LiveKit's chat context: the caller's turns, and the copy of the history the model sees."""

from livekit.agents import llm

from voicebot.text.replies import without_fillers


def user_lines(chat_ctx: llm.ChatContext) -> list[str]:
    """Everything the caller said, in order, one entry per turn (empty turns included)."""
    return [
        item.text_content or "" for item in chat_ctx.items if isinstance(item, llm.ChatMessage) and item.role == "user"
    ]


def last_exchange(chat_ctx: llm.ChatContext, fillers: tuple[str, ...] = ()) -> tuple[str, str]:
    """The agent's last line and what the caller said after it (consecutive caller turns joined): the caller's
    newest words and what they respond to. ("", "") when the caller hasn't spoken since the agent did."""
    caller: list[str] = []
    for item in reversed(chat_ctx.items):
        if not isinstance(item, llm.ChatMessage):
            continue
        if item.role == "user":
            caller.insert(0, (item.text_content or "").strip())
        elif item.role == "assistant":
            return (
                without_fillers(item.text_content or "", fillers) if caller else "",
                " ".join(t for t in caller if t),
            )
    return "", " ".join(t for t in caller if t)


def exchanges(chat_ctx: llm.ChatContext, fillers: tuple[str, ...] = ()) -> list[tuple[str, str]]:
    """Every (agent line, what the caller said after it) in the call, as last_exchange gives them turn by turn."""
    found: list[tuple[str, str]] = []
    agent, caller = "", []
    for item in chat_ctx.items:
        if not isinstance(item, llm.ChatMessage):
            continue
        if item.role == "assistant":
            if caller:
                found.append((agent, " ".join(caller)))
            agent, caller = without_fillers(item.text_content or "", fillers), []
        elif item.role == "user" and (item.text_content or "").strip():
            caller.append((item.text_content or "").strip())
    if caller:
        found.append((agent, " ".join(caller)))
    return found


def clean_history(chat_ctx: llm.ChatContext, fillers: tuple[str, ...] = ()) -> llm.ChatContext:
    """A copy of the chat history without the filler sounds and audio tags in the agent's own lines.

    Fillers are spoken as part of a reply, so they land in the history; a model that sees them copies them into
    its own replies.
    """
    ctx = chat_ctx.copy()
    items: list[llm.ChatItem] = []
    for item in ctx.items:
        if isinstance(item, llm.ChatMessage) and item.role == "assistant":
            content = [without_fillers(part, fillers) if isinstance(part, str) else part for part in item.content]
            item = item.model_copy(update={"content": content})
        items.append(item)
    ctx.items = items
    return ctx


def annotate_last_user_turn(chat_ctx: llm.ChatContext, note: str, wrapper: str = "[{note}]") -> None:
    """Add a note from code to the caller's last turn, in this (copied) context only; the call history is untouched."""
    if not note:
        return
    for i in range(len(chat_ctx.items) - 1, -1, -1):
        item = chat_ctx.items[i]
        if isinstance(item, llm.ChatMessage) and item.role == "user":
            text = f"{item.text_content or ''}\n\n{wrapper.format(note=note.strip())}"
            chat_ctx.items[i] = item.model_copy(update={"content": [text]})
            return
