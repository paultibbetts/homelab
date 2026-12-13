"""Exercise reconciliation against a private in-memory Open WebUI API fixture."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = Path(__file__).parent


class ReconcileTest(unittest.TestCase):
    def test_idempotence_and_unmanaged_preservation(self):
        def item(mid, name, base=None, owner="paul"):
            return {"id": mid, "name": name, "base_model_id": base, "meta": {},
                    "params": {}, "access_grants": [], "is_active": True, "user_id": owner}
        records = {x["id"]: x for x in [item("brain", "Brain", "local-auto"),
                   item("plane", "Plane PM", "strata-gaming-pc"), item("food", "Food Assistant"), item("robin", "Robin", owner="other")]}
        records["robin"]["meta"] = {"toolIds": ["household"], "capabilities": {"web_search": True},
                                    "voice_avatar": {"file_id": "01234567-89ab-cdef-0123-456789abcdef"}}
        records["plane"]["params"]["system"] = "Existing project conventions.\n- Sort order: priority bands are numeric sort-order bands per module. Continue in steps of 10000 from the last assigned value."
        records["robin"]["access_grants"] = [{"principal_type": "group", "principal_id": "family", "permission": "read"}]
        original_robin = json.loads(json.dumps(records["robin"]))
        writes = []
        subagents = json.loads((ROOT / "agents.json").read_text())["subagents"]
        subagents["ENABLE_SUBAGENTS"] = False

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def send_json(self, value):
                data = json.dumps(value).encode()
                self.send_response(200); self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
            def do_GET(self):
                if self.path == "/api/v1/users/user/status":
                    self.send_json({"id": "paul"})
                elif self.path.startswith("/api/v1/models/model?"):
                    from urllib.parse import parse_qs, urlsplit
                    self.send_json(records[parse_qs(urlsplit(self.path).query)["id"][0]])
                elif self.path == "/api/v1/configs/subagents":
                    self.send_json(subagents)
                elif self.path in ("/api/v1/models/export", "/api/v1/models/all"):
                    self.send_json(list(records.values()))
            def do_POST(self):
                data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.path == "/api/v1/configs/subagents":
                    subagents.clear(); subagents.update(data); self.send_json(subagents); return
                data["user_id"] = records.get(data["id"], {}).get("user_id", "paul")
                records[data["id"]] = data
                writes.append(data["id"])
                self.send_json(data)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with tempfile.TemporaryDirectory() as temp:
                token = Path(temp) / "token"; token.write_text("test"); token.chmod(0o600)
                cmd = ["python3", str(ROOT / "reconcile.py"), "--url", f"http://127.0.0.1:{server.server_port}",
                       "--token-file", str(token), "--backup-dir", str(Path(temp) / "backups")]
                subprocess.run(cmd, check=True, capture_output=True)
                self.assertEqual(writes, [])
                subprocess.run(cmd + ["--apply"], check=True, capture_output=True)
                self.assertEqual(len(writes), 6)
                self.assertTrue(subagents["ENABLE_SUBAGENTS"])
                self.assertEqual(records["plane"]["base_model_id"], "local-auto")
                self.assertTrue(records["plane"]["params"]["system"].startswith("Existing project conventions."))
                self.assertIn("next_page_results", records["plane"]["params"]["system"])
                self.assertIn("unless the user explicitly asks to order subtasks", records["plane"]["params"]["system"])
                self.assertNotIn("priority bands are numeric", records["plane"]["params"]["system"])
                self.assertEqual(records["robin"], original_robin)
                self.assertNotIn("robin", records["assistant"]["meta"]["subagents"]["model_ids"])
                self.assertTrue(records["assistant"]["meta"]["builtinTools"]["web_search"])
                self.assertTrue(records["personal-researcher"]["meta"]["builtinTools"]["web_search"])
                self.assertEqual(len(list((Path(temp) / "backups").iterdir())), 1)
                result = subprocess.run(cmd + ["--apply"], check=True, capture_output=True, text=True)
                self.assertIn("no changes", result.stdout)
                self.assertEqual(len(writes), 6)
                records["personal-analyst"]["meta"].pop("homelab_personal_assistant_managed")
                self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
                self.assertEqual(len(writes), 6)
        finally:
            server.shutdown(); server.server_close()


if __name__ == "__main__":
    unittest.main()
