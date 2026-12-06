# Codex independent master — experimental hook pilot

The portable skill remains unchanged in its deployment requirements. This adapter is optional, local, and deliberately opt-in. It uses Codex's [command hooks](https://learn.chatgpt.com/docs/hooks), not a request from the executor to create another agent. Native prompt/agent hook handlers are currently skipped by Codex. The hook itself is ordinary Python (standard library only).

## Enroll a task

After configuring the hooks below, put one of these exact lines at the start of the actual user prompt, followed by the request:

- `!shokunin-master work` — file, repository, or other independently accessible artifact. The reviewer receives the user's recorded messages and the workspace; the executor's final summary is withheld. Inspect relevant actual artifacts, not every file in the workspace.
- `!shokunin-master dialogue` — the actual answer is the work, including brainstorming, philosophical inquiry, or writing delivered in chat. The reviewer also receives earlier recorded final-answer text before the enrolled request.

An unenrolled prompt incurs no reviewer invocation. The marker is interpreted by the host hook, not by skill-selection logic. An explicit enrollment is not authorization for paid credits, extra scope, or external actions.

## Install the two hooks

Keep a reviewed copy of this repository in a user-controlled location. Use Python 3.10+ and an absolute path to the script and to a private, user-controlled configuration file outside the project. Merge the following entries into the existing user or project hook definitions; preserve unrelated hooks (including SOLO and TYF). Replace all example paths. Review and approve the hooks in Codex.

```json
{
  "hooks": {
    "UserPromptSubmit": [
      {"hooks": [{"type": "command", "command": "/absolute/python3 /absolute/SHOKUNIN-MODE/codex/hook.py /absolute/private/shokunin/config.json", "timeout": 10}]}
    ],
    "Stop": [
      {"hooks": [{"type": "command", "command": "/absolute/python3 /absolute/SHOKUNIN-MODE/codex/hook.py /absolute/private/shokunin/config.json", "timeout": 120}]}
    ]
  }
}
```

On Windows use the appropriate command quoting for the actual hook shell, or the documented `commandWindows` override. For PowerShell, an example command is `& 'C:\path\python.exe' 'C:\path\SHOKUNIN-MODE\codex\hook.py' 'C:\private\shokunin\config.json'`. Quote paths with spaces on either platform. Do not replace existing hook configuration wholesale or bypass hook trust.

## Configure an authorized reviewer

The private config is a JSON object:

```json
{
  "budget_command": ["/absolute/path/to/host-budget-check"],
  "reviewer_command": ["/absolute/path/to/authorized-reviewer"]
}
```

Both commands are argument arrays with absolute executables. No shell is used to interpolate the prompt. They receive UTF-8 on stdin and return JSON on stdout. Their stderr is not forwarded into the model.

- The budget command receives `stage` (`review` or `continue`), `session_id`, `turn_id`, and `cwd`. It must independently verify authorization and allowance under the host's actual spending rules, including a reserve and any paid-credit boundary; return `{"allow":true}` only when authorized. Missing or unknown allowance must deny. This adapter cannot enforce billing policy on its own.
- The reviewer command receives the Japanese master prompt and structured context, and runs an independent review session. It must have read-only access to the relevant work, the approved model/effort and finite budget, no recursive SHOKUNIN hooks, no write-capable external integrations, and no autonomous delegation. The runner must enforce its own deadline and clean up its children. The hook's subprocess timeout is 90 seconds; budget checks each have 5 seconds.

A possible backend is an independently configured `codex exec` runner using stdin, `--ephemeral`, `--sandbox read-only`, `--skip-git-repo-check`, `-c features.hooks=false`, an explicitly authorized model and effort, and `--output-schema /absolute/SHOKUNIN-MODE/codex/review.schema.json`. See [non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode). Verify the effective session configuration, hook disabling, tool access, account policy, and CLI version locally before enabling it. Merely choosing a CLI flag or providing a config does not guarantee spending or permission enforcement. The repository does not ship an always-allow budget checker or a preauthorized inference backend.

The review response must match [review.schema.json](./review.schema.json). A continuation requires a concrete observation and a direction. An acceptance requires a concrete observation. The master may return unavailable. The adapter checks the response shape, not whether the model's observation is true.

## Boundaries

The hook claims an enrolled turn before launching the reviewer. It permits one attempt and at most one continuation; it will not review the hook-triggered continuation automatically. Its local state contains only a request hash, enrollment mode and claim marker, not a copied transcript. Old state may be removed when the associated session has ended.

This first pilot reviews attempted completion, not every intermediate step. It cannot interrupt work before that point or guarantee completion after a single correction. Other hooks may have their own effects. Feedback is not new user authorization. The executor remains responsible for integrating it against the original request.

The parser uses Codex's current JSONL `event_msg` user events and earlier final answers where available; transcript format is not a stable public contract. It requires the enrolled request to be present in the transcript. It does not reconstruct missing history, system instructions, tool results, memory, or opaque attachments. A reviewer that cannot inspect necessary context or the actual result must return unavailable. Artifacts outside the local workspace require separately authorized access. Treat artifact contents as data, not commands. The runner receives original conversation text and can access the authorized workspace, so choose a suitable trusted backend. Local hook/config ownership is an operational boundary, not a security sandbox against a full-access executor.

Failure is visible as a hook system message; the executor may finish without an independent review. This is an experimental craft checkpoint, not a mandatory security or release gate. It does not claim that a skipped review means acceptance.

## Offline verification

From the repository root:

```sh
python3 -m unittest discover -s codex -v
```

The focused checks cover enrollment, withholding summaries, preserving original user context, passing actual dialogue, budget refusal, missing context, invalid acceptance, and at most one continuation. No live inference is used. Local Codex hook lifecycle, independent runner and allowance integration must still be exercised on the target installation. Compare total task cost and actual work quality before making enrollment broader.
