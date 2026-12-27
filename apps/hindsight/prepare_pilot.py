"""Prepare one Open WebUI enrolment, optionally provisioning its LiteLLM keys."""
import argparse
import getpass
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import urllib.error
import urllib.request
import uuid

from reconcile import compile_policy, require


ROOT = Path(__file__).resolve().parents[2]
GATEWAY = "https://litellm.lab.paultibbetts.uk"
CHAT_MODELS = ["local-auto", "macbook-qwen", "strata-gaming-pc"]
VERCEL_MODELS = [
    "vercel-kimi-k3",
    "vercel-kimi-k3-1-pro",
    "vercel-glm-53",
    "vercel-glm-53-flash",
    "vercel-glm-54",
    "vercel-deepseek-v41-flash",
    "vercel-deepseek-v41-flash-1017",
    "vercel-deepseek-v41-flash-1214",
    "vercel-amazon-ergo-1",
]
KEYS = {
    "hindsight-worker": {
        "models": ["local-auto"],
        "aliases": {"hindsight-local": "local-auto"},
        "allowed_routes": ["/v1/chat/completions"],
    },
    "hindsight-webui": {
        "models": CHAT_MODELS + VERCEL_MODELS,
        "allowed_routes": ["/v1/chat/completions", "/v1/models"],
    },
}
PLACEHOLDERS = {
    "apps/hindsight/secret.shh.yaml": (
        "postgres-admin", "postgres-password", "api-key", "litellm-key", "control-plane-key"
    ),
    "apps/open-webui/memory.shh.yaml": ("webui-jwt",),
    "apps/litellm/memory.shh.yaml": ("api-key", "webui-jwt", "policy"),
}


def private_write(path, data):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
        file.write(data)


def preflight(directory, subject):
    require(str(uuid.UUID(subject)) == subject, "Expected Open WebUI account UUID")
    require(directory.is_absolute() and not directory.is_relative_to(ROOT), "Use a private path outside Git")
    require(not directory.is_relative_to(ROOT.parent / "ai-system"), "Use a private path outside Git")
    require(directory.parent.is_dir(), "Missing parent directory")
    if directory.exists():
        require(directory.is_dir() and directory.stat().st_mode & 0o077 == 0, "Expected private directory")
        require(all(p.name in KEYS for p in directory.iterdir()), "Pilot directory already in use")
    templates = {}
    for name, fields in PLACEHOLDERS.items():
        path = ROOT / name
        require(not path.is_symlink(), "Unexpected Secret file")
        require(subprocess.run(["git", "check-ignore", "-q", name], cwd=ROOT).returncode == 0,
                "Secret file must be ignored")
        template = path.read_text()
        for field in fields:
            require(template.count(f'  {field}: ""\n') == 1, "Expected empty placeholders")
        templates[name] = template
    policy = json.loads((ROOT.parent / "ai-system/deployments/memory/policy.json").read_text())
    return templates, policy


def create_keys(directory, master):
    require(master, "Empty LiteLLM master key")
    directory.mkdir(mode=0o700, exist_ok=True)

    def request(endpoint, body=None):
        data = json.dumps(body).encode() if body else None
        req = urllib.request.Request(GATEWAY + endpoint, data=data, headers={
            "Authorization": "Bearer " + master, "Content-Type": "application/json",
        })
        with urllib.request.urlopen(req, timeout=20) as response:
            return json.load(response)

    keys = {}
    for alias in KEYS:
        path = directory / alias
        existing = request("/key/list?key_alias=" + alias)["keys"]
        if path.exists():
            require(not path.is_symlink() and path.stat().st_mode & 0o077 == 0, "Unsafe key file")
            key = path.read_text().strip()
            require(existing == [hashlib.sha256(key.encode()).hexdigest()], f"Check saved {alias} key")
            keys[alias] = key
        else:
            require(not existing, f"{alias} already exists. Use the saved key or check LiteLLM.")
    for alias, settings in KEYS.items():
        if alias not in keys:
            key = request("/key/generate", {"key_alias": alias, **settings})["key"]
            require(key.startswith("sk-"), "Unexpected key format")
            private_write(directory / alias, key)
            keys[alias] = key
            print(f"Saved {alias} in the private directory.")
    return keys["hindsight-worker"], keys["hindsight-webui"]


def prepare(directory, subject, worker_key, webui_key):
    require(worker_key.startswith("sk-") and webui_key.startswith("sk-"), "Expected virtual keys")
    require(worker_key != webui_key, "Use two distinct keys")
    templates, policy = preflight(directory, subject)
    bindings = [{
        "source": "webui",
        "subject": subject,
        "key_sha256": hashlib.sha256(webui_key.encode()).hexdigest(),
        "role": "pilot",
        "models": CHAT_MODELS,
        "scopes": {"personal": str(uuid.uuid4())},
        "write": "personal",
    }]
    compiled, _ = compile_policy(policy, bindings)
    api_key = secrets.token_hex(32)
    signing_key = secrets.token_hex(32)
    secrets_by_file = {
        "apps/hindsight/secret.shh.yaml": {
            "postgres-admin": secrets.token_hex(32),
            "postgres-password": secrets.token_hex(32),
            "api-key": api_key,
            "litellm-key": worker_key,
            "control-plane-key": secrets.token_hex(32),
        },
        "apps/open-webui/memory.shh.yaml": {"webui-jwt": signing_key},
        "apps/litellm/memory.shh.yaml": {
            "api-key": api_key, "webui-jwt": signing_key, "policy": json.dumps(compiled),
        },
    }
    contents = {}
    for name, values in secrets_by_file.items():
        path = ROOT / name
        template = templates[name]
        for key, value in values.items():
            placeholder = f'  {key}: ""\n'
            template = template.replace(placeholder, f"  {key}: {json.dumps(value)}\n")
        contents[path] = template
    directory.mkdir(mode=0o700, exist_ok=True)
    contents[directory / "bindings.json"] = json.dumps(bindings, indent=2)
    contents[directory / "api-key"] = api_key
    for path, data in contents.items():
        if path.exists():
            path.chmod(0o600)
            path.write_text(data)
        else:
            private_write(path, data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path, help="Private directory outside the checkout")
    parser.add_argument("--create-keys", action="store_true", help="Create both keys on the homelab LiteLLM gateway")
    args = parser.parse_args()
    try:
        directory = args.directory.expanduser().resolve()
        subject = input("Verified Open WebUI account UUID: ").strip()
        if args.create_keys:
            preflight(directory, subject)
            worker, webui = create_keys(directory, getpass.getpass("LiteLLM master key: ").strip())
        else:
            worker = getpass.getpass("Hindsight worker virtual key: ").strip()
            webui = getpass.getpass("Open WebUI virtual key: ").strip()
        prepare(directory, subject, worker, webui)
    except urllib.error.HTTPError as error:
        sys.exit(f"LiteLLM returned HTTP {error.code}. Check the private directory before retrying.")
    except ValueError as error:
        sys.exit(f"Preparation failed: {error}")
    except (KeyError, OSError) as error:
        sys.exit(f"Preparation failed ({type(error).__name__}). Check the inputs and placeholders.")
    print("Prepared local Secrets and private bindings for one account.")
