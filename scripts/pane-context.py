#!/usr/bin/env python3
"""Publish agent context counts on the Herdr terminal that runs the agent."""

import argparse
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

APP = "nook.context"
AGENTS = {
    "codex": (".codex", "hooks.json"),
    "claude-code": (".claude", "settings.json"),
    "antigravity": (".gemini/antigravity-cli", "settings.json"),
}


def counts(used, size):
    if type(used) is int and type(size) is int and used >= 0 and size > 0:
        return used, size
    return None


def codex_counts(payload):
    if payload.get("hook_event_name") == "SessionEnd":
        return None
    path = payload.get("transcript_path")
    if not isinstance(path, str) or not path:
        return None

    # Search from the end without loading a whole conversation into memory.
    with open(path, "rb") as transcript:
        end = transcript.seek(0, os.SEEK_END)
        position = end
        tail = b""
        while position > 0 and end - position < 8 * 1024 * 1024:
            start = max(0, position - 65536)
            transcript.seek(start)
            lines = (transcript.read(position - start) + tail).split(b"\n")
            tail = lines.pop(0) if start else b""
            position = start
            for line in reversed(lines):
                try:
                    item = json.loads(line)
                except (ValueError, UnicodeError):
                    continue
                event = item.get("payload") or {}
                if item.get("type") == "compacted":
                    return None
                if item.get("type") != "event_msg" or event.get("type") != "token_count":
                    continue
                info = event.get("info") or {}
                usage = info.get("last_token_usage") or {}
                result = counts(usage.get("total_tokens"), info.get("model_context_window"))
                if result is not None:
                    return result
    return None


def status_counts(agent, payload):
    window = payload.get("context_window") or {}
    current = window.get("current_usage")
    if not current:
        return None
    fields = ["input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"]
    if agent == "antigravity":
        fields.append("output_tokens")
    tokens = [current.get(field, 0) for field in fields]
    if any(type(value) is not int or value < 0 for value in tokens) or not any(tokens):
        return None
    return counts(sum(tokens), window.get("context_window_size"))


def publish(agent, raw):
    terminal = os.environ.get("HC_TERMINAL_ID", "")
    if not re.fullmatch(r"t[a-z0-9]+", terminal):
        return
    try:
        payload = json.loads(raw)
        usage = codex_counts(payload) if agent == "codex" else status_counts(agent, payload)
    except (AttributeError, OSError, TypeError, ValueError):
        usage = None
    hc = shutil.which("hc") or str(Path.home() / ".local/bin/hc")
    value = f"{agent}:{usage[0]}:{usage[1]}" if usage else ""
    try:
        subprocess.run(
            [hc, "label", terminal, f"{APP}={value}"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=2, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        pass


def write_atomic(path, data):
    path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            if path.exists():
                temporary.chmod(path.stat().st_mode & 0o777)
            stream.write(data)
            stream.flush()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def configure(agent, dry_run):
    directory, name = AGENTS[agent]
    home = Path.home()
    config_dir = Path(os.environ.get("CODEX_HOME") or home / directory) if agent == "codex" else home / directory
    target = config_dir / name
    settings = json.loads(target.read_text()) if target.exists() else {}
    helper = home / ".config/nook/pane-context.py"
    command = shlex.join([sys.executable, str(helper), agent])

    if agent == "codex":
        hooks = settings.setdefault("hooks", {})
        for event in ("SessionStart", "Stop", "PostCompact", "SessionEnd"):
            entries = hooks.setdefault(event, [])
            existing = next((hook for entry in entries for hook in entry["hooks"]
                             if hook.get("command") == command), None)
            timeout = 3 if event == "SessionEnd" else 5
            if existing is None:
                entries.append({"hooks": [{"type": "command", "command": command, "timeout": timeout}]})
            else:
                existing["timeout"] = timeout
    else:
        line = settings.setdefault("statusLine", {"type": "command"})
        original = line.get("command")
        if line.get("type") != "command":
            raise ValueError(f"{target} has a statusLine type this installer cannot wrap")
        if original and original != command and not original.startswith(command + " "):
            command += " " + shlex.quote(original)
        elif original:
            command = original
        elif agent == "antigravity":
            line.setdefault("stack_with_default", True)
        line["command"] = command

    if not dry_run:
        source = Path(__file__).resolve()
        if source != helper:
            write_atomic(helper, source.read_bytes())
        content = (json.dumps(settings, ensure_ascii=False, indent=2) + "\n").encode()
        if not target.exists() or json.loads(target.read_text()) != settings:
            write_atomic(target, content)
    print(f"{'Would configure' if dry_run else 'Configured'} {target}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("agent", choices=(*AGENTS, "all"))
    parser.add_argument("original", nargs="?")
    args = parser.parse_args()
    if args.install or args.dry_run:
        for agent in AGENTS if args.agent == "all" else (args.agent,):
            configure(agent, args.dry_run)
        return 0
    if args.agent == "all":
        parser.error("select one agent when publishing")
    raw = sys.stdin.buffer.read()
    publish(args.agent, raw)
    if args.original:
        return subprocess.run(args.original, shell=True, input=raw, check=False).returncode
    return 0


if __name__ == "__main__":
    sys.exit(main())
