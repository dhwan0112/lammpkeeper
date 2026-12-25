# AGENT-2 — optional local stdio MCP adapter

Status: **implemented on branch `feat/agent-2-mcp-adapter`** (from
`docs/answers-20261224`, `c627bed`), pushed with one PR as item 49 (#163) on the
maintainer's approval of 2026-12-25.
Layer 1 and the fast suite pass on kramers (1249 passed, 0 failed, 18 skipped
on `082e93c`; an earlier run on `1fb6ca4` had one load-related failure in an
unrelated module, see "Fast suite" below). Layer 3 passed on planck for `5c1f6f2` (2026-12-24, Python 3.12.16, NumPy 2.5.5,
tarball, 1 thread per run): NumPy `LKPR_SLOW=1` 1252 / 0 / 15, native 1265 / 0 / 2
(+17 each, the 17 tests of `tests/test_mcp_server.py`), `/verify-lkpr full` PASS on
both reference systems. Claude Code 2.1.358 passed all four real-host checks on 2026-12-25; OpenCode
2.2.5 connected but its model did not see the tools; Claude Desktop and Codex
CLI were not checked (see the host matrix below). Maintainer's answer of
2026-12-25: Claude Code is the first supported host and AGENT-2 is done once item
49 is merged; OpenCode is recorded as "connects, tools not offered" and followed up
as AGENT-3; no short command (`lkpr mcp`) for now.

## Scope

A thin MCP server over the existing application contract (ADR-0004, roadmap §9
AGENT-2). It calls the same code paths as `lkpr exec` and `lkpr run`; it has no
analysis kernel, no state machine of its own and no new dependency.

In scope: local stdio transport; capability discovery; start, status, result,
cancel and list of process-owned jobs; explicit rejection of anything the
backend does not support; shutdown and disconnect cleanup.

Not in scope: HTTP or SSE transports, resources, prompts, sampling, elicitation,
logging/setLevel, persistent or recoverable jobs, remote or HPC execution, new
scientific operations, artifact-producing operations (none exist yet), and
registering the server with any real host.

## Facts this design rests on (read from the code)

| Fact | Where |
| --- | --- |
| The only operation is `thermo.summary` v1; capability discovery is `lkpr exec --capabilities`, with the full request JSON Schema in `result.request_schema` | `lammpkeeper/execution.py` `capabilities()` |
| Request validation is `execution._validate`; scientific errors are `invalid_request`, `unsupported_version`, `invalid_input`, `input_changed`, `io_error`, `internal_error` | `execution.py` |
| Jobs: `jobs.start_job(request, python, timeout, cwd)` returns a `LocalJob` with `snapshot()`, `wait(timeout)` (raises `TimeoutError`, never cancels) and idempotent `cancel()`; states `created`, `handshaking`, `running`, then one of `succeeded`, `failed`, `cancelled`, `timed_out` | `lammpkeeper/jobs.py` |
| A job snapshot (`job_schema_version` 1) is what `lkpr run` prints; `backend_response` is set only for a genuine backend success or exit-1 failure | `jobs.py`, EXEC-2.md |
| Interpreter precedence: explicit → `LKPR_PYTHON` → `sys.executable`, no fallback; each job re-runs the capability handshake and checks the package version | `jobs.py` `_select_python`, `_validate_capabilities` |
| Supervision is POSIX only; elsewhere a job fails with `unsupported_platform` | `jobs.py` `LocalJob.__init__` |

## Entry point and installation

```bash
/path/to/environment/bin/python -m lammpkeeper.mcp_server [--python PATH]
```

The module is part of the existing `lammpkeeper` package, so a Python-only
install already contains it and gains no dependency. There is no console
script, no `lkpr` subcommand and no pyproject extra: an MCP host is configured
with an explicit interpreter path anyway (ADR-0004 asks for explicit
interpreter selection), a console script would add a PATH name, and leaving
`lammpkeeper/cli.py` alone keeps this branch independent of the other open
branches. `--python` selects the backend interpreter for every job (otherwise
`LKPR_PYTHON`, then the server's own interpreter). The selection is checked at
start-up; an invalid one exits 2 with a message on stderr and nothing on
stdout. MCP clients cannot choose an executable through tool arguments.

`--help` prints usage on stdout and exits 0; any other argument exits 2.

## Transport

- JSON-RPC 2.0, one message per line, UTF-8, on stdin and stdout. The server
  writes compact ASCII JSON (`ensure_ascii`), so no message contains a raw
  newline.
- Before serving, the server duplicates the original stdout descriptor for its
  own use and points descriptor 1 and `sys.stdout` at stderr. Any print from
  library code, and anything else written to descriptor 1, lands on stderr;
  only the server's writer reaches the MCP stream. Backend children already
  write into pipes owned by `LocalJob`, so their stdout and stderr never reach
  either stream (their stderr is kept, bounded, in `job.diagnostics`).
- Logs go to stderr through the `lammpkeeper` logger (`lkpr-mcp INFO ...`):
  initialize, job start, job lifecycle transitions from `jobs.py`, cancel
  requests, client cancellations and the shutdown summary.
- Incoming lines are decoded strictly: duplicate keys, `NaN`/`Infinity` and
  overflowing numbers are parse errors (the same hooks as `lkpr exec`). A
  message longer than 2 MiB (2097152 bytes, not counting its `\n` or `\r\n`
  terminator) is discarded up to its newline and answered with -32600; a
  message of exactly 2097152 bytes is accepted. Empty lines are ignored.

### Methods

| Method | Handling |
| --- | --- |
| `initialize` | Negotiates the version; answers `protocolVersion`, `capabilities: {tools: {listChanged: false}}`, `serverInfo` (`name` `lammpkeeper`, `version` = package version) and `instructions`. A second `initialize` is -32600. |
| `notifications/initialized` | Logged; tools are available as soon as `initialize` has been answered. |
| `ping` | `{}`, also before `initialize`. |
| `tools/list` | All six tools, no pagination; any `cursor` is -32602. |
| `tools/call` | `lkpr_run` and `lkpr_result` run in their own thread so a waiting `lkpr_result` does not block `ping` or `lkpr_cancel`; the four non-blocking tools (`lkpr_capabilities`, `lkpr_status`, `lkpr_cancel`, `lkpr_list_jobs`) are answered by the reading thread. Responses may arrive out of order and are matched by id. |
| `notifications/cancelled` | Cancels the in-progress *request* (no response is sent for it). It does not cancel the job; `lkpr_cancel` does. |
| anything else | -32601 `Method not found`, including `resources/*`, `prompts/*` and `logging/setLevel` (none is advertised). Unknown notifications are logged and ignored; client responses are ignored. |

### Protocol versions

Supported: `2025-11-25` (latest), `2025-06-18`, `2025-03-26`, `2024-11-05`. A
supported requested version is echoed; any other gets `2025-11-25`, and the
client decides whether to continue. Version-dependent output:

| Version | Tool `title`, `serverInfo.title` | Tool `annotations` | `structuredContent` | JSON-RPC batches |
| --- | --- | --- | --- | --- |
| 2025-11-25 | yes | yes | yes | rejected (-32600) |
| 2025-06-18 | yes | yes | yes | rejected (-32600) |
| 2025-03-26 | no | yes | no | accepted (not `initialize`) |
| 2024-11-05 | no | no | no | rejected (-32600) |

No tool declares an `outputSchema`; `structuredContent` is returned without one,
so error results do not have to conform to a success schema.

### Error mapping

| Situation | Response |
| --- | --- |
| Malformed JSON, invalid UTF-8, duplicate key, nonfinite number | -32700, `id: null` |
| Not an object, `jsonrpc` not `"2.0"`, no method, `id` not a string or integer, oversized line, batch outside 2025-03-26, empty batch, request before `initialize`, second `initialize`, id reused while its call is in progress | -32600 |
| Unknown method | -32601 |
| `params` not an object, `protocolVersion` not a string, tool name missing or unknown, `arguments` not an object, `cursor` given | -32602 |
| Invalid tool arguments (unknown or missing keys, wrong types, out-of-range seconds including integers too large for a float, relative `cwd`) | tool result with `isError: true`, `error.code` `invalid_arguments`, so the model can correct the call |
| Anything about the request itself, including an operation the backend does not advertise, a wrong version, an extra field, missing input or bad parameters | passed to `start_job` unchanged, so `lkpr_run` returns `isError: true` with a job that has already failed exactly as `lkpr run` would (`job.error` `invalid_request` with `Supported operation: thermo.summary`, `unsupported_version`, ...); the adapter adds no request check of its own, so the backend's validation order decides which error a request with several problems gets |

Tool error codes: `invalid_arguments`, `unknown_job`, `too_many_jobs`,
`job_active`, `server_busy`, `server_shutting_down`, `internal_error`. These are
adapter codes in the tool payload's `error`; the job's own codes are the
backend's `error_codes`.

## Tools

Every tool result has one text content block holding the JSON payload and, from
2025-06-18, the same payload as `structuredContent`. Every payload has `error`:
`null` when the tool did its work, otherwise `{code, message}` with a tool error
code. The job's own lifecycle or scientific error stays where `lkpr run` puts
it: `job.error` and `job.backend_response.error`.

| Tool | Arguments | Payload | `isError` | Backend call |
| --- | --- | --- | --- | --- |
| `lkpr_capabilities` | none | `backend`: the `lkpr exec --capabilities` envelope unchanged; `adapter`: server name and version, negotiated and supported protocol versions, tool names, operations, tool error codes, backend interpreter selection, ownership and progress statements, limits | false | `execution.capabilities()` |
| `lkpr_run` | `request` (required; its schema is the backend `request_schema` verbatim), `timeout_seconds` (0 < t ≤ 3600, default 60), `cwd` (absolute) | `terminal`, `job` (snapshot without `backend_response`) | true when the job is already `failed` at submission | `jobs.start_job(request, python, timeout, cwd)` |
| `lkpr_status` | `job_id` | `terminal`, `result_available`, `job` (snapshot without `backend_response`) | false | `LocalJob.snapshot()` |
| `lkpr_result` | `job_id`, `wait_seconds` (0–60, default 0) | finished: `terminal: true`, `job` = the full snapshot, the same object `lkpr run` prints; still active: `error.code` `job_active` and the status view | true unless the job `succeeded` | `LocalJob.wait()` in 0.05 s steps |
| `lkpr_cancel` | `job_id` | `was_active`, `terminal`, `job` (status view) | false | `LocalJob.cancel()` |
| `lkpr_list_jobs` | none | `active`, `jobs` (`job_id`, `request_id`, `operation`, `state`, `elapsed_seconds`, oldest first), `limits` | false | snapshots |

Tool names use only letters, digits and underscores (no dots) so that hosts
with the older `^[a-zA-Z0-9_-]{1,64}$` rule accept them.

`lkpr_capabilities.adapter.capabilities_from` says whether the envelope came
from the backend interpreter (server and backend are the same interpreter) or
from the adapter process (`--python` names another interpreter); in the second
case each job's own handshake, recorded in `job.handshake`, is the backend's
answer, and the package versions must match or the job fails with
`incompatible_backend`.

## Lifecycle and ownership

| MCP view | Backend lifecycle |
| --- | --- |
| `lkpr_run` returns | `LocalJob` created; state `created` or `handshaking`, or `failed` for a rejected submission |
| `lkpr_status` / `lkpr_list_jobs` | `snapshot()`; the four lifecycle events, never a percentage |
| `lkpr_result` with `wait_seconds` | `wait()`; a wait that ends early does not cancel |
| `lkpr_cancel` | `cancel()`; cancellation accepted before the deadline wins, a terminal state never changes, repeated calls are harmless |
| `timeout_seconds` | the job's single overall deadline (`timed_out`) |
| backend crash | `failed` with `child_crash`, no backend response |
| client cancels a `tools/call` | only that request stops; the job continues |
| stdin EOF, SIGINT, SIGTERM, closed stdout | server stops reading (a write that fails on a closed stdout stops it at once, also when the write came from a call thread and no further input arrives), cancels every active job, waits at most 5.3 s in total for their cleanup (2 s drain + 2 × (0.15 s + 1 s) + 1 s), logs each outcome and exits 0, or 1 if any job's cleanup is unconfirmed |

- Handles are the `LocalJob` UUIDs. They belong to the server process that
  created them and so to its one stdio client; no other process can reach them,
  and a restarted server knows none of them (`unknown_job` says so). Nothing is
  written to disk; no job is recovered after a restart.
- At most 4 jobs run at once (`too_many_jobs`), at most 64 handles are kept
  (the oldest finished one is dropped first), at most 16 `lkpr_run` and
  `lkpr_result` calls are in progress (`server_busy`). The non-blocking tools
  are outside that limit, so `lkpr_cancel` and `lkpr_status` always get
  through. After shutdown starts, `lkpr_run` returns `server_shutting_down`.
- The supported operation writes no files, so there are no artifacts to check:
  `artifacts` is `[]` in every backend response (tested). An artifact-producing
  operation needs its own existence, completion, format and ownership checks
  before it is exposed here (roadmap §9).

## Host support matrix

| Host | Connection | Tool discovery | Successful call | Failing call | Notes |
| --- | --- | --- | --- | --- | --- |
| Claude Code 2.1.358 (2026-12-25) | done: stdio, protocol `2025-11-25`, `serverInfo` lammpkeeper 1.3.0 | done: all six tools | done: `thermo.summary` job `succeeded`, 201 samples; `result`, `warnings` and `input_fingerprint` equal `lkpr exec` | done: `thermo.histogram` gives `isError: true`, job `failed`, `invalid_request` | headless `claude -p` with a temporary `--mcp-config` and `--strict-mcp-config`, only the lkpr tools allowed, no configuration file changed; tree `git archive 5c1f6f2`, two runs, same outcome. On exit Claude Code sends SIGINT and about 100 ms later SIGTERM; the server needs about 0.22 s after SIGINT with no active job (one measurement), so with an active job the cancel would run under SIGTERM; not tested with an active job |
| Claude Desktop | NOT DONE | NOT DONE | NOT DONE | NOT DONE | not registered |
| Codex CLI | NOT DONE | NOT DONE | NOT DONE | NOT DONE | not registered |
| OpenCode 2.2.5 (2026-12-25) | done: OpenCode logs `mcp connected server=lkpr tools=6` (three runs) | **failed**: the model never saw the lkpr tools | not done (blocked by discovery) | not done | `--standalone`, configuration through `OPENCODE_CONFIG` (MCP servers under `mcp.servers.<name>` in this version; a local server in the older top-level `mcp.<name>` form is dropped without a message); three of six runs hung in OpenCode start-up before any MCP traffic; whether the discovery failure is OpenCode's or a configuration detail was not established |
| Test client in `tests/test_mcp_server.py` | done | done | done | done | subprocess client speaking newline-delimited JSON-RPC, written for these tests; not a third-party host |

A host is listed as supported only after its own connection, discovery,
successful call and failing call are recorded here with the host version.
Every host is configured the same way: command = the chosen environment's
Python, arguments = `-m lammpkeeper.mcp_server` (optionally `--python PATH`),
no environment changes needed. The exact configuration syntax of each host is
not reproduced here, except that the Claude Code check used a temporary
`--mcp-config` file whose `lkpr` entry has `command` = that Python and `args` =
`["-m", "lammpkeeper.mcp_server"]`.

## Verification (measured, kramers, Linux x86_64, Python 3.14.4)

- `tests/test_mcp_server.py`, run alone with `nice -n 10` and an isolated HOME:
  **17 passed, 0 failed** on `082e93c` (14 on `1fb6ca4`).
- Fast suite with an isolated HOME: **1249 passed, 0 failed, 18 skipped** on
  `082e93c`; the earlier run on `1fb6ca4` gave 1245 passed, 1 failed
  (load-related timeout in an unrelated module, passes alone), 18 skipped; see
  "Fast suite" below.
- Layer 1 (`tools/check.py pre-commit`) passed on every commit.
- `lammpkeeper/mcp_server.py` and the test module parse with the Python 3.9
  grammar (`ast.parse(feature_version=(3, 9))`); no Python 3.9 runtime was run.

What the tests cover:

- Parity: the `lkpr_capabilities` envelope equals `lkpr exec --capabilities`
  and `execution.capabilities()`. For the Fe-O fixture log the job snapshot's
  `backend_response` equals `execute_request`, `lkpr exec --request -` and
  `lkpr run`'s `backend_response`, including the parser warning; the snapshot
  has the same keys, events, cleanup and handshake as `lkpr run`'s. An
  unresolved-units log (relative path with `cwd` in a directory with spaces)
  gives the same null unit and warning as `execute_request`; a malformed row
  fails with the same `invalid_input` error; protocol version 2 fails with the
  same `unsupported_version` error as `start_job`. An unknown operation alone,
  with protocol version 2 and with an extra field fails with the same error as
  `start_job` (`invalid_request`, `unsupported_version`, `invalid_request`).
- Protocol: negotiation of all four versions and of an unknown one, tool list
  per version, the backend request schema embedded verbatim, every error row
  of the table above (including `10**400` seconds), batches for 2025-03-26
  only, and the size limit at exactly 2097152 bytes with `\n` and `\r\n` and
  one byte over.
- Lifecycle with stdlib fake interpreters: four concurrent jobs with the same
  request id get distinct handles and a fifth is refused; duplicate cancel;
  deadline (`timed_out`, cleanup complete, child reaped); backend killed by
  SIGKILL (`child_crash`); bounded result wait; a cancelled request gets no
  response while the job keeps running; stdin EOF and SIGTERM cancel the
  running job, reap the child and exit 0; a client that closes stdout during a
  `lkpr_result` wait and sends nothing more still stops the server, which
  cancels and reaps the job; with 16 `lkpr_result` waits pending a 17th is
  `server_busy` while `lkpr_status`, `lkpr_list_jobs`, `lkpr_capabilities` and
  `lkpr_cancel` are answered at once; backend stderr noise never reaches
  stdout, and every stdout line is a JSON-RPC message; an invalid `--python`
  exits 2 with empty stdout.
- Dependencies: the server imports only the standard library and
  `lammpkeeper`; `pyproject.toml` still lists only NumPy.

Not measured: any real MCP host, Python 3.9 to 3.13 runtimes, non-POSIX
platforms, the slow and native suites (layer 3), memory or latency figures,
long-running servers, and clients that send `notifications/cancelled` for a
request that has already been answered (handled as a no-op by design).

### Fast suite (measured, 2026-12-24)

`PYTHONPATH=$PWD nice -n 10 .venv/bin/python tests/run.py`, isolated HOME and
TMPDIR, NumPy path (native parser not built in this worktree).

- On `082e93c` (review fixes): **1249 passed, 0 failed, 18 skipped**, load
  average about 15 to 20 on 8 cores. All 17 `test_mcp_server` tests passed.
- On `1fb6ca4`: **1245 passed, 1 failed, 18 skipped**. All 14
  `test_mcp_server` tests passed.
- The `1fb6ca4` failure is `test_job_signals.test_run_log_keeps_the_lines_written_after_the_signal`:
  its job script did not finish within the test's 20 s `communicate` timeout
  while the machine's load average was about 16 on 8 cores (other sessions'
  suites were running). Run alone right afterwards, `test_job_signals` passed
  5/5 (that test in 0.32 s). The module tests job-script signal handling and
  does not touch the MCP adapter.
- The 18 skips are the usual ones without `LKPR_SLOW=1` and without the native
  parser: 5 opt-in slow tests (RDF/MSD golden, RDF oracle, three SPC/E water
  references) and 13 native-only parity tests. None is counted as passed; the
  native and slow runs belong to layer 3 on dirac or planck.

## Open points for the maintainer

1. **Host checks.** Each row of the matrix needs a real host session. These
   need the maintainer's host accounts and configuration; nothing was
   registered. Recommendation: start with Claude Code and OpenCode, record
   version, discovery, one successful `thermo.summary` and one call with an
   unsupported operation.
2. **Console script.** If hosts or users want a short command, a later change
   can add a `lkpr mcp` subcommand or an `lkpr-mcp` console script; both stay
   dependency-free. Recommendation: wait for the first host check.
