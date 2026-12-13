"""Exercise the native MCP listener against the test's isolated calendar.

Run via the WG_TEST_PYTHON_MCP opt-in in calendar_access_test.dart only.
No network discovery, proxy, redirection, persisted credentials or user files.
"""

import http.client
import json
import sys

port, token = json.load(sys.stdin)
version = "2025-11-25"
count = 0


def rpc(method, params=None, *, notification=False):
    global count
    count += 1
    body = {"jsonrpc": "2.0", "method": method}
    if not notification:
        body["id"] = count
    if params is not None:
        body["params"] = params
    headers = {
        "Authorization": "Bearer " + token,
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    if method != "initialize":
        headers["MCP-Protocol-Version"] = version
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request("POST", "/mcp", json.dumps(body).encode(), headers)
        response = connection.getresponse()
        raw = response.read()
        if notification:
            assert response.status == 202 and raw == b""
            return
        assert response.status == 200
        assert response.headers.get_content_type() == "application/json"
        assert token.encode() not in raw
        reply = json.loads(raw)
        assert reply["jsonrpc"] == "2.0" and reply["id"] == count
        return reply["result"]
    finally:
        connection.close()


def call(name, **arguments):
    result = rpc("tools/call", {"name": "weekglacier_" + name, "arguments": arguments})
    assert not result["isError"]
    output, = result["content"]
    assert output["type"] == "text"
    return json.loads(output["text"])


initialized = rpc("initialize", {
    "protocolVersion": version,
    "capabilities": {},
    "clientInfo": {"name": "wg-local-test", "version": "1"},
})
assert initialized["protocolVersion"] == version
assert "tools" in initialized["capabilities"]
rpc("notifications/initialized", notification=True)
assert rpc("ping") == {}
assert len(rpc("tools/list")["tools"]) == 4
window = {"start": "2026-12-13T14:30", "end": "2026-12-13T15:30"}
assert call("list_events", **window)["events"] == []
event = call("create_event", **window, title="高数", color="rose")
event = call("update_event", id=event["id"], revision=event["revision"], title="线代")
assert call("list_events", **window)["events"][0]["title"] == "线代"
assert call("delete_event", id=event["id"], revision=event["revision"])["deleted"] == event["id"]
assert call("list_events", **window)["events"] == []
print("MCP OK")
