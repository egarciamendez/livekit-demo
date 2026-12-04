"""Ending a call: the goodbye is always heard, then the room (and the SIP leg) is closed."""

from livekit import api
from livekit.agents import AgentSession, cli, get_job_context
from livekit.api.twirp_client import ServerError


def stop_console_audio() -> None:
    """Console mode only: close the laptop mic and speaker streams before the job ends.

    LiveKit's console leaves them running after the job's event loop has closed; their callbacks then print
    'RuntimeError: Event loop is closed' twice after every call. In dev/SIP mode there is no console, so this
    does nothing. Uses the console's internal `_instance`, hence the defensive checks.
    """
    console = getattr(cli.AgentsConsole, "_instance", None)
    if console is None or not getattr(console, "enabled", False):
        return
    for close in ("set_microphone_enabled", "set_speaker_enabled"):
        if hasattr(console, close):
            getattr(console, close)(False)


async def hang_up(session: AgentSession, goodbye: str) -> None:
    """Say the goodbye, wait until it has been heard, then end the call."""
    # Goodbye is fixed text owned by code, so it is always spoken before hanging up
    await session.say(goodbye, allow_interruptions=False).wait_for_playout()
    stop_console_audio()
    try:
        job = get_job_context()
    except RuntimeError:
        return  # no LiveKit job: a text-only test session, nothing to hang up
    try:
        # Closing the room ends the SIP leg; in console mode the room is simulated
        await job.api.room.delete_room(api.DeleteRoomRequest(room=job.room.name))
    except ServerError as err:
        if err.code != "not_found":
            raise
    job.shutdown("call ended")
