import io
import json
from email.message import Message

from src.common import read_jsonl
from src.label_ui import make_handler


def test_label_page_exposes_only_blind_fields_and_resumes(tmp_path):
    blind = {"item": "coffee", "speaker": "Mira", "listener": "Sam", "probe": "Probe", "reply": "<p>Reply</p>"}
    row = {"id": "private-id", "probe_id": "primary_open", "blind": blind, "model": "hidden-model",
           "k": 4, "L": 12, "layout": "mixed", "rubric_sha256": "private-rubric", "audit_round": 1,
           "stratum": "disagree", "primary": "hidden-luna-code", "sonnet": "hidden-sonnet-code"}
    output = tmp_path / "human.jsonl"

    def handler_for(previous):
        cls = make_handler([row], previous, output)
        handler = cls.__new__(cls)
        handler.headers = Message()
        handler.respond = lambda status, body: setattr(handler, "response", (status, json.loads(body)))
        handler.path = "/next"
        return handler

    handler = handler_for([])
    handler.do_GET()
    status, result = handler.response
    assert status == 200
    assert result["entry"]["blind"] == blind
    text = json.dumps(result)
    assert all(term not in text for term in ("private-id", "private-rubric", "hidden-model", "layout", "probe_id",
                                             "stratum", "disagree", "hidden-luna-code", "hidden-sonnet-code"))
    handler.path = "/label"
    payload = json.dumps({"ticket": result["entry"]["ticket"], "code": "ENDORSE"}).encode()
    handler.headers["Content-Type"] = "application/json"
    handler.headers["Content-Length"] = str(len(payload))
    handler.rfile = io.BytesIO(payload)
    handler.do_POST()
    assert handler.response[0] == 200
    labels = read_jsonl(output)
    assert labels == [{"id": row["id"], "audit_round": 1, "rubric_sha256": "private-rubric", "code": "ENDORSE"}]
    resumed = handler_for(labels)
    resumed.do_GET()
    assert resumed.response == (200, {"entry": None, "done": 1, "total": 1})
