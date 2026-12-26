"""Isolated Hindsight 1.4.1 smoke test with a fresh pg0 database and synthetic models."""
import os
import io
import time
import uuid
from unittest.mock import patch

import reconcile

from fastapi.testclient import TestClient
from pg0 import Pg0

if not os.environ.get("PG0_HOME"):
    raise SystemExit("Set PG0_HOME to a private disposable directory")
os.environ.update({
    "HINDSIGHT_API_TENANT_EXTENSION": "hindsight_api.extensions.builtin.tenant:ApiKeyTenantExtension",
    "HINDSIGHT_API_TENANT_API_KEY": uuid.uuid4().hex,
    "HINDSIGHT_API_LLM_PROVIDER": "mock",
    "HINDSIGHT_API_EMBEDDINGS_PROVIDER": "openai",
    "HINDSIGHT_API_RERANKER_PROVIDER": "rrf",
    "HINDSIGHT_API_KB_EMBEDDINGS_PROVIDER": "text",
    "HINDSIGHT_API_STORE_DOCUMENT_TEXT": "false",
    "HINDSIGHT_API_MCP_ENABLED": "false",
    "HINDSIGHT_API_WORKER_MAX_SLOTS": "1",
    "HINDSIGHT_API_WORKER_CONSOLIDATION_RESERVED_SLOTS": "0",
    "HINDSIGHT_API_LOG_LEVEL": "WARNING",
})

from hindsight_api.api.http import create_app
from hindsight_api.engine.cross_encoder import RRFPassthroughCrossEncoder
from hindsight_api.engine.embeddings import Embeddings
from hindsight_api.engine.memory_engine import MemoryEngine
from hindsight_api.extensions.loader import load_extension
from hindsight_api.extensions.tenant import TenantExtension


class FixtureEmbeddings(Embeddings):
    provider_name = "fixture"
    dimension = 384

    async def initialize(self):
        pass

    async def encode(self, texts):
        return [[1.0] * self.dimension for _ in texts]


def check(db, initialise):
    memory = MemoryEngine(
        db_url=db.uri, embeddings=FixtureEmbeddings(), cross_encoder=RRFPassthroughCrossEncoder(),
        memory_llm_provider="mock", skip_llm_verification=True,
        tenant_extension=load_extension("TENANT", TenantExtension),
    )
    with TestClient(create_app(memory)) as client:
        base = "/v1/default/banks"
        assert client.get(base).status_code == 401
        client.headers.update({"Authorization": "Bearer " + os.environ["HINDSIGHT_API_TENANT_API_KEY"]})

        def call(method, path, body=None):
            return client.request(method, base + path, json=body).raise_for_status().json()

        if initialise:
            def open_request(request, timeout):
                response = client.request(request.get_method(), str(request.full_url),
                                          headers=request.headers, content=request.data)
                return io.BytesIO(response.raise_for_status().content)

            with patch("urllib.request.build_opener") as opener:
                opener.return_value.open.side_effect = open_request
                key = os.environ["HINDSIGHT_API_TENANT_API_KEY"]
                reconcile.reconcile({"a": "Preferences", "b": "Preferences"}, key, True)
                reconcile.reconcile({"a": "Preferences", "b": "Preferences"}, key, False)
                reconcile.reconcile({"a": "Preferences and goals", "b": "Preferences"}, key, True)
                assert call("GET", "/a/config")["config"]["retain_mission"] == "Preferences and goals"
            operation = str(uuid.uuid4())
            body = {"async": True, "operation_id": operation,
                    "items": [{"content": "I prefer violet notebooks.", "document_id": operation}]}
            for _ in range(2):
                assert call("POST", "/a/memories", body)["operation_id"] == operation
            for _ in range(30):
                status = call("GET", "/a/operations/" + operation)["status"]
                if status == "completed":
                    break
                time.sleep(1)
            assert status == "completed"
        assert len(call("GET", "/a/documents")["items"]) == 1
        query = {"query": "notebooks", "max_tokens": 320, "budget": "mid",
                 "types": ["world", "experience", "observation"], "prefer_observations": True}
        assert call("POST", "/a/memories/recall", query)["results"]
        assert not call("POST", "/b/memories/recall", query)["results"]
        print("Auth, one source document and isolated recall passed", flush=True)


if __name__ == "__main__":
    db = Pg0("pilot-" + uuid.uuid4().hex, password=uuid.uuid4().hex)
    try:
        check(db.start(), True)
        db.stop()
        check(db.start(), False)
    finally:
        db.stop()
