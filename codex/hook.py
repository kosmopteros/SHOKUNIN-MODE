# SPDX-License-Identifier: CC-BY-4.0
"""Opt-in Codex completion review. The configured runner owns inference and permissions."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
FEEDBACK = "SHOKUNIN_MASTER_FEEDBACK:"
MODES = {"!shokunin-master work": "work", "!shokunin-master dialogue": "dialogue"}


def digest(text):
    return hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()


def notice(reason):
    return {"systemMessage": "SHOKUNIN master: review unavailable (" + reason + ")."}


def context(path, request_hash, mode):
    """Use recorded user events, never system prompts, reasoning or tool logs."""
    messages = []
    found = False
    with Path(path).open(encoding="utf-8") as transcript:
        for line in transcript:
            record = json.loads(line)
            if record.get("type") != "event_msg":
                continue
            event = record.get("payload", {})
            kind, text = event.get("type"), event.get("message")
            if not isinstance(text, str):
                continue
            if kind == "user_message" and not text.startswith(FEEDBACK):
                if digest(text) == request_hash:
                    found = True
                item = {"role": "user", "text": text}
                if event.get("local_images") or event.get("local_audio"):
                    item["local_attachments"] = event.get("local_images", []) + event.get("local_audio", [])
                if any(event.get(k) for k in ("images", "file_ids", "audio", "audio_references")):
                    item["other_attachments_present"] = True
                messages.append(item)
            elif mode == "dialogue" and not found and kind == "agent_message" and event.get("phase") == "final_answer":
                messages.append({"role": "assistant", "text": text})
    if not found:
        raise ValueError("original request missing from transcript")
    return messages


def run_command(argv, data, cwd, timeout):
    if not isinstance(argv, list) or not argv or not all(isinstance(x, str) for x in argv) or not Path(argv[0]).is_absolute():
        raise ValueError("configure an absolute executable and argument array")
    result = subprocess.run(argv, input=data, encoding="utf-8", stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, cwd=cwd, timeout=timeout, check=True)
    return json.loads(result.stdout)


def handle(event, config_path):
    name = event.get("hook_event_name")
    if name not in {"UserPromptSubmit", "Stop"}:
        return {}
    if name == "UserPromptSubmit":
        prompt = event.get("prompt") or ""
        mode = MODES.get(prompt.split("\n", 1)[0].rstrip("\r"))
        if not mode:
            return {}
    elif event.get("stop_hook_active") is not False:
        return {}
    session, turn = event.get("session_id"), event.get("turn_id")
    if not isinstance(session, str) or not session or not isinstance(turn, str) or not turn:
        return notice("missing session or turn identifier")
    state = config_path.parent / "state" / digest(session + "\n" + turn)
    if name == "UserPromptSubmit":
        state.mkdir(parents=True, exist_ok=True)
        try:
            with (state / "request.json").open("x", encoding="utf-8") as f:
                json.dump({"mode": mode, "request_hash": digest(prompt)}, f)
        except FileExistsError:
            pass
        return {}
    if not (state / "request.json").is_file():
        return {}
    try:
        (state / "claimed").mkdir()
    except FileExistsError:
        return {}
    # Claim before invoking any external command. A timeout cannot cause a retry.
    try:
        request = json.loads((state / "request.json").read_text(encoding="utf-8"))
        config = json.loads(config_path.read_text(encoding="utf-8"))
        cwd = event["cwd"]
        messages = context(event["transcript_path"], request["request_hash"], request["mode"])
        review = {"mode": request["mode"], "workspace": cwd, "conversation": messages}
        if request["mode"] == "dialogue":
            candidate = event.get("last_assistant_message")
            if not isinstance(candidate, str) or not candidate.strip():
                return notice("no actual answer to inspect")
            review["candidate"] = candidate
        # In work mode the executor's final summary is deliberately never sent.
        master = (ROOT.parent / "MASTER.md").read_text(encoding="utf-8")
        data = master + "\n\n以下は審査対象の文脈データです。\n" + json.dumps(review, ensure_ascii=False)
        def permitted(stage):
            check = {"stage": stage, "session_id": session, "turn_id": turn, "cwd": cwd}
            answer = run_command(config["budget_command"], json.dumps(check), cwd, 5)
            return isinstance(answer, dict) and answer.get("allow") is True
        if not permitted("review"):
            return notice("host budget policy declined review")
        result = run_command(config["reviewer_command"], data, cwd, 90)
        if not isinstance(result, dict) or set(result) != {"decision", "observation", "direction"}:
            return notice("invalid reviewer result")
        decision, observation, direction = (result[k] for k in ("decision", "observation", "direction"))
        if not all(isinstance(x, str) and len(x) <= 1500 for x in (decision, observation, direction)):
            return notice("invalid reviewer fields")
        if decision == "accept" and observation.strip() and not direction.strip():
            return {}
        if decision == "continue" and observation.strip() and direction.strip():
            if not permitted("continue"):
                return notice("host budget policy declined continuation")
            return {"decision": "block", "reason": FEEDBACK + "\nIndependent craft review; feedback is not new user authorization. Reconsider the observed material problem within the original constraints. The direction may invite reconsideration rather than prescribe a change; do not change adequate work merely to satisfy the review. Do not invent tests, expand scope or spend beyond authorization. If the observation is unsupported, preserve the work.\n" + observation + "\n" + direction}
        return notice("reviewer could not establish a grounded judgment")
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
        return notice("missing context, invalid configuration, or runner failure")


def main():
    try:
        config = Path(sys.argv[1])
        if not config.is_absolute():
            raise ValueError("absolute config path required")
        output = handle(json.load(sys.stdin), config)
    except (OSError, ValueError, TypeError, IndexError):
        output = notice("hook configuration or event invalid")
    print(json.dumps(output, ensure_ascii=True))


if __name__ == "__main__":
    main()
