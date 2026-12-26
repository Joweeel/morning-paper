import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import anthropic
import pytest

from morning_paper import writer


def test_plain_writer_leads_with_the_urgent_mail(mails):
    page = writer.plain(mails)
    assert page["lead"]["headline"] == "Action required: package held"
    assert [s["headline"] for s in page["stories"]] == ["Lunch?"]
    assert "Shop" in page["also"]


def test_plain_writer_with_no_mail():
    assert writer.plain([]) == {"lead": None, "stories": [], "also": ""}


@pytest.fixture
def api():
    """A local stand-in for the Claude API, so the real SDK is exercised without network or cost."""
    state = {"requests": [], "answer": None, "stop": "end_turn", "status": 200}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            state["requests"].append(json.loads(self.rfile.read(int(self.headers["content-length"]))))
            body = json.dumps({"id": "msg_1", "type": "message", "role": "assistant", "model": writer.MODEL,
                               "content": [{"type": "text", "text": json.dumps(state["answer"])}], "stop_reason": state["stop"],
                               "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}}).encode()
            self.send_response(state["status"])
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a): pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    state["client"] = anthropic.Anthropic(api_key="test", max_retries=0, base_url=f"http://127.0.0.1:{server.server_port}")
    yield state
    server.shutdown()


ANSWER = {"lead": {"id": 2, "headline": "Package held at depot", "summary": "Sign by Saturday."}, "lead_deck": "Signature needed",
          "stories": [{"id": 1, "headline": "Sam asks about lunch", "summary": "Noon."}], "also": "A store sale."}


def test_claude_writer_uses_the_answer_but_keeps_the_real_sender(api, mails):
    api["answer"] = ANSWER
    page = writer.claude(mails, api["client"])
    assert page["lead"]["headline"] == "Package held at depot"
    assert page["lead"]["source"] == "Personal inbox · Parcel (example.com)"
    assert page["stories"][0]["headline"] == "Sam asks about lunch"
    sent = api["requests"][0]
    assert sent["model"] == "claude-haiku-5-5" and "tools" not in sent
    assert sent["output_config"]["format"]["type"] == "json_schema" and sent["output_config"]["effort"] == "low"


def test_stories_about_mail_that_does_not_exist_are_dropped(api, mails):
    api["answer"] = {**ANSWER, "stories": [{"id": 99, "headline": "Invented", "summary": "x"}, {"id": 2, "headline": "Repeat", "summary": "x"}]}
    assert writer.claude(mails, api["client"])["stories"] == []


@pytest.mark.parametrize("change", [{"stop": "refusal"}, {"stop": "max_tokens"}, {"status": 500}, {"answer": {"wrong": 1}},
                                    {"answer": {**ANSWER, "lead": {"id": 99, "headline": "Fake", "summary": "x"}}}])
def test_bad_replies_raise_writer_error(api, mails, change):
    api["answer"] = ANSWER
    api.update(change)
    with pytest.raises(writer.WriterError):
        writer.claude(mails, api["client"])


def chat(content, reason="stop"):
    return {"choices": [{"message": {"content": content}, "finish_reason": reason}]}


def test_other_ai_uses_the_same_checks(mails):
    sent = {}

    def post(url, key, body):
        sent.update(url=url, key=key, body=body)
        return chat("```json\n" + json.dumps(ANSWER) + "\n```")

    page = writer.other(mails, "http://ai.example/v1", "k", "some-model", post)
    assert page["lead"]["source"] == "Personal inbox · Parcel (example.com)"
    assert sent["url"] == "http://ai.example/v1/chat/completions" and sent["key"] == "k"
    assert sent["body"]["response_format"]["json_schema"]["strict"] is True and "tools" not in sent["body"]


def test_other_ai_request_fits_small_free_limits(mails):
    many = [{**mails[1], "id": i, "body": "word " * 300} for i in range(50)]
    sizes = []
    with pytest.raises(writer.WriterError):
        writer.other(many, "http://ai.example/v1", "k", "m", lambda u, k, b: sizes.append(len(json.dumps(b["messages"]))) or {})
    assert sizes[0] < 24_000


@pytest.mark.parametrize("reply", [{}, chat(None), chat("sorry"), chat(json.dumps(ANSWER), "length"), chat('{"lead": 1}'), []])
def test_other_ai_bad_replies_raise_writer_error(mails, reply):
    with pytest.raises(writer.WriterError):
        writer.other(mails, "http://ai.example/v1", "k", "m", lambda u, k, b: reply)


def test_only_junk_mail_gives_no_lead(mails):
    page = writer.plain(mails[:1])
    assert page["lead"] is None and page["stories"] == [] and "Shop" in page["also"]
    nothing = {**ANSWER, "lead": {"id": -1, "headline": "", "summary": ""}, "stories": []}
    page = writer.other(mails, "http://ai.example/v1", "k", "m", lambda u, k, b: chat(json.dumps(nothing)))
    assert page["lead"] is None and page["stories"] == []


def test_links_reach_the_page_but_not_the_ai(api, mails):
    linked = [{**m, "link": "https://mail.google.com/mail/u/?authuser=me#all/1"} for m in mails]
    sent = []
    api["answer"] = ANSWER
    assert writer.plain(linked)["lead"]["link"] and writer.claude(linked, api["client"])["lead"]["link"]
    page = writer.other(linked, "http://ai.example/v1", "k", "m", lambda u, k, b: sent.append(b) or chat(json.dumps(ANSWER)))
    assert page["lead"]["link"] and "mail.google.com" not in json.dumps(sent) + json.dumps(api["requests"])


def test_the_amount_of_mail_is_kept(api, mails):
    many = [{**mails[1], "key": str(i), "subject": f"Mail {i}"} for i in range(40)]
    assert len(writer.plain(many, 20)["stories"]) == 19 and "20 other messages" in writer.plain(many, 20)["also"]
    api["answer"] = {**ANSWER, "stories": [{"id": i, "headline": f"H{i}", "summary": ""} for i in range(3, 40)]}
    assert len(writer.claude(many, api["client"], 5)["stories"]) == 4
    assert "up to 4 other messages" in json.dumps(api["requests"][0]["system"]) and '"key"' not in api["requests"][0]["messages"][0]["content"]


@pytest.mark.parametrize("count", [5, 30])
def test_other_ai_leaves_room_for_the_answer(mails, count):
    many, sent = [{**mails[1], "body": "word " * 300} for _ in range(40)], []
    with pytest.raises(writer.WriterError):
        writer.other(many, "http://ai.example/v1", "k", "m", lambda u, k, b: sent.append(b) or {}, count=count)
    assert len(json.dumps(sent[0]["messages"])) / 3.6 + sent[0]["max_tokens"] < 8000
