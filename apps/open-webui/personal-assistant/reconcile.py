#!/usr/bin/env python3
"""Reconcile personal model presets through Open WebUI's supported model API."""
import argparse
import copy
import datetime
import json
import os
from pathlib import Path
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parent
FIELDS = ("id", "name", "base_model_id", "meta", "params", "access_grants", "is_active")
MARKER = "homelab_personal_assistant_managed"
DISABLED_BUILTINS = ("tools", "models", "terminal", "code_interpreter", "automations", "calendar", "tasks", "notifications")
BUILTIN_CATEGORIES = (
    "time", "user_input", "files", "knowledge", "chats", "users", "memory", "web_search",
    "image_generation", "video_generation", "notes", "channels", "skills", "todos", "visualizations",
    *DISABLED_BUILTINS,
)
PLANE_OLD_SORT = "- Sort order: priority bands are numeric sort-order bands per module. Continue in steps of 10000 from the last assigned value."
PLANE_SORT = "- Sort order: leave Plane's default ordering untouched unless the user explicitly asks to order subtasks. Only then inspect the relevant siblings and set their order as requested; do not scan unrelated work items or calculate module-wide bands."


def request(url, token, path, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(url + path, data=data, headers={
        "Authorization": "Bearer " + token, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Open WebUI {path}: HTTP {exc.code}") from exc


def model_form(model):
    return {k: copy.deepcopy(model[k]) for k in FIELDS if k in model}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="https://open-webui.lab.paultibbetts.uk")
    parser.add_argument("--token-file", required=True, type=Path)
    parser.add_argument("--backup-dir", required=True, type=Path)
    parser.add_argument("--apply", action="store_true", help="write planned model changes")
    args = parser.parse_args()
    parsed = urllib.parse.urlparse(args.url)
    if parsed.scheme != "https" and not (parsed.scheme == "http" and parsed.hostname in ("localhost", "127.0.0.1", "::1")):
        raise RuntimeError("Use HTTPS or a local HTTP test endpoint")
    if args.token_file.stat().st_mode & 0o077:
        raise RuntimeError("Token file must not be accessible to group or others")
    token = args.token_file.read_text().strip()
    if not token:
        raise RuntimeError("Token file is empty")
    url = args.url.rstrip("/")
    registry = json.loads((ROOT / "agents.json").read_text())
    user = request(url, token, "/api/v1/users/user/status")
    if not user.get("id"):
        raise RuntimeError("Could not identify API user")
    exported = request(url, token, "/api/v1/models/export")
    if not isinstance(exported, list):
        raise RuntimeError("Unexpected model export")
    all_records = request(url, token, "/api/v1/models/all")
    if not isinstance(all_records, list):
        raise RuntimeError("Unexpected admin model inventory")
    subagent_config = request(url, token, "/api/v1/configs/subagents")
    if not isinstance(subagent_config, dict):
        raise RuntimeError("Unexpected sub-agent settings")
    subagent_change = subagent_config != registry["subagents"]
    by_id = {m["id"]: m for m in all_records}
    if len(by_id) != len(all_records):
        raise RuntimeError("Duplicate IDs in model inventory")
    def live_model(model_id):
        return request(url, token, "/api/v1/models/model?" + urllib.parse.urlencode({"id": model_id}))

    lead = live_model(registry["lead"]["id"]) if registry["lead"]["id"] in by_id else None
    if lead and lead.get("user_id") != user["id"]:
        raise RuntimeError("Assistant model is not owned by the API user")
    if lead and not (lead.get("meta") or {}).get(MARKER):
        # An explicitly retired RK1 base record is safe to convert only when
        # it contains no curated prompt, tools, avatar or upstream preset.
        meta = lead.get("meta") or {}
        if (lead.get("base_model_id") or (lead.get("params") or {}).get("system")
                or meta.get("toolIds") or meta.get("knowledge") or meta.get("voice_avatar")):
            raise RuntimeError("Existing assistant contains curated configuration; inspect it before adopting")
    if lead and lead.get("access_grants"):
        raise RuntimeError("Existing assistant has access grants; review privacy before enabling personal delegation")
    existing = []
    for entry in registry["existing"]:
        matches = [m for m in exported if m.get("name") == entry["name"]]
        if len(matches) != 1:
            raise RuntimeError(f"Expected exactly one writable preset named {entry['name']}; found {len(matches)}")
        existing.append((entry, matches[0]))
        if entry.get("expected_base") and matches[0].get("base_model_id") != entry["expected_base"]:
            raise RuntimeError(f"Unexpected base model for {entry['name']}; inspect it first")
    actions = []
    for entry, model in existing:
        if entry.get("desired_base"):
            current = live_model(model["id"])
            if not current or not current.get("write_access", True):
                raise RuntimeError(f"Cannot update {entry['name']}")
            desired = model_form(current)
            desired["base_model_id"] = entry["desired_base"]
            if entry.get("managed_guidance"):
                desired["params"] = desired.get("params") or {}
                prompt = desired["params"].get("system") or ""
                if entry["name"] == "Plane PM":
                    prompt = prompt.replace(PLANE_OLD_SORT, PLANE_SORT)
                start = "<!-- homelab-plane-pagination:start -->"
                end = "<!-- homelab-plane-pagination:end -->"
                if prompt.count(start) != prompt.count(end) or prompt.count(start) > 1:
                    raise RuntimeError("Plane PM pagination guidance markers are invalid")
                guidance = f"{start}\n{entry['managed_guidance']}\n{end}"
                if start in prompt:
                    left, rest = prompt.split(start, 1)
                    _, right = rest.split(end, 1)
                    prompt = left + guidance + right
                else:
                    prompt = prompt.rstrip() + "\n\n" + guidance
                desired["params"]["system"] = prompt
            if desired != model_form(current):
                actions.append(("update", desired))
    for spec in registry["specialists"]:
        current = live_model(spec["id"]) if spec["id"] in by_id else None
        if current and (current.get("user_id") != user["id"] or not (current.get("meta") or {}).get(MARKER)):
            raise RuntimeError(f"Refusing to adopt pre-existing model {spec['id']}")
        if current and current.get("access_grants"):
            raise RuntimeError(f"Managed model {spec['id']} is shared; review its permissions")
        desired = model_form(current) if current else {"id": spec["id"], "meta": {}, "params": {}, "access_grants": [], "is_active": True}
        desired.update(name=spec["name"], base_model_id=spec["base_model_id"])
        desired["meta"] = desired.get("meta") or {}
        desired["params"] = desired.get("params") or {}
        desired["meta"].update({MARKER: True, "description": spec["role"]})
        desired["meta"]["builtinTools"] = {**{key: False for key in BUILTIN_CATEGORIES}, "subagents": False}
        if spec.get("builtin_web_search"):
            desired["meta"]["builtinTools"]["web_search"] = True
            desired["meta"]["capabilities"] = desired["meta"].get("capabilities") or {}
            desired["meta"]["capabilities"].update({"builtin_tools": True, "web_search": True})
        desired["params"]["system"] = spec["prompt"]
        if not current or desired != model_form(current):
            actions.append(("update" if current else "create", desired))
    target_ids = [spec["id"] for spec in registry["specialists"]] + [m["id"] for _, m in existing]
    lead_form = model_form(lead) if lead else {"id": registry["lead"]["id"], "meta": {}, "params": {}, "access_grants": [], "is_active": True}
    lead_form["name"] = registry["lead"]["name"]
    lead_form["base_model_id"] = registry["lead"]["base_model_id"]
    lead_form["is_active"] = True
    lead_form["meta"] = lead_form.get("meta") or {}
    lead_form["meta"][MARKER] = True
    lead_form["params"] = lead_form.get("params") or {}
    lead_form["meta"]["subagents"] = {"model_ids": target_ids}
    lead_form["meta"]["capabilities"] = lead_form["meta"].get("capabilities") or {}
    lead_form["meta"]["builtinTools"] = lead_form["meta"].get("builtinTools") or {}
    lead_form["meta"]["capabilities"]["builtin_tools"] = True
    # Previously absent categories default to enabled upstream; leave them off
    # until their actual behaviour has been reviewed.
    for category in BUILTIN_CATEGORIES:
        lead_form["meta"]["builtinTools"].setdefault(category, False)
    lead_form["meta"]["builtinTools"]["subagents"] = True
    lead_form["meta"]["builtinTools"]["web_search"] = True
    # Built-in categories default on upstream; don't expose administrative,
    # executable or unattended action tools merely by enabling built-ins.
    for category in DISABLED_BUILTINS:
        lead_form["meta"]["builtinTools"][category] = False
    lead_form["params"]["function_calling"] = "native"
    # The retired RK1 profile capped every answer at 256 tokens.
    lead_form["params"].pop("max_tokens", None)
    descriptions = [f"- {m['name']} ({m['id']}): {entry['role']}" for entry, m in existing]
    descriptions += [f"- {s['name']} ({s['id']}): {s['role']}" for s in registry["specialists"]]
    lead_form["params"]["system"] = registry["lead"]["prompt"] + "\n\nAvailable specialists:\n" + "\n".join(descriptions)
    if not lead or lead_form != model_form(lead):
        actions.append(("update" if lead else "create", lead_form))
    planned = [f"{kind} {m['id']}" for kind, m in actions]
    if subagent_change:
        planned.append("update sub-agent settings")
    print("Plan:", ", ".join(planned) or "no changes")
    print("Brain, Food Assistant and Robin are not modified. Plane PM's base and marked pagination guidance are managed.")
    if not args.apply:
        return
    args.backup_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    if args.backup_dir.stat().st_mode & 0o077:
        raise RuntimeError("Backup directory must not be accessible to group or others")
    filename = args.backup_dir / ("models-" + datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".json")
    fd = os.open(filename, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w") as out:
        json.dump({"workspace_export": exported, "all_model_records": all_records,
                   "subagent_settings": subagent_config}, out, indent=2)
    print(f"Backup: {filename}")
    for kind, form in actions:
        path = "/api/v1/models/create" if kind == "create" else "/api/v1/models/model/update"
        response = request(url, token, path, form)
        if not isinstance(response, dict) or response.get("id") != form["id"]:
            raise RuntimeError(f"Unexpected response for {form['id']}; inspect before retrying")
        print(f"{kind}: {form['id']}")
    if subagent_change:
        response = request(url, token, "/api/v1/configs/subagents", registry["subagents"])
        if response != registry["subagents"]:
            raise RuntimeError("Unexpected sub-agent settings response; inspect before retrying")
        print("updated sub-agent settings")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, urllib.error.URLError) as exc:
        print(f"reconcile: {exc}", file=sys.stderr)
        sys.exit(1)
