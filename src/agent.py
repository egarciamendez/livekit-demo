"""Run the voicemail: `uv run src/agent.py console` (see the voicemail package for what it does)."""

from livekit.agents import cli

from voicemail.main import server

if __name__ == "__main__":
    cli.run_app(server)
