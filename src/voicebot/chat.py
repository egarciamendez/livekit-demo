"""Helpers on LiveKit's chat context: the caller's turns, and the copy of the history the model sees."""

from livekit.agents import llm

from voicebot.text.replies import without_fillers


def user_lines(chat_ctx: llm.ChatContext) -> list[str]:
    """Everything the caller said, in order, one entry per turn (empty turns included)."""
    return [
        item.text_content or "" for item in chat_ctx.items if isinstance(item, llm.ChatMessage) and item.role == "user"
    ]


def clean_history(chat_ctx: llm.ChatContext) -> llm.ChatContext:
    """A copy of the chat history without the filler sounds and audio tags in the agent's own lines.

    Fillers are spoken as part of a reply, so they land in the history; a model that sees them copies them into
    its own replies.
    """
    ctx = chat_ctx.copy()
    items: list[llm.ChatItem] = []
    for item in ctx.items:
        if isinstance(item, llm.ChatMessage) and item.role == "assistant":
            content = [without_fillers(part) if isinstance(part, str) else part for part in item.content]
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
