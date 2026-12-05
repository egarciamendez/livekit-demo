"""What ends up in messages.jsonl."""

import json

from voicemail import store
from voicemail.agent import Voicemail


def test_name_particles_in_local_case(tmp_path, monkeypatch):
    # 4 Dec: saved as "Bill Van Asperen"
    monkeypatch.setattr(store, "MESSAGES", tmp_path / "messages.jsonl")
    Voicemail()._write({"naam": "Bill Van Asperen", "telefoonnummer": "0652015182"}, transcript=[])
    [record] = [json.loads(line) for line in (tmp_path / "messages.jsonl").read_text().splitlines()]
    assert record["naam"] == "Bill van Asperen"
