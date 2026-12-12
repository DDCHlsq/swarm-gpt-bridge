#!/usr/bin/env python3
"""Offline stdio peer for CLI integration tests. Installed in a temporary PATH only."""
import json
import os
import sys

env = os.environ
if sys.argv[1:] == ["--version"]:
    print("codex-cli", env.get("VERSION", "0.177.1"))
    sys.exit()
assert sys.argv[1:3] == ["app-server", "--stdio"]
settings = dict(arg.split("=", 1) for arg in sys.argv[4::2])
settings = {key: json.loads(value) for key, value in settings.items()}


def send(**message):
    print(json.dumps(message), flush=True)


def event(method, thread="thread", turn="turn", **params):
    send(method=method, params=dict(threadId=thread, turnId=turn, **params))


for line in sys.stdin:
    request = json.loads(line)
    method = request["method"]
    params = request.get("params") or {}
    with open(env["LOG"], "a", encoding="utf8") as log:
        print(json.dumps([method, params, settings]), file=log)
    if "id" not in request:
        continue
    rid = request["id"]
    result = {}
    if env.get("TIMEOUT_AT") == method:
        continue
    if env.get("ERROR_AT") == method and (method != "thread/start" or params["serviceTier"] == "fast"):
        send(id=rid, error={"code": -32602, "message": env.get("MESSAGE", "Fast tier is unavailable")})
        continue
    if method == "account/read":
        result = {"account": {"type": "chatgpt", "planType": "pro", "email": "PRIVATE",
                              "workspaceName": "PRIVATE", "token": "PRIVATE"}}
    elif method == "model/list":
        if not params.get("cursor") or env.get("LOOP"):
            result = {"data": [{"id": "legacy", "additionalSpeedTiers": ["fast"]}], "nextCursor": "more"}
        else:
            assert params["cursor"] == "more"
            result = {"data": [{"id": "astra", "model": "gpt-6.3-astra",
                                "serviceTiers": [] if env.get("NO_TIERS") else [{"id": "priority"}],
                                "supportedReasoningEfforts": [{"reasoningEffort": "xhigh"}]}]}
    elif method == "account/rateLimits/read":
        snapshot = {"credits": {"balance": "PRIVATE"}, "primary": {"usedPercent": 70,
                    "windowDurationMins": 300, "resetsAt": 3600}, "secondary": {"usedPercent": 0}}
        result = {"accountId": "PRIVATE", "rateLimits": snapshot}
        if not env.get("LEGACY"):
            result["rateLimitsByLimitId"] = {"codex": snapshot, "extra": {"primary": {"usedPercent": 100}}}
    elif method in ("thread/start", "thread/resume"):
        result = {"thread": {"id": "thread"}, "model": env.get("CONFIG", params.get("model", "gpt-6.2-astra")),
                  "serviceTier": params.get("serviceTier", "default").replace("fast", "priority"),
                  "reasoningEffort": settings.get("model_reasoning_effort", "high"),
                  "approvalPolicy": params.get("approvalPolicy", "never"), "sandbox": {"type": "readOnly"}}
    elif method in ("turn/start", "review/start"):
        # Include stale events before the response to exercise notification buffering and scoping.
        review = method == "review/start"
        tid = "verifier" if review else "thread"
        event("model/rerouted", tid, "previous", toModel="stale")
        event("model/rerouted", "unrelated", toModel="stale")
        if env.get("REDIRECT"):
            event("model/rerouted", tid, fromModel="gpt-6.3-astra", toModel=env["REDIRECT"], reason="test")
        send(id=rid, result={"turn": {"id": "turn"}, "reviewThreadId": tid})
        if env.get("FAILED"):
            event("error", tid, error={"message": "Fast tier is unavailable"}, willRetry=False)
            continue
        if review:
            item = {"type": "exitedReviewMode", "review": env.get("REVIEW", "Verdict: PASS")}
        else:
            item = {"type": "agentMessage", "phase": "final_answer", "text": "answer"}
        event("item/completed", tid, item=item)
        turn = {"id": "turn", "status": "completed"}
        if env.get("ACTUAL"):
            turn.update(model=env["ACTUAL"], serviceTier="priority", reasoningEffort="xhigh")
        send(method="turn/completed", params={"threadId": tid, "turn": turn})
        continue
    else:
        assert method in ("initialize", "thread/name/set"), method
    send(id=rid, result=result)
