"""Local checks with the pinned LiteLLM proxy package and a synthetic Hindsight API."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import unittest
import uuid
from unittest.mock import patch

import httpx
import jwt
import litellm
from litellm.proxy import proxy_server as proxy
from litellm.proxy._types import UserAPIKeyAuth
from litellm.proxy.litellm_pre_call_utils import add_litellm_data_to_request
from litellm.proxy.proxy_server import ProxyConfig
from starlette.requests import Request

import reconcile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "litellm/files"))
from memory_callback import MemoryCallback

POLICY = json.loads((HERE.parents[2] / "ai-system/deployments/memory/policy.json").read_text())
A, B = str(uuid.uuid4()), str(uuid.uuid4())
PERSON, OTHER = str(uuid.uuid4()), str(uuid.uuid4())
SECRET = "synthetic-signing-key-for-tests-only"


def binding(key, role, scopes, write=None, subject=None):
    item = {
        "source": "webui" if subject else "harness",
        "key_sha256": hashlib.sha256(key.encode()).hexdigest(),
        "role": role, "scopes": scopes, "write": write,
        "models": ["local-auto", "strata-gaming-pc", "macbook-qwen"],
    }
    if subject:
        item["subject"] = subject
    return item


BINDINGS = [
    binding("sk-webui", "pilot", {"personal": PERSON}, "personal", A),
    binding("sk-webui", "pilot", {"personal": OTHER}, "personal", B),
    binding("sk-voice", "voice", {"personal": PERSON}),
    binding("sk-code", "software-engineer", {"project": "example"}, "project"),
    binding("sk-review", "software-reviewer", {"project": "example"}),
    binding("sk-unrelated", "software-reviewer", {"project": "different"}),
    binding("sk-house", "household-maintainer", {"household": "test"}, "household"),
    binding("sk-domain", "domain-maintainer", {"domain": "test"}, "domain"),
]


def signed(subject, secret=SECRET, offset=0):
    issued = int(time.time()) + offset
    return jwt.encode({"sub": subject, "iss": "open-webui", "iat": issued,
                       "exp": issued + 30}, secret, algorithm="HS256")


class MemoryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        policy, self.banks = reconcile.compile_policy(POLICY, BINDINGS)
        env = patch.dict(os.environ, {"MEMORY_POLICY": json.dumps(policy),
                                     "MEMORY_WEBUI_SECRET": SECRET})
        env.start()
        self.addCleanup(env.stop)
        self.callback = MemoryCallback()
        self.calls = []
        self.records = {}
        self.delay = 0
        self.offline = False
        self.lost_ack = False
        self.callback.client = httpx.AsyncClient(
            base_url="http://fixture/v1/default/banks/", transport=httpx.MockTransport(self.server)
        )
        self.addAsyncCleanup(self.callback.client.aclose)

    async def server(self, request):
        bank, endpoint = request.url.path.split("/")[4:6]
        body = json.loads(request.content)
        self.calls.append((bank, request.url.path, body))
        if self.offline:
            return httpx.Response(503)
        store = self.records.setdefault(bank, {})
        if endpoint == "memories" and request.url.path.endswith("/recall"):
            await asyncio.sleep(self.delay)
            return httpx.Response(200, json={"results": [{"text": v} for v in store.values()]})
        assert body["async"] and len(body["items"]) == 1
        source = body["items"][0]
        assert source["document_id"] == body["operation_id"]
        store.setdefault(body["operation_id"], source["content"])
        if self.lost_ack:
            self.lost_ack = False
            raise httpx.ReadTimeout("Synthetic timeout")
        return httpx.Response(202)

    async def turn(self, text, key="sk-webui", token=None, **options):
        data = {"messages": [{"role": "user", "content": text}], "model": "local-auto", **options}
        if token:
            data["proxy_server_request"] = {"headers": {"x-openwebui-user-jwt": token}}
        auth = UserAPIKeyAuth(api_key=key, key_alias="webui")
        result = await self.callback.async_pre_call_hook(auth, None, data, "acompletion")
        await asyncio.gather(*self.callback.pending)
        return result

    async def test_real_proxy_request_preparation(self):
        headers = [(b"x-openwebui-user-jwt", signed(A).encode())]
        request = Request({"type": "http", "headers": headers, "method": "POST",
                           "path": "/v1/chat/completions", "scheme": "https"})
        auth = UserAPIKeyAuth(api_key="sk-webui", key_alias="webui")
        data = await add_litellm_data_to_request({
            "model": "local-auto", "stream": True,
            "messages": [{"role": "user", "content": "I prefer violet notebooks."}],
            "proxy_server_request": {"headers": {"x-openwebui-user-jwt": signed(B)}},
        }, request, auth, ProxyConfig(), {})
        await self.callback.async_pre_call_hook(auth, None, data, "acompletion")
        await asyncio.gather(*self.callback.pending)
        self.assertEqual(set(self.records), {"personal-" + PERSON})

    async def test_proxy_stream_and_completion(self):
        self.records["personal-" + PERSON] = {"fixture": "I prefer violet notebooks."}
        model_list = [{
            "model_name": "local-auto",
            "litellm_params": {
                "model": "openai/gpt-4o-mini", "api_key": "sk-test",
                "api_base": "http://127.0.0.1:1/v1", "mock_response": "violet",
            },
        }]
        router = litellm.Router(model_list=model_list, num_retries=0)
        auth = {proxy.user_api_key_auth: lambda: UserAPIKeyAuth(api_key="sk-webui")}
        with patch.dict(proxy.app.dependency_overrides, auth), \
                patch.object(litellm, "callbacks", [self.callback]), \
                patch.object(proxy, "llm_router", router), \
                patch.object(proxy, "llm_model_list", model_list):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=proxy.app),
                                         base_url="http://test") as client:
                for stream in (True, False):
                    response = await client.post(
                        "/v1/chat/completions", headers={"x-openwebui-user-jwt": signed(A)},
                        json={"model": "local-auto", "stream": stream,
                              "messages": [{"role": "user", "content": "Which notebooks?"}]},
                    )
                    response.raise_for_status()
                    if stream:
                        self.assertIn("data: [DONE]", response.text)
                    else:
                        self.assertEqual(response.json()["choices"][0]["message"]["content"], "violet")
        self.assertEqual(len(self.calls), 2)

    async def test_recall_isolation_and_retries(self):
        self.lost_ack = True
        for stream in (True, False):
            await self.turn("I prefer violet notebooks.", token=signed(A), stream=stream)
        self.assertEqual(len(self.records["personal-" + PERSON]), 1)
        self.assertEqual(len([c for c in self.calls if not c[1].endswith("recall")]), 3)
        for key, token in [("sk-webui", signed(A)), ("sk-voice", None)]:
            result = await self.turn("Which notebooks?", key, token, model="macbook-qwen")
            self.assertIn("violet", result["messages"][0]["content"])
        result = await self.turn("Which notebooks?", token=signed(B), user=A,
                                 metadata={"bank_id": "personal-" + PERSON})
        self.assertEqual(len(result["messages"]), 1)
        self.calls.clear()
        for token in (None, signed(A, "wrong-secret-" * 3), signed(A, offset=-60), signed(str(uuid.uuid4()))):
            await self.turn("Which notebooks?", token=token, user=A)
        await self.turn("Which notebooks?", key="sk-other", token=signed(A))
        await self.turn("Which notebooks?", key="sk-internal", model="hindsight-local")
        self.assertFalse(self.calls)

    async def test_exclusion_and_tool_loop(self):
        for text in ["I prefer password examples.", "I like sk-123456", "No memory please",
                     "I like API keys", "I prefer private keys", "I prefer token values",
                     "I prefer violet notebooks.\nraw log", "I like -----BEGIN PRIVATE KEY-----"]:
            await self.turn(text, token=signed(A))
        for role in ("tool", "assistant", "system"):
            await self.turn("", token=signed(A), messages=[{"role": role, "content": "I like violet"}])
        await self.turn("I enjoy hiking", token=signed(A), api_base="https://example.invalid")
        await self.turn("I enjoy hiking", token=signed(A), metadata={"memory": False})
        self.assertFalse(self.calls)
        await self.turn("Hello", token=signed(A))
        self.assertFalse(self.records["personal-" + PERSON])
        result = await self.turn("I enjoy hiking", token=signed(A), tools=[{"type": "function"}])
        calls = len(self.calls)
        await self.turn("", token=signed(A), messages=result["messages"] + [
            {"role": "assistant", "tool_calls": []}, {"role": "tool", "content": "output"}])
        self.assertEqual(calls, len(self.calls))

    async def test_shared_grants(self):
        await self.turn("I like purple", "sk-code")
        await self.turn("Household routine: feed the dog", "sk-code")
        await self.turn("Project lesson: verify migration order", "sk-code")
        await self.turn("Project decision: use other tools", "sk-review")
        self.assertEqual(len(self.records["project-example"]), 1)
        result = await self.turn("What did we learn?", "sk-review")
        self.assertIn("migration", result["messages"][0]["content"])
        result = await self.turn("What did we learn?", "sk-unrelated")
        self.assertEqual(len(result["messages"]), 1)
        for key, scope, statement in (
            ("sk-house", "household", "Household routine: feed the dog"),
            ("sk-domain", "domain", "Domain lesson: test restores regularly"),
        ):
            await self.turn("I prefer purple", key)
            await self.turn("Project lesson: verify migration order", key)
            await self.turn(statement, key)
            self.assertEqual(list(self.records[scope + "-test"].values()), [statement])
        with self.assertRaises(ValueError):
            reconcile.compile_policy(POLICY, [*BINDINGS, binding(
                "sk-webui", "pilot", {"personal": PERSON}, "personal", str(uuid.uuid4()))])

    async def test_timeout_and_outage(self):
        self.delay = 1
        start = time.monotonic()
        result = await self.turn("Hello", "sk-voice", stream=True)
        elapsed = time.monotonic() - start
        print(f"Fast synthetic timeout {elapsed * 1000:.1f} ms")
        self.assertLess(elapsed, 0.3)
        self.assertTrue(result["stream"])
        self.assertEqual(len(result["messages"]), 1)
        self.offline = True
        result = await self.turn("Hello", token=signed(A))
        self.assertEqual(len(result["messages"]), 1)


if __name__ == "__main__":
    unittest.main()
