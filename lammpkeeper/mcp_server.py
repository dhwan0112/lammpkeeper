import json
import logging
import math
import os
import signal
import sys
import threading
import time
from collections import OrderedDict

from lammpkeeper import VERSION
from lammpkeeper import execution
from lammpkeeper import jobs


LOGGER = logging.getLogger('lammpkeeper.mcp_server')
LOGGER.addHandler(logging.NullHandler())

SERVER_NAME = 'lammpkeeper'
PROTOCOL_VERSIONS = ('2025-11-25', '2025-06-18', '2025-03-26', '2024-11-05')
LATEST_PROTOCOL = PROTOCOL_VERSIONS[0]
BATCH_PROTOCOLS = frozenset(('2025-03-26',))
ANNOTATED_PROTOCOLS = frozenset(('2025-11-25', '2025-06-18', '2025-03-26'))
STRUCTURED_PROTOCOLS = frozenset(('2025-11-25', '2025-06-18'))

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603

MAX_MESSAGE_BYTES = 2 * 1024 * 1024
MAX_ACTIVE_JOBS = 4
MAX_RETAINED_JOBS = 64
MAX_INFLIGHT_CALLS = 16
INLINE_TOOLS = frozenset(
    ('lkpr_capabilities', 'lkpr_status', 'lkpr_cancel', 'lkpr_list_jobs')
)
MAX_JOB_ID = 64
DEFAULT_TIMEOUT_SECONDS = 60.0
MAX_TIMEOUT_SECONDS = 3600.0
MAX_WAIT_SECONDS = 60.0
WAIT_POLL = 0.05
SHUTDOWN_WAIT = jobs.DRAIN_WAIT + 2 * (jobs.TERMINATE_GRACE + jobs.KILL_WAIT) + 1.0
FAILED_STATES = frozenset(('failed', 'cancelled', 'timed_out'))

TOOL_ERROR_CODES = (
    'invalid_arguments',
    'unknown_job',
    'too_many_jobs',
    'job_active',
    'server_busy',
    'server_shutting_down',
    'internal_error',
)


class _ToolError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = str(message)[: execution.MAX_DIAGNOSTIC]
        super().__init__(self.message)


class _Stop(Exception):
    pass


def _dumps(value):
    return json.dumps(
        value, allow_nan=False, ensure_ascii=True, separators=(',', ':')
    ).encode('ascii')


def _loads(raw):
    return json.loads(
        raw.decode('utf-8'),
        object_pairs_hook=execution._pairs,
        parse_constant=execution._constant,
        parse_float=execution._float,
    )


def _body(line):
    if line.endswith(b'\n'):
        line = line[:-1]
    if line.endswith(b'\r'):
        line = line[:-1]
    return line


def _valid_id(value):
    return isinstance(value, str) or type(value) is int


def _id_key(value):
    return (type(value).__name__, value)


def _short(value, limit=128):
    text = value if isinstance(value, str) else repr(value)
    return text if len(text) <= limit else text[:limit] + '...'


def _check_arguments(arguments, allowed, required=()):
    unknown = sorted(set(arguments) - set(allowed))
    if unknown:
        raise _ToolError(
            'invalid_arguments',
            'Unknown arguments: '
            + ', '.join(_short(name) for name in unknown)
            + '; allowed: '
            + (', '.join(sorted(allowed)) or 'none'),
        )
    missing = [name for name in required if name not in arguments]
    if missing:
        raise _ToolError(
            'invalid_arguments', 'Missing required arguments: ' + ', '.join(missing)
        )


def _seconds(arguments, name, default, maximum, allow_zero):
    if name not in arguments:
        return default
    value = arguments[name]
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or (isinstance(value, float) and not math.isfinite(value))
        or value < 0
        or (value == 0 and not allow_zero)
        or value > maximum
    ):
        bound = '0 <=' if allow_zero else '0 <'
        raise _ToolError(
            'invalid_arguments',
            f'{name} must be a number with {bound} {name} <= {maximum:g} (not bool)',
        )
    return float(value)


def _job_id(arguments):
    value = arguments['job_id']
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_JOB_ID:
        raise _ToolError(
            'invalid_arguments',
            f'job_id must be a nonblank string of at most {MAX_JOB_ID} characters',
        )
    return value


def _cwd(arguments):
    if 'cwd' not in arguments:
        return None
    value = arguments['cwd']
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > execution.MAX_PATH
        or '\x00' in value
        or not os.path.isabs(value)
    ):
        raise _ToolError(
            'invalid_arguments',
            f'cwd must be an absolute path string of at most {execution.MAX_PATH} characters without NUL',
        )
    return value


def _status_view(snapshot):
    view = dict(snapshot)
    view.pop('backend_response', None)
    return view


def _job_id_schema():
    return {
        'type': 'string',
        'minLength': 1,
        'maxLength': MAX_JOB_ID,
        'description': 'job_id returned by lkpr_run in this server process',
    }


def _tool_definitions():
    request_schema = execution.capabilities()['result']['request_schema']
    return [
        {
            'name': 'lkpr_capabilities',
            'title': 'LammpKeeper capabilities',
            'description': (
                'Report the backend capability envelope (identical to '
                '`lkpr exec --capabilities`), the supported operations, request '
                'schema, units policy, error codes and this adapter\'s job limits. '
                'Call this first.'
            ),
            'inputSchema': {
                'type': 'object',
                'properties': {},
                'additionalProperties': False,
            },
            'annotations': {
                'readOnlyHint': True,
                'destructiveHint': False,
                'idempotentHint': True,
                'openWorldHint': False,
            },
        },
        {
            'name': 'lkpr_run',
            'title': 'Start a LammpKeeper job',
            'description': (
                'Start one local job for a complete EXEC-1 request (the same JSON '
                'that `lkpr run --request` takes) and return its job_id and state '
                'without waiting. A request the backend rejects, including an '
                'operation it does not advertise, returns a job that has already '
                'failed with the same error as `lkpr run`. The job belongs to this '
                'server process: it is cancelled when the server exits and its '
                'job_id is not valid after a restart. Relative input paths resolve '
                'against cwd, or the server working directory when cwd is omitted.'
            ),
            'inputSchema': {
                'type': 'object',
                'properties': {
                    'request': request_schema,
                    'timeout_seconds': {
                        'type': 'number',
                        'exclusiveMinimum': 0,
                        'maximum': MAX_TIMEOUT_SECONDS,
                        'default': DEFAULT_TIMEOUT_SECONDS,
                        'description': 'overall job deadline, covering backend handshake and execution',
                    },
                    'cwd': {
                        'type': 'string',
                        'minLength': 1,
                        'maxLength': execution.MAX_PATH,
                        'description': 'absolute working directory of the backend process',
                    },
                },
                'required': ['request'],
                'additionalProperties': False,
            },
            'annotations': {
                'readOnlyHint': False,
                'destructiveHint': False,
                'idempotentHint': False,
                'openWorldHint': False,
            },
        },
        {
            'name': 'lkpr_status',
            'title': 'LammpKeeper job status',
            'description': (
                'Return the lifecycle snapshot of a job owned by this server '
                '(state, events, cleanup, error) without the backend response. '
                'Never waits.'
            ),
            'inputSchema': {
                'type': 'object',
                'properties': {'job_id': _job_id_schema()},
                'required': ['job_id'],
                'additionalProperties': False,
            },
            'annotations': {
                'readOnlyHint': True,
                'destructiveHint': False,
                'idempotentHint': True,
                'openWorldHint': False,
            },
        },
        {
            'name': 'lkpr_result',
            'title': 'LammpKeeper job result',
            'description': (
                'Return the full job snapshot (the same object `lkpr run` prints), '
                'including the validated backend response, once the job has '
                'finished. wait_seconds waits up to that long for the job; waiting '
                'never cancels it. A job still active after the wait is reported '
                'as job_active. The result is an error unless the job succeeded.'
            ),
            'inputSchema': {
                'type': 'object',
                'properties': {
                    'job_id': _job_id_schema(),
                    'wait_seconds': {
                        'type': 'number',
                        'minimum': 0,
                        'maximum': MAX_WAIT_SECONDS,
                        'default': 0,
                    },
                },
                'required': ['job_id'],
                'additionalProperties': False,
            },
            'annotations': {
                'readOnlyHint': True,
                'destructiveHint': False,
                'idempotentHint': True,
                'openWorldHint': False,
            },
        },
        {
            'name': 'lkpr_cancel',
            'title': 'Cancel a LammpKeeper job',
            'description': (
                'Request cancellation of a job owned by this server and return its '
                'current snapshot without waiting. Repeated calls are harmless; a '
                'finished job keeps its final state. Use lkpr_result with '
                'wait_seconds to observe the cancelled state and cleanup status.'
            ),
            'inputSchema': {
                'type': 'object',
                'properties': {'job_id': _job_id_schema()},
                'required': ['job_id'],
                'additionalProperties': False,
            },
            'annotations': {
                'readOnlyHint': False,
                'destructiveHint': True,
                'idempotentHint': True,
                'openWorldHint': False,
            },
        },
        {
            'name': 'lkpr_list_jobs',
            'title': 'List LammpKeeper jobs',
            'description': (
                'List the jobs this server process owns (active and retained '
                'finished jobs), oldest first.'
            ),
            'inputSchema': {
                'type': 'object',
                'properties': {},
                'additionalProperties': False,
            },
            'annotations': {
                'readOnlyHint': True,
                'destructiveHint': False,
                'idempotentHint': True,
                'openWorldHint': False,
            },
        },
    ]


TOOL_NAMES = tuple(tool['name'] for tool in _tool_definitions())


class Server:
    def __init__(self, stdin, stdout, python=None):
        self._in = stdin
        self._out = stdout
        self._python = python
        self._interpreter = jobs._select_python(python, os.getcwd(), dict(os.environ))
        self._write_lock = threading.Lock()
        self._lock = threading.RLock()
        self._jobs = OrderedDict()
        self._inflight = {}
        self._threads = []
        self._protocol = None
        self._closing = threading.Event()
        self._disconnected = False
        self._reading = False
        self._stop_reason = None

    def on_signal(self, signum, frame):
        name = signal.Signals(signum).name
        if self._stop_reason is None:
            self._stop_reason = name
        if self._reading:
            raise _Stop(name)

    def serve(self):
        reason = 'stdin EOF'
        try:
            while self._stop_reason is None:
                self._reading = True
                try:
                    if self._stop_reason is not None:
                        break
                    line = self._in.readline(MAX_MESSAGE_BYTES + 2)
                finally:
                    self._reading = False
                if not line:
                    break
                body = _body(line)
                if len(body) > MAX_MESSAGE_BYTES:
                    if not line.endswith(b'\n'):
                        self._discard_line()
                    self._send(
                        self._error(
                            None,
                            INVALID_REQUEST,
                            f'Message exceeds {MAX_MESSAGE_BYTES} bytes',
                        )
                    )
                    continue
                self._receive(body)
        except _Stop as exc:
            reason = exc.args[0]
        except KeyboardInterrupt:
            reason = 'SIGINT'
        if self._stop_reason is not None:
            reason = self._stop_reason
        return self._shutdown(reason)

    def _discard_line(self):
        while True:
            self._reading = True
            try:
                chunk = self._in.readline(65536)
            finally:
                self._reading = False
            if not chunk or chunk.endswith(b'\n'):
                return

    def _send(self, message):
        if message is None:
            return
        data = _dumps(message) + b'\n'
        failure = None
        with self._write_lock:
            if self._disconnected:
                return
            try:
                self._out.write(data)
                self._out.flush()
            except (OSError, ValueError) as exc:
                self._disconnected = True
                failure = exc
        if failure is not None:
            LOGGER.warning('Client output closed: %s', failure)
            self._wake('stdout closed')

    def _wake(self, reason):
        main = threading.main_thread()
        with self._lock:
            if self._stop_reason is None:
                self._stop_reason = reason
            if (
                self._closing.is_set()
                or threading.current_thread() is main
                or not hasattr(signal, 'pthread_kill')
                or signal.getsignal(signal.SIGTERM) != self.on_signal
            ):
                return
            signal.pthread_kill(main.ident, signal.SIGTERM)

    def _result(self, ident, result):
        return {'jsonrpc': '2.0', 'id': ident, 'result': result}

    def _error(self, ident, code, message):
        return {
            'jsonrpc': '2.0',
            'id': ident,
            'error': {
                'code': code,
                'message': str(message)[: execution.MAX_DIAGNOSTIC],
            },
        }

    def _receive(self, raw):
        if not raw.strip():
            return
        try:
            message = _loads(raw)
        except (ValueError, UnicodeError, RecursionError) as exc:
            self._send(self._error(None, PARSE_ERROR, f'Parse error: {exc}'))
            return
        if isinstance(message, list):
            self._receive_batch(message)
            return
        self._send(self._handle(message, inline=False))

    def _receive_batch(self, messages):
        with self._lock:
            protocol = self._protocol
        if protocol not in BATCH_PROTOCOLS:
            self._send(
                self._error(
                    None,
                    INVALID_REQUEST,
                    'JSON-RPC batches are supported only for protocol version 2025-03-26; negotiated: '
                    + str(protocol),
                )
            )
            return
        if not messages:
            self._send(self._error(None, INVALID_REQUEST, 'Empty JSON-RPC batch'))
            return
        self._spawn(self._run_batch, messages, 'lkpr-mcp-batch')

    def _run_batch(self, messages):
        responses = []
        for message in messages:
            if isinstance(message, dict) and message.get('method') == 'initialize':
                ident = message.get('id')
                responses.append(
                    self._error(
                        ident if _valid_id(ident) else None,
                        INVALID_REQUEST,
                        'initialize must not be part of a JSON-RPC batch',
                    )
                )
                continue
            response = self._handle(message, inline=True)
            if response is not None:
                responses.append(response)
        if responses:
            self._send(responses)

    def _spawn(self, target, *args):
        name = args[-1]
        thread = threading.Thread(target=target, args=args[:-1], name=name, daemon=True)
        with self._lock:
            self._threads = [item for item in self._threads if item.is_alive()]
            self._threads.append(thread)
        thread.start()

    def _handle(self, message, inline):
        if not isinstance(message, dict):
            return self._error(None, INVALID_REQUEST, 'Message must be a JSON object')
        has_id = 'id' in message
        ident = message.get('id')
        echo = ident if has_id and _valid_id(ident) else None
        if message.get('jsonrpc') != '2.0':
            return self._error(echo, INVALID_REQUEST, 'jsonrpc must be "2.0"')
        if 'method' not in message:
            if has_id and ('result' in message or 'error' in message):
                LOGGER.info('Ignoring client response to id %s', _short(ident))
                return None
            return self._error(echo, INVALID_REQUEST, 'Message has no method')
        method = message['method']
        if not isinstance(method, str):
            return self._error(echo, INVALID_REQUEST, 'method must be a string')
        params = message.get('params', {})
        if not has_id:
            self._notification(method, params)
            return None
        if not _valid_id(ident):
            return self._error(
                None, INVALID_REQUEST, 'id must be a string or an integer'
            )
        if not isinstance(params, dict):
            return self._error(ident, INVALID_PARAMS, 'params must be an object')
        if method == 'ping':
            return self._result(ident, {})
        if method == 'initialize':
            return self._initialize(ident, params)
        with self._lock:
            initialized = self._protocol is not None
        if not initialized:
            return self._error(
                ident, INVALID_REQUEST, 'Server not initialized: send initialize first'
            )
        if method == 'tools/list':
            if 'cursor' in params:
                return self._error(ident, INVALID_PARAMS, 'Invalid cursor')
            return self._result(ident, {'tools': self._tools()})
        if method == 'tools/call':
            return self._tools_call(ident, params, inline)
        return self._error(
            ident, METHOD_NOT_FOUND, 'Method not found: ' + _short(method)
        )

    def _notification(self, method, params):
        if method == 'notifications/initialized':
            LOGGER.info('Client initialized')
            return
        if method == 'notifications/cancelled':
            target = params.get('requestId') if isinstance(params, dict) else None
            if not _valid_id(target):
                return
            with self._lock:
                entry = self._inflight.get(_id_key(target))
            if entry is not None:
                entry[0].set()
                LOGGER.info('Client cancelled request %s', _short(target))
            return
        LOGGER.info('Ignoring notification %s', _short(method))

    def _initialize(self, ident, params):
        requested = params.get('protocolVersion')
        if not isinstance(requested, str):
            return self._error(
                ident, INVALID_PARAMS, 'protocolVersion must be a string'
            )
        for key in ('capabilities', 'clientInfo'):
            if key in params and not isinstance(params[key], dict):
                return self._error(ident, INVALID_PARAMS, key + ' must be an object')
        with self._lock:
            if self._protocol is not None:
                return self._error(ident, INVALID_REQUEST, 'Server already initialized')
            self._protocol = (
                requested if requested in PROTOCOL_VERSIONS else LATEST_PROTOCOL
            )
            protocol = self._protocol
        client = params.get('clientInfo', {})
        LOGGER.info(
            'Initialize from %s %s: requested %s, using %s',
            _short(client.get('name', 'unknown client')),
            _short(client.get('version', '')),
            _short(requested),
            protocol,
        )
        info = {'name': SERVER_NAME, 'version': VERSION}
        if protocol in STRUCTURED_PROTOCOLS:
            info['title'] = 'LammpKeeper'
        return self._result(
            ident,
            {
                'protocolVersion': protocol,
                'capabilities': {'tools': {'listChanged': False}},
                'serverInfo': info,
                'instructions': (
                    'Call lkpr_capabilities first. lkpr_run starts a job and returns '
                    'a job_id; poll lkpr_status or call lkpr_result with '
                    'wait_seconds; lkpr_cancel stops a job. Jobs belong to this '
                    'server process and are cancelled when it exits. Report units, '
                    'warnings and cleanup status as returned; do not convert values.'
                ),
            },
        )

    def _tools(self):
        with self._lock:
            protocol = self._protocol
        tools = []
        for tool in _tool_definitions():
            if protocol not in STRUCTURED_PROTOCOLS:
                tool.pop('title')
            if protocol not in ANNOTATED_PROTOCOLS:
                tool.pop('annotations')
            tools.append(tool)
        return tools

    def _tools_call(self, ident, params, inline):
        name = params.get('name')
        if not isinstance(name, str):
            return self._error(ident, INVALID_PARAMS, 'Tool name must be a string')
        if name not in TOOL_NAMES:
            return self._error(ident, INVALID_PARAMS, 'Unknown tool: ' + _short(name))
        arguments = params.get('arguments', {})
        if not isinstance(arguments, dict):
            return self._error(
                ident, INVALID_PARAMS, 'Tool arguments must be an object'
            )
        key = _id_key(ident)
        with self._lock:
            if key in self._inflight:
                return self._error(
                    ident,
                    INVALID_REQUEST,
                    'Request id is already in use by an unfinished request',
                )
            inline = inline or name in INLINE_TOOLS
            waiting = sum(1 for _, quick in self._inflight.values() if not quick)
            if not inline and waiting >= MAX_INFLIGHT_CALLS:
                return self._result(
                    ident,
                    self._call_result(
                        {
                            'error': {
                                'code': 'server_busy',
                                'message': f'At most {MAX_INFLIGHT_CALLS} lkpr_run and lkpr_result calls may be in progress',
                            }
                        },
                        True,
                    ),
                )
            event = threading.Event()
            self._inflight[key] = (event, inline)
        if inline:
            return self._finish_call(ident, key, name, arguments, event, send=False)
        self._spawn(
            self._finish_call, ident, key, name, arguments, event, True, 'lkpr-mcp-call'
        )
        return None

    def _finish_call(self, ident, key, name, arguments, event, send):
        try:
            result = self._call_tool(name, arguments, event)
        finally:
            with self._lock:
                self._inflight.pop(key, None)
        if event.is_set():
            LOGGER.info(
                'Request %s was cancelled by the client; no response sent',
                _short(ident),
            )
            return None
        response = self._result(ident, result)
        if send:
            self._send(response)
            return None
        return response

    def _call_result(self, payload, is_error):
        with self._lock:
            protocol = self._protocol
        result = {
            'content': [{'type': 'text', 'text': _dumps(payload).decode('ascii')}],
            'isError': bool(is_error),
        }
        if protocol in STRUCTURED_PROTOCOLS:
            result['structuredContent'] = payload
        return result

    def _call_tool(self, name, arguments, event):
        try:
            handler = getattr(self, '_tool_' + name[len('lkpr_') :])
            payload, is_error = handler(arguments, event)
        except _ToolError as exc:
            payload = {'error': {'code': exc.code, 'message': exc.message}}
            is_error = True
        except Exception as exc:
            LOGGER.exception('Tool %s failed', name)
            payload = {
                'error': {
                    'code': 'internal_error',
                    'message': f'{type(exc).__name__}: {exc}'[
                        : execution.MAX_DIAGNOSTIC
                    ],
                }
            }
            is_error = True
        return self._call_result(payload, is_error)

    def _limits(self):
        return {
            'max_active_jobs': MAX_ACTIVE_JOBS,
            'max_retained_jobs': MAX_RETAINED_JOBS,
            'max_inflight_calls': MAX_INFLIGHT_CALLS,
            'default_timeout_seconds': DEFAULT_TIMEOUT_SECONDS,
            'max_timeout_seconds': MAX_TIMEOUT_SECONDS,
            'max_wait_seconds': MAX_WAIT_SECONDS,
            'max_message_bytes': MAX_MESSAGE_BYTES,
            'shutdown_cleanup_wait_seconds': SHUTDOWN_WAIT,
        }

    def _tool_capabilities(self, arguments, event):
        _check_arguments(arguments, ())
        backend = execution.capabilities()
        with self._lock:
            protocol = self._protocol
        same = self._interpreter['executable'] == os.path.abspath(sys.executable)
        return (
            {
                'error': None,
                'backend': backend,
                'adapter': {
                    'server': SERVER_NAME,
                    'package_version': VERSION,
                    'protocol_version': protocol,
                    'supported_protocol_versions': list(PROTOCOL_VERSIONS),
                    'tools': list(TOOL_NAMES),
                    'operations': sorted(backend['result']['operations']),
                    'tool_error_codes': list(TOOL_ERROR_CODES),
                    'backend_interpreter': dict(self._interpreter),
                    'capabilities_from': (
                        'backend interpreter'
                        if same
                        else 'adapter process; each job repeats the capability handshake with the backend interpreter and records it in job.handshake'
                    ),
                    'job_ownership': 'job_id handles belong to this server process; they are cancelled when it exits and are not recoverable after a restart',
                    'progress': 'lifecycle events only; no percentage progress',
                    'artifacts': 'none; the supported operations write no files',
                    'limits': self._limits(),
                },
            },
            False,
        )

    def _tool_run(self, arguments, event):
        _check_arguments(arguments, ('request', 'timeout_seconds', 'cwd'), ('request',))
        timeout = _seconds(
            arguments,
            'timeout_seconds',
            DEFAULT_TIMEOUT_SECONDS,
            MAX_TIMEOUT_SECONDS,
            allow_zero=False,
        )
        cwd = _cwd(arguments)
        request = arguments['request']
        with self._lock:
            if self._closing.is_set():
                raise _ToolError('server_shutting_down', 'Server is shutting down')
            active = sum(
                1
                for job in self._jobs.values()
                if job.snapshot()['state'] not in jobs.TERMINAL_STATES
            )
            if active >= MAX_ACTIVE_JOBS:
                raise _ToolError(
                    'too_many_jobs',
                    f'{active} jobs are active; at most {MAX_ACTIVE_JOBS} may run at once. '
                    'Wait for one to finish or cancel one.',
                )
            job = jobs.start_job(request, python=self._python, timeout=timeout, cwd=cwd)
            snapshot = job.snapshot()
            self._jobs[snapshot['job_id']] = job
            self._evict()
        LOGGER.info(
            'Started job %s (%s): %s',
            snapshot['job_id'],
            _short(snapshot['operation']),
            snapshot['state'],
        )
        return (
            {
                'error': None,
                'terminal': snapshot['state'] in jobs.TERMINAL_STATES,
                'job': _status_view(snapshot),
            },
            snapshot['state'] in FAILED_STATES,
        )

    def _evict(self):
        while len(self._jobs) > MAX_RETAINED_JOBS:
            for job_id, job in self._jobs.items():
                if job.snapshot()['state'] in jobs.TERMINAL_STATES:
                    del self._jobs[job_id]
                    break
            else:
                return

    def _lookup(self, arguments):
        job_id = _job_id(arguments)
        with self._lock:
            job = self._jobs.get(job_id)
        if job is None:
            raise _ToolError(
                'unknown_job',
                'No job with this job_id in this server process. Handles are not kept '
                f'across server restarts, and at most {MAX_RETAINED_JOBS} finished jobs are retained.',
            )
        return job

    def _tool_status(self, arguments, event):
        _check_arguments(arguments, ('job_id',), ('job_id',))
        snapshot = self._lookup(arguments).snapshot()
        return (
            {
                'error': None,
                'terminal': snapshot['state'] in jobs.TERMINAL_STATES,
                'result_available': snapshot['backend_response'] is not None,
                'job': _status_view(snapshot),
            },
            False,
        )

    def _tool_result(self, arguments, event):
        _check_arguments(arguments, ('job_id', 'wait_seconds'), ('job_id',))
        wait = _seconds(
            arguments, 'wait_seconds', 0.0, MAX_WAIT_SECONDS, allow_zero=True
        )
        job = self._lookup(arguments)
        deadline = time.monotonic() + wait
        while True:
            try:
                snapshot = job.wait(
                    min(WAIT_POLL, max(0.0, deadline - time.monotonic()))
                )
                break
            except TimeoutError:
                if (
                    event.is_set()
                    or self._closing.is_set()
                    or time.monotonic() >= deadline
                ):
                    snapshot = job.snapshot()
                    break
        if snapshot['state'] not in jobs.TERMINAL_STATES:
            return (
                {
                    'error': {
                        'code': 'job_active',
                        'message': f'Job is still {snapshot["state"]}; waiting does not cancel it. '
                        'Call lkpr_result again or lkpr_cancel.',
                    },
                    'terminal': False,
                    'job': _status_view(snapshot),
                },
                True,
            )
        return (
            {'error': None, 'terminal': True, 'job': snapshot},
            snapshot['state'] != 'succeeded',
        )

    def _tool_cancel(self, arguments, event):
        _check_arguments(arguments, ('job_id',), ('job_id',))
        job = self._lookup(arguments)
        was_active = job.snapshot()['state'] not in jobs.TERMINAL_STATES
        snapshot = job.cancel()
        LOGGER.info(
            'Cancel requested for job %s (was active: %s)',
            snapshot['job_id'],
            was_active,
        )
        return (
            {
                'error': None,
                'was_active': was_active,
                'terminal': snapshot['state'] in jobs.TERMINAL_STATES,
                'job': _status_view(snapshot),
            },
            False,
        )

    def _tool_list_jobs(self, arguments, event):
        _check_arguments(arguments, ())
        with self._lock:
            owned = list(self._jobs.values())
        listed = []
        for job in owned:
            snapshot = job.snapshot()
            listed.append(
                {
                    key: snapshot[key]
                    for key in (
                        'job_id',
                        'request_id',
                        'operation',
                        'state',
                        'elapsed_seconds',
                    )
                }
            )
        return (
            {
                'error': None,
                'active': sum(
                    1 for item in listed if item['state'] not in jobs.TERMINAL_STATES
                ),
                'jobs': listed,
                'limits': self._limits(),
            },
            False,
        )

    def _shutdown(self, reason):
        restore = _ignore_signals()
        try:
            with self._lock:
                self._closing.set()
                owned = list(self._jobs.values())
                threads = list(self._threads)
            active = [
                job
                for job in owned
                if job.snapshot()['state'] not in jobs.TERMINAL_STATES
            ]
            LOGGER.info(
                'Shutting down (%s); cancelling %d active job(s)', reason, len(active)
            )
            for job in active:
                job.cancel()
            deadline = time.monotonic() + SHUTDOWN_WAIT
            unconfirmed = 0
            for job in owned:
                try:
                    snapshot = job.wait(max(0.0, deadline - time.monotonic()))
                except TimeoutError:
                    snapshot = job.snapshot()
                    unconfirmed += 1
                    LOGGER.warning(
                        'Job %s still %s after %.1f s; cleanup unconfirmed',
                        snapshot['job_id'],
                        snapshot['state'],
                        SHUTDOWN_WAIT,
                    )
                    continue
                if snapshot['cleanup']['status'] not in ('complete', 'not_required'):
                    unconfirmed += 1
                    LOGGER.warning(
                        'Job %s ended %s with cleanup %s',
                        snapshot['job_id'],
                        snapshot['state'],
                        snapshot['cleanup']['status'],
                    )
                elif job in active:
                    LOGGER.info(
                        'Job %s ended %s; cleanup %s',
                        snapshot['job_id'],
                        snapshot['state'],
                        snapshot['cleanup']['status'],
                    )
            for thread in threads:
                thread.join(max(0.0, deadline - time.monotonic()))
            LOGGER.info(
                'Server stopped; %d job(s) with unconfirmed cleanup', unconfirmed
            )
            return 1 if unconfirmed else 0
        finally:
            restore()


def _ignore_signals():
    if threading.current_thread() is not threading.main_thread():
        return lambda: None
    previous = {}
    for sig in (signal.SIGINT, signal.SIGTERM):
        previous[sig] = signal.signal(sig, signal.SIG_IGN)

    def restore():
        for sig, handler in previous.items():
            signal.signal(sig, handler)

    return restore


USAGE = (
    'usage: python -m lammpkeeper.mcp_server [--python PATH]\n'
    'Local stdio MCP server over the LammpKeeper job backend. MCP messages use\n'
    'stdout; logs use stderr. --python selects the backend interpreter\n'
    '(otherwise LKPR_PYTHON, then this interpreter); there is no fallback.\n'
)


def _configure_logging():
    logger = logging.getLogger('lammpkeeper')
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(
        logging.Formatter('lkpr-mcp %(levelname)s %(name)s: %(message)s')
    )
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv in (['-h'], ['--help']):
        sys.stdout.write(USAGE)
        return 0
    python = None
    if len(argv) == 2 and argv[0] == '--python':
        python = argv[1]
    elif argv:
        sys.stderr.write('lkpr-mcp: unexpected arguments\n' + USAGE)
        return 2
    _configure_logging()
    sys.stdout.flush()
    protocol_fd = os.dup(1)
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    output = os.fdopen(protocol_fd, 'wb')
    try:
        server = Server(sys.stdin.buffer, output, python=python)
    except jobs._JobError as exc:
        sys.stderr.write(f'lkpr-mcp: {exc.code}: {exc.message}\n')
        return 2
    previous = {
        sig: signal.signal(sig, server.on_signal)
        for sig in (signal.SIGINT, signal.SIGTERM)
    }
    try:
        return server.serve()
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)


if __name__ == '__main__':
    sys.exit(main())
