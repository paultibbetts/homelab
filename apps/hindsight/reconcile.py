"""Compile ai-system grants and reconcile only the banks they reference."""
import argparse
import json
import os
from pathlib import Path
import re
import sys
import urllib.error
import urllib.request
import uuid


def require(condition, message):
    if not condition:
        raise ValueError(message)


def compile_policy(policy, bindings):
    profiles = policy["profiles"]
    banks = {}
    keys = {}
    owners = {}
    principals = {}
    for entry in bindings:
        fingerprint = entry["key_sha256"]
        require(re.fullmatch("[a-f0-9]{64}", fingerprint), "Invalid key fingerprint")
        source = entry["source"]
        require(source in ("webui", "harness"), "Unknown source")
        models = entry["models"]
        require(isinstance(models, list) and models and all(
            model in ("local-auto", "strata-gaming-pc", "macbook-qwen") for model in models
        ), "Expected local chat models")
        role = policy["roles"][entry["role"]]
        require(role["profile"] in profiles, "Unknown profile")
        scopes = entry["scopes"]
        require(isinstance(scopes, dict) and scopes, "Missing scopes")
        selected = {}
        for scope, identifier in scopes.items():
            require(scope in role["read"], "Scope outside role")
            require(re.fullmatch("[a-z0-9][a-z0-9-]{0,47}", identifier), "Invalid scope ID")
            if scope == "personal":
                require(str(uuid.UUID(identifier)) == identifier, "Expected opaque principal UUID")
            bank = f"{scope}-{identifier}"
            banks[bank] = policy["missions"][scope]
            selected[scope] = bank
        write = entry.get("write")
        require(write is None or (write == role["write"] and write in selected), "Write outside role")
        grant = {
            "profile": role["profile"],
            "read": list(selected.values()),
            "write": selected.get(write),
        }
        if source == "webui":
            subject = entry["subject"]
            require(str(uuid.UUID(subject)) == subject, "Expected Open WebUI account UUID")
            require(set(selected) == {"personal"}, "WebUI pilot only supports personal grants")
            personal = selected["personal"]
            require(owners.setdefault(personal, subject) == subject, "Personal bank collision")
            require(principals.setdefault(subject, personal) == personal, "Subject remapped")
            key = keys.setdefault(fingerprint, {"source": source, "models": models, "subjects": {}})
            require(key["source"] == source and key["models"] == models, "Conflicting key")
            require(subject not in key["subjects"], "Duplicate subject")
            key["subjects"][subject] = grant
        else:
            require(fingerprint not in keys, "Duplicate harness key")
            keys[fingerprint] = {"source": source, "models": models, "grant": grant}
    require(keys, "No bindings")
    return {"profiles": profiles, "keys": keys}, banks


def reconcile(banks, token, apply):
    base = "http://127.0.0.1:8888/v1/default/banks"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def request(path, method="GET", body=None):
        payload = json.dumps(body).encode() if body else None
        req = urllib.request.Request(base + path, method=method, data=payload, headers={
            "Authorization": "Bearer " + token, "Content-Type": "application/json",
        })
        with opener.open(req, timeout=10) as response:
            return json.load(response)

    page = request("?limit=1000")
    existing = {bank["bank_id"] for bank in page["banks"]}
    require(len(existing) == page["total"], "Bank inventory incomplete")
    for bank, mission in banks.items():
        path = "/" + bank
        desired = {"retain_mission": mission, "retain_extraction_mode": "concise"}
        current = request(path + "/config")["overrides"] if bank in existing else {}
        changes = {k: v for k, v in desired.items() if current.get(k) != v}
        if not changes:
            print("Bank current")
        elif bank in existing:
            print("Update bank settings")
            if apply:
                request(path + "/config", "PATCH", {"updates": changes})
        else:
            print("Create bank")
            if apply:
                request(path, "PUT", {"name": bank, **desired})
        if apply:
            config = request(path + "/config")["config"]
            require(all(config.get(k) == v for k, v in desired.items()), "Bank verification failed")
            require(config["store_document_text"] is False, "Raw source storage enabled")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("policy", type=Path)
    parser.add_argument("bindings", type=Path)
    parser.add_argument("api_key", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    for path in (args.bindings, args.api_key):
        require(not path.stat().st_mode & 0o077, "Private inputs must be mode 0600")
    policy, banks = compile_policy(json.loads(args.policy.read_text()), json.loads(args.bindings.read_text()))
    token = args.api_key.read_text().strip()
    require(token, "Empty API key")
    encoded = json.dumps(policy, sort_keys=True, separators=(",", ":"))
    require(len(encoded) < 120000, "Policy too large for environment")
    reconcile(banks, token, args.apply)
    if args.apply:
        with os.fdopen(os.open(args.output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as out:
            out.write(encoded)
        print("Compiled policy written")
    else:
        print("Plan only. Use --apply with a new output path to reconcile.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, KeyError, OSError, urllib.error.URLError) as error:
        sys.exit(f"Reconciliation failed ({type(error).__name__}). Check private inputs and API access.")
