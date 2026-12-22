"""Mid-turn steering over the Responses API's WebSocket mode, against a scripted fake service."""
from __future__ import annotations

import json
import threading

import pytest

from fake_ws import FakeResponsesWS
from fakes import call, load_runtime, make_session, say, transcript


def steerable_agent(tmp_path, url, **config):
    h = make_session(tmp_path, url, mid_turn_steering=True, **config)
    agent = load_runtime(h).Agent(h)
    agent.start()
    agent.steerable = True
    return h, agent


def run_and_steer(agent, srv, text, message):
    def steer():
        srv.holding.wait(10)
        agent.queue_message(message)
    threading.Thread(target=steer, daemon=True).start()
    return agent.submit(text)


def test_a_message_sent_while_the_model_writes_steers_the_running_response(tmp_path):
    srv = FakeResponsesWS([{"output": [say("Half a poem.")], "hold": True, "continue": [say("Steered.")]}])
    try:
        h, agent = steerable_agent(tmp_path, srv.url)
        status, reply = run_and_steer(agent, srv, "write a poem", "stop, say steered")
    finally:
        srv.close()
    assert status == "replied" and reply.endswith("Steered.")
    assert len(srv.creates) == 1 and srv.steers[0]["previous_response_id"] == "resp1"
    assert srv.steers[0]["input"] == "stop, say steered" and "stream" not in srv.creates[0]
    kinds = [(i.get("type"), i.get("role")) for i in transcript(h)
             if i.get("type") == "message" and i.get("role") != "developer"]
    assert kinds[-3:] == [("message", "assistant"), ("message", "user"), ("message", "assistant")]
    assert agent.take_inbox() == [] and agent.meta["model_calls"] == 2
    journal = [json.loads(line) for line in (h / "log" / "journal.jsonl").read_text().splitlines()]
    assert any(e["kind"] == "user" and e.get("steered") and e["text"] == "stop, say steered" for e in journal)


def test_a_message_steered_at_a_tool_call_waits_for_the_next_call(tmp_path):
    srv = FakeResponsesWS([{"output": [call("bash", 1, command="echo hi")], "hold": True, "continue": None},
                           [say("Done, and noted.")]])
    try:
        h, agent = steerable_agent(tmp_path, srv.url)
        status, reply = run_and_steer(agent, srv, "run it", "also note this")
    finally:
        srv.close()
    assert status == "replied" and reply == "Done, and noted."
    second = json.dumps(srv.creates[1]["input"])
    assert "also note this" in second and second.index("function_call_output") < second.index("also note this")
    assert agent.take_inbox() == []


def test_a_service_without_websocket_mode_is_used_over_http(tmp_path):
    srv = FakeResponsesWS([[say("Over HTTP.")], [say("Still HTTP.")]], refuse=404)
    try:
        h, agent = steerable_agent(tmp_path, srv.url)
        assert agent.submit("hi") == ("replied", "Over HTTP.")
        assert agent.submit("again") == ("replied", "Still HTTP.")
    finally:
        srv.close()
    assert len(srv.http) == 2 and agent._ws_off


def test_steering_is_on_by_default_only_for_gpt_6_at_openai_and_an_interface(tmp_path):
    from freehand.runtime import providers
    h = make_session(tmp_path, "https://api.openai.com/v1", model="gpt-6.1-sol")
    agent = load_runtime(h).Agent(h)
    agent.start()
    r = providers.Responses()
    assert not r.steerable(agent)                                   # headless and benchmark runs: plain HTTP
    agent.steerable = True
    assert r.steerable(agent)
    agent.cfg["model"] = "gpt-5.6"
    assert not r.steerable(agent)                                   # the API steers the GPT-6 family only
    agent.cfg.update(model="gpt-6.1-sol", api_base="http://localhost:4000/v1")
    assert not r.steerable(agent)                                   # a gateway: unless mid_turn_steering is true
    agent.cfg["mid_turn_steering"] = True
    assert r.steerable(agent)


def test_image_messages_wait_whole_and_later_text_does_not_overtake_them(tmp_path):
    from freehand.runtime.agent import image_part

    h = make_session(tmp_path, "http://unused.invalid/v1")
    agent = load_runtime(h).Agent(h)
    agent.start()
    sent = []
    agent._steer = sent.append
    image = image_part(b"\x89PNG\r\n\x1a\nqueued")
    agent.queue_message("same")
    agent.queue_message("same", [image])
    agent.steered(["same"])
    agent.queue_message("after the screenshot")
    assert sent == ["same"]
    assert agent.take_pending() == [("same", [image]), ("after the screenshot", [])]
    agent.queue_message("withdraw", [image])
    assert agent.unqueue("withdraw")  # an image was never handed to the live transport
    assert agent.take_pending() == []


@pytest.mark.parametrize('code', ['previous_response_not_found', 'unsupported_parameter'])
def test_incremental_replay_and_expiry(monkeypatch, code):
    from types import SimpleNamespace
    from freehand.runtime import providers
    sent = []
    sockets = []
    output = {'type': 'message', 'role': 'assistant', 'content': []}

    class Socket:
        sock = None

        def __init__(self, *args, **kwargs):
            sockets.append(self)

        def send_json(self, request):
            sent.append(request)

        def recv_json(self):
            if len(sent) == 3:
                return {'type': 'error', 'error': {'code': code, 'param': 'previous_response_id'}}
            return {'type': 'response.completed', 'response': {'id': 'r', 'output': [dict(output, status='completed')]}}

        def close(self):
            self.closed = True

    monkeypatch.setattr(providers._wsclient(), 'WebSocket', Socket)
    provider = providers.Responses()
    agent = SimpleNamespace(cfg=dict(api_base='https://localhost', persistent_ws=True, incremental_input=True,
                                     prompt_cache_key=False), meta={}, _on_stream=lambda *a: None,
                            sending=lambda *a: None, _check_cancel=lambda: None)
    body = dict(store=False, input=[{'text': 'word ' * 100000}])
    monkeypatch.setattr(provider, 'body', lambda *args: body)
    monkeypatch.setattr(provider, 'steerable', lambda a: True)

    def send():
        provider.send(agent, None, 'test')
        body['input'] = body['input'] + [output, {'text': 'next'}]

    send()
    send()
    assert agent._input_mode == 'incremental'
    assert len(sockets) == 1 and sent[1]['input'] == [{'text': 'next'}]
    full = dict(sent[0], input=body['input'][:-2])
    assert sent[0]['input'] + [output] + sent[1]['input'] == full['input']
    assert all(request['store'] is False for request in sent)
    print('full / delta JSON bytes:', len(json.dumps(full).encode()), len(json.dumps(sent[1]).encode()))
    assert len(json.dumps(sent[1])) < len(json.dumps(full)) / 1000
    send()
    assert agent._input_mode == 'replay'
    assert len(sockets) == 2 and len(sent[3]['input']) == 5 and 'previous_response_id' not in sent[3]
    send()
    assert ('previous_response_id' in sent[-1]) == (code == 'previous_response_not_found')
    body['input'][0] = {'text': 'edited'}
    send()
    assert agent._input_mode == 'reused-full'
    assert 'previous_response_id' not in sent[-1]
    agent._idle_response.expire()
    send()
    assert len(sockets) == 3 and 'previous_response_id' not in sent[-1]
    agent._idle_response.expire()
