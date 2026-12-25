import ast
import io
import json
import os
from pathlib import Path
import queue
import signal
import subprocess
import sys
import threading
import time

import _util
from test_jobs import _assert_stopped, _await_file, _fake, _request

SERVER = Path(_util.REPO_ROOT) / 'lammpkeeper' / 'mcp_server.py'
TOOLS = [
    'lkpr_capabilities',
    'lkpr_run',
    'lkpr_status',
    'lkpr_result',
    'lkpr_cancel',
    'lkpr_list_jobs',
]
BLOCK = "while not (root / 'release').exists():\n    time.sleep(0.01)"


def _env(root):
    home = root / 'home'
    home.mkdir(exist_ok=True)
    env = dict(os.environ, HOME=str(home), PYTHONPATH=_util.REPO_ROOT)
    env.pop('LKPR_PYTHON', None)
    return env


def _message(method, ident=None, params=None):
    message = {'jsonrpc': '2.0', 'method': method}
    if ident is not None:
        message['id'] = ident
    if params is not None:
        message['params'] = params
    return message


def _init(version='2025-11-25', ident=0):
    return _message(
        'initialize',
        ident,
        {
            'protocolVersion': version,
            'capabilities': {},
            'clientInfo': {'name': 'lkpr-test', 'version': '0'},
        },
    )


def _call(ident, name, arguments=None):
    params = {'name': name}
    if arguments is not None:
        params['arguments'] = arguments
    return _message('tools/call', ident, params)


def _serve(messages, python=None):
    from lammpkeeper.mcp_server import Server

    lines = []
    for item in messages:
        if isinstance(item, bytes):
            lines.append(item)
        else:
            lines.append(json.dumps(item).encode('utf-8') + b'\n')
    output = io.BytesIO()
    code = Server(io.BytesIO(b''.join(lines)), output, python=python).serve()
    raw = output.getvalue()
    assert raw == b'' or raw.endswith(b'\n')
    replies = [json.loads(line) for line in raw.decode('ascii').splitlines()]
    return code, replies


def _by_id(replies):
    found = {}
    for reply in replies:
        assert reply['jsonrpc'] == '2.0', reply
        assert reply['id'] not in found, reply
        found[reply['id']] = reply
    return found


def _payload(reply):
    result = reply['result']
    text = json.loads(result['content'][0]['text'])
    if 'structuredContent' in result:
        assert result['structuredContent'] == text
    return result['isError'], text


class _Client:
    def __init__(self, root, args=()):
        self.process = subprocess.Popen(
            [sys.executable, '-m', 'lammpkeeper.mcp_server'] + list(args),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=root,
            env=_env(root),
        )
        self.lines = queue.Queue()
        self.raw = []
        self.stderr = []
        self.pending = {}
        self.next_id = 100
        self.pumps = [
            threading.Thread(target=self._pump_stdout, daemon=True),
            threading.Thread(target=self._pump_stderr, daemon=True),
        ]
        for pump in self.pumps:
            pump.start()

    def _pump_stdout(self):
        for line in self.process.stdout:
            self.raw.append(line)
            self.lines.put(json.loads(line))
        self.lines.put(None)

    def _pump_stderr(self):
        for line in self.process.stderr:
            self.stderr.append(line.decode('utf-8', errors='replace'))

    def send(self, message):
        raw = message if isinstance(message, bytes) else json.dumps(message).encode()
        self.process.stdin.write(raw + b'\n')
        self.process.stdin.flush()

    def response(self, ident, timeout=30):
        deadline = time.monotonic() + timeout
        while ident not in self.pending:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise AssertionError(f'No response to {ident}; stderr: {self.stderr}')
            try:
                message = self.lines.get(timeout=remaining)
            except queue.Empty:
                continue
            if message is None:
                raise AssertionError(f'Server closed stdout; stderr: {self.stderr}')
            self.pending[message.get('id')] = message
        return self.pending.pop(ident)

    def request(self, message, timeout=30):
        self.send(message)
        return self.response(message['id'], timeout)

    def initialize(self, version='2025-11-25'):
        reply = self.request(_init(version, 'init'))
        self.send(_message('notifications/initialized'))
        return reply

    def call(self, name, arguments=None, timeout=30):
        self.next_id += 1
        return _payload(self.request(_call(self.next_id, name, arguments), timeout))

    def close(self, timeout=15):
        self.process.stdin.close()
        code = self.process.wait(timeout)
        for pump in self.pumps:
            pump.join(5)
        return code

    def drained(self):
        found = []
        while True:
            try:
                message = self.lines.get_nowait()
            except queue.Empty:
                return found
            if message is not None:
                found.append(message)

    def kill(self):
        if self.process.poll() is None:
            self.process.kill()
            self.process.wait(5)


def test_initialize_negotiates_versions_and_lists_backend_schemas():
    from lammpkeeper import VERSION
    from lammpkeeper.execution import capabilities

    for version in (
        '2025-11-25',
        '2025-06-18',
        '2025-03-26',
        '2024-11-05',
        '1999-01-01',
    ):
        code, replies = _serve([_init(version, 1), _message('tools/list', 2)])
        assert code == 0
        found = _by_id(replies)
        result = found[1]['result']
        expected = version if version != '1999-01-01' else '2025-11-25'
        assert result['protocolVersion'] == expected
        assert result['capabilities'] == {'tools': {'listChanged': False}}
        assert result['serverInfo']['name'] == 'lammpkeeper'
        assert result['serverInfo']['version'] == VERSION
        tools = found[2]['result']['tools']
        assert [tool['name'] for tool in tools] == TOOLS
        assert 'nextCursor' not in found[2]['result']
        for tool in tools:
            assert tool['inputSchema']['type'] == 'object'
            assert tool['inputSchema']['additionalProperties'] is False
            assert ('title' in tool) == (expected in ('2025-11-25', '2025-06-18'))
            assert ('annotations' in tool) == (expected != '2024-11-05')
        run = tools[1]['inputSchema']
        assert (
            run['properties']['request'] == capabilities()['result']['request_schema']
        )
        assert run['required'] == ['request']


def test_protocol_errors_are_explicit_and_the_server_keeps_serving():
    code, replies = _serve(
        [
            _message('tools/list', 'early'),
            _message('ping', 'p0'),
            _init('2025-11-25', 1),
            b'{bad json\n',
            b'\xff\xfe\n',
            b'{"jsonrpc":"2.0","id":7,"id":8,"method":"ping"}\n',
            b'{"jsonrpc":"2.0","id":9,"method":"ping","params":{"x":NaN}}\n',
            b'\n',
            b'   \r\n',
            {'jsonrpc': '1.0', 'id': 10, 'method': 'ping'},
            {'jsonrpc': '2.0', 'id': None, 'method': 'ping'},
            {'jsonrpc': '2.0', 'id': 1.5, 'method': 'ping'},
            {'jsonrpc': '2.0', 'id': True, 'method': 'ping'},
            {'jsonrpc': '2.0', 'id': 11, 'method': 7},
            {'jsonrpc': '2.0', 'id': 12, 'method': 'ping', 'params': [1]},
            {'jsonrpc': '2.0', 'id': 13},
            {'jsonrpc': '2.0', 'id': 14, 'result': {}},
            [_message('ping', 15)],
            [],
            7,
            _message('resources/list', 16),
            _message('prompts/list', 17),
            _message('no/such/method', 18),
            _message('notifications/unknown'),
            _message('notifications/cancelled', params={'requestId': 'nothing'}),
            _init('2025-11-25', 19),
            _message('tools/list', 20, {'cursor': 'x'}),
            b'{"jsonrpc":"2.0","id":21,"method":"ping","pad":"'
            + b'x' * (2 * 1024 * 1024)
            + b'"}\n',
            _message('ping', 22),
        ]
    )
    assert code == 0
    found = {}
    nulls = []
    for reply in replies:
        if isinstance(reply, list):
            found['batch'] = reply
        elif reply['id'] is None:
            nulls.append(reply['error'])
        else:
            found[reply['id']] = reply
    assert found['early']['error']['code'] == -32600
    assert 'not initialized' in found['early']['error']['message']
    assert found['p0']['result'] == {}
    assert found[1]['result']['protocolVersion'] == '2025-11-25'
    assert [error['code'] for error in nulls] == [
        -32700,
        -32700,
        -32700,
        -32700,
        -32600,
        -32600,
        -32600,
        -32600,
        -32600,
        -32600,
        -32600,
    ]
    assert 'Duplicate JSON key' in nulls[2]['message']
    assert 'Nonfinite' in nulls[3]['message']
    assert 'batches' in nulls[7]['message']
    assert 'batches' in nulls[8]['message']
    assert 'JSON object' in nulls[9]['message']
    assert 'exceeds' in nulls[10]['message']
    assert found[10]['error']['code'] == -32600
    assert found[11]['error']['code'] == -32600
    assert found[12]['error']['code'] == -32602
    assert found[13]['error']['code'] == -32600
    assert 14 not in found and 'batch' not in found
    for ident in (16, 17, 18):
        assert found[ident]['error']['code'] == -32601
        assert 'Method not found' in found[ident]['error']['message']
    assert found[19]['error']['code'] == -32600
    assert 'already initialized' in found[19]['error']['message']
    assert found[20]['error']['code'] == -32602
    assert 21 not in found
    assert found[22]['result'] == {}
    assert len(replies) == len(found) + len(nulls)


def test_batches_only_for_the_2025_03_26_protocol():
    code, replies = _serve(
        [
            _init('2025-03-26', 1),
            [
                _message('ping', 2),
                _message('notifications/initialized'),
                _message('tools/list', 3),
                _init('2025-03-26', 4),
                _call(5, 'lkpr_list_jobs', {}),
            ],
            [_message('notifications/initialized')],
            [],
        ]
    )
    assert code == 0
    batches = [reply for reply in replies if isinstance(reply, list)]
    assert len(batches) == 1
    batch = {reply['id']: reply for reply in batches[0]}
    assert sorted(batch) == [2, 3, 4, 5]
    assert batch[2]['result'] == {}
    assert len(batch[3]['result']['tools']) == len(TOOLS)
    assert batch[4]['error']['code'] == -32600
    assert 'structuredContent' not in batch[5]['result']
    assert _payload(batch[5])[0] is False
    singles = [reply for reply in replies if isinstance(reply, dict)]
    errors = [reply['error'] for reply in singles if reply['id'] is None]
    assert [error['code'] for error in errors] == [-32600]
    assert 'Empty' in errors[0]['message']


def test_unknown_tool_invalid_arguments_and_unsupported_operation_are_rejected():
    request = _request()
    calls = [
        _call(2, 'lkpr_missing', {}),
        _message('tools/call', 3, {'arguments': {}}),
        _call(4, 'lkpr_status', ['job']),
        _call(5, 'lkpr_run', {}),
        _call(6, 'lkpr_run', {'request': request, 'surprise': 1}),
        _call(7, 'lkpr_run', {'request': request, 'timeout_seconds': True}),
        _call(8, 'lkpr_run', {'request': request, 'timeout_seconds': 0}),
        _call(9, 'lkpr_run', {'request': request, 'timeout_seconds': 1e9}),
        _call(10, 'lkpr_run', {'request': request, 'cwd': 'relative/dir'}),
        _call(11, 'lkpr_run', {'request': dict(request, operation='rdf.compute')}),
        _call(12, 'lkpr_status', {'job_id': 'not-a-job'}),
        _call(13, 'lkpr_status', {'job_id': 7}),
        _call(14, 'lkpr_result', {'job_id': 'x', 'wait_seconds': 61}),
        _call(15, 'lkpr_cancel', {}),
        _call(16, 'lkpr_capabilities', {'verbose': True}),
        _call(17, 'lkpr_list_jobs'),
        _call(
            18,
            'lkpr_run',
            {'request': dict(request, operation='rdf.compute', protocol_version=2)},
        ),
        _call(
            19, 'lkpr_run', {'request': dict(request, operation='rdf.compute', extra=1)}
        ),
        _call(20, 'lkpr_run', {'request': request, 'timeout_seconds': 10**400}),
        _call(21, 'lkpr_result', {'job_id': 'x', 'wait_seconds': 10**400}),
        _call(22, 'lkpr_result', {'job_id': 'x', 'wait_seconds': -(10**400)}),
    ]
    code, replies = _serve([_init('2025-11-25', 1)] + calls)
    assert code == 0
    found = _by_id(replies)
    assert found[2]['error']['code'] == -32602
    assert 'Unknown tool' in found[2]['error']['message']
    assert found[3]['error']['code'] == -32602
    assert found[4]['error']['code'] == -32602
    for ident in (5, 6, 7, 8, 9, 10, 13, 14, 15, 16, 20, 21, 22):
        is_error, payload = _payload(found[ident])
        assert is_error, payload
        assert payload['error']['code'] == 'invalid_arguments', (ident, payload)
    from lammpkeeper.jobs import start_job

    for ident, expected in (
        (11, 'invalid_request'),
        (18, 'unsupported_version'),
        (19, 'invalid_request'),
    ):
        is_error, payload = _payload(found[ident])
        assert is_error and payload['error'] is None, payload
        job = payload['job']
        direct = start_job(_job_request(calls, ident)).wait(5)
        assert job['state'] == direct['state'] == 'failed'
        assert job['error'] == direct['error']
        assert job['error']['code'] == expected
    is_error, payload = _payload(found[11])
    assert 'thermo.summary' in payload['job']['error']['message']
    is_error, payload = _payload(found[12])
    assert is_error and payload['error']['code'] == 'unknown_job'
    assert 'restart' in payload['error']['message']
    is_error, payload = _payload(found[17])
    assert not is_error
    assert payload['active'] == 0
    assert all(item['state'] == 'failed' for item in payload['jobs'])


def _job_request(calls, ident):
    for call in calls:
        if call.get('id') == ident:
            return call['params']['arguments']['request']
    raise AssertionError(ident)


def test_message_size_limit_is_the_body_without_its_terminator():
    from lammpkeeper.mcp_server import MAX_MESSAGE_BYTES

    def padded(ident, size):
        head = (
            b'{"jsonrpc":"2.0","id":"' + ident.encode() + b'","method":"ping","pad":"'
        )
        tail = b'"}'
        body = head + b'x' * (size - len(head) - len(tail)) + tail
        assert len(body) == size
        return body

    code, replies = _serve(
        [
            padded('exact', MAX_MESSAGE_BYTES) + b'\n',
            padded('crlf', MAX_MESSAGE_BYTES) + b'\r\n',
            padded('over', MAX_MESSAGE_BYTES + 1) + b'\n',
            padded('over-crlf', MAX_MESSAGE_BYTES + 1) + b'\r\n',
            _message('ping', 'after'),
            padded('last', MAX_MESSAGE_BYTES),
        ]
    )
    assert code == 0
    found = {}
    nulls = []
    for reply in replies:
        if reply['id'] is None:
            nulls.append(reply['error'])
        else:
            found[reply['id']] = reply
    assert sorted(found) == ['after', 'crlf', 'exact', 'last']
    assert all(reply['result'] == {} for reply in found.values())
    assert [error['code'] for error in nulls] == [-32600, -32600]
    assert all(str(MAX_MESSAGE_BYTES) in error['message'] for error in nulls)


def test_server_stays_dependency_free():
    tree = ast.parse(SERVER.read_text())
    roots = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split('.')[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            roots.add(node.module.split('.')[0])
    assert roots == {
        'collections',
        'json',
        'lammpkeeper',
        'logging',
        'math',
        'os',
        'signal',
        'sys',
        'threading',
        'time',
    }, roots
    text = (Path(_util.REPO_ROOT) / 'pyproject.toml').read_text()
    assert 'dependencies = [\n    "numpy",\n]' in text
    assert 'mcp' not in text.lower().replace('lammpkeeper', '')


def test_capabilities_match_the_strict_json_cli():
    _util.require_numpy()
    from lammpkeeper.execution import capabilities

    with _util.scratch_dir() as tmp:
        root = Path(tmp)
        cli = subprocess.run(
            [sys.executable, '-m', 'lammpkeeper', 'exec', '--capabilities'],
            capture_output=True,
            cwd=root,
            env=_env(root),
            timeout=60,
        )
        assert cli.returncode == 0, cli.stderr
        client = _Client(root)
        try:
            client.initialize()
            is_error, payload = client.call('lkpr_capabilities', {})
            assert not is_error
            assert payload['backend'] == json.loads(cli.stdout)
            assert payload['backend'] == capabilities()
            adapter = payload['adapter']
            assert adapter['tools'] == TOOLS
            assert adapter['operations'] == ['thermo.summary']
            assert adapter['backend_interpreter']['source'] == 'sys.executable'
            assert adapter['capabilities_from'] == 'backend interpreter'
            assert adapter['protocol_version'] == '2025-11-25'
            assert client.close() == 0
        finally:
            client.kill()


def test_real_backend_results_errors_units_and_warnings_match_direct_paths():
    _util.require_numpy()
    from lammpkeeper.execution import execute_request
    from lammpkeeper.jobs import start_job

    with _util.scratch_dir() as tmp:
        root = Path(tmp) / 'dir with spaces'
        root.mkdir()
        (root / 'unresolved.log').write_text('Step Temp\n0 2\n1 4\n2 6\n')
        (root / 'malformed.log').write_text(
            'units metal\nStep Temp Press\n0 2 3\n1 4\n'
        )
        fixture = str(Path(_util.FIXTURE).with_name('log.lammps'))
        cases = {
            'fixture': _request(fixture),
            'unresolved': _request('unresolved.log'),
            'malformed': _request(str(root / 'malformed.log')),
            'version': dict(_request(fixture), protocol_version=2),
        }
        cli_raw = json.dumps(cases['fixture'])
        cli_exec = subprocess.run(
            [sys.executable, '-m', 'lammpkeeper', 'exec', '--request', '-'],
            input=cli_raw.encode(),
            capture_output=True,
            cwd=root,
            env=_env(root),
            timeout=60,
        )
        cli_run = subprocess.run(
            [sys.executable, '-m', 'lammpkeeper', 'run', '--request', '-'],
            input=cli_raw.encode(),
            capture_output=True,
            cwd=root,
            env=_env(root),
            timeout=60,
        )
        assert cli_run.returncode == 0, cli_run.stderr
        run_snapshot = json.loads(cli_run.stdout)
        client = _Client(root)
        try:
            client.initialize('2025-06-18')
            started = {}
            for name, request in cases.items():
                arguments = {'request': request}
                if name == 'unresolved':
                    arguments['cwd'] = str(root)
                is_error, payload = client.call('lkpr_run', arguments)
                assert payload['error'] is None
                assert 'backend_response' not in payload['job']
                assert is_error == (name == 'version'), payload
                started[name] = payload['job']['job_id']
            assert len(set(started.values())) == len(cases)
            results = {}
            for name, job_id in started.items():
                is_error, payload = client.call(
                    'lkpr_result', {'job_id': job_id, 'wait_seconds': 30}, timeout=60
                )
                assert payload['terminal'] is True, payload
                assert is_error == (name in ('malformed', 'version')), payload
                results[name] = payload['job']
            fixture_job = results['fixture']
            expected = execute_request(cases['fixture'])
            assert fixture_job['backend_response'] == expected
            assert fixture_job['backend_response'] == json.loads(cli_exec.stdout)
            assert fixture_job['backend_response'] == run_snapshot['backend_response']
            assert set(fixture_job) == set(run_snapshot)
            assert [event['state'] for event in fixture_job['events']] == [
                event['state'] for event in run_snapshot['events']
            ]
            assert fixture_job['cleanup'] == run_snapshot['cleanup']
            assert fixture_job['handshake'] == run_snapshot['handshake']
            assert fixture_job['backend_response']['warnings']
            assert fixture_job['backend_response']['artifacts'] == []
            unresolved = results['unresolved']['backend_response']
            cwd = os.getcwd()
            try:
                os.chdir(root)
                direct = execute_request(cases['unresolved'])
            finally:
                os.chdir(cwd)
            assert unresolved == direct
            assert unresolved['result']['units']['temp'] is None
            assert unresolved['warnings'] == direct['warnings'] != []
            malformed = results['malformed']
            assert malformed['state'] == 'failed'
            assert malformed['backend_response'] == execute_request(cases['malformed'])
            assert malformed['error'] == malformed['backend_response']['error']
            assert malformed['error']['code'] == 'invalid_input'
            version = results['version']
            direct_job = start_job(cases['version']).wait(5)
            assert version['state'] == direct_job['state'] == 'failed'
            assert version['error'] == direct_job['error']
            assert version['error']['code'] == 'unsupported_version'
            is_error, listing = client.call('lkpr_list_jobs')
            assert [item['job_id'] for item in listing['jobs']] == list(
                started.values()
            )
            assert listing['active'] == 0
            assert client.close() == 0
        finally:
            client.kill()
        assert all(json.loads(line)['jsonrpc'] == '2.0' for line in client.raw)


def test_concurrent_jobs_have_distinct_owned_handles_and_an_active_limit():
    from lammpkeeper.mcp_server import MAX_ACTIVE_JOBS

    with _util.scratch_dir() as tmp:
        root = Path(tmp)
        fake = _fake(root, handshake=BLOCK)
        client = _Client(root, ['--python', fake])
        try:
            client.initialize()
            ids = []
            for _ in range(MAX_ACTIVE_JOBS):
                is_error, payload = client.call('lkpr_run', {'request': _request()})
                assert not is_error, payload
                ids.append(payload['job']['job_id'])
            assert len(set(ids)) == MAX_ACTIVE_JOBS
            is_error, payload = client.call('lkpr_run', {'request': _request()})
            assert is_error and payload['error']['code'] == 'too_many_jobs'
            is_error, listing = client.call('lkpr_list_jobs')
            assert listing['active'] == MAX_ACTIVE_JOBS
            assert {item['request_id'] for item in listing['jobs']} == {'local-A'}
            (root / 'release').write_text('go')
            for job_id in ids:
                is_error, payload = client.call(
                    'lkpr_result', {'job_id': job_id, 'wait_seconds': 20}
                )
                assert not is_error, payload
                assert payload['job']['state'] == 'succeeded'
                assert payload['job']['interpreter']['executable'] == fake
            is_error, payload = client.call('lkpr_run', {'request': _request()})
            assert not is_error, payload
            assert client.close() == 0
        finally:
            client.kill()


def test_non_blocking_tools_are_outside_the_in_flight_limit():
    from lammpkeeper.mcp_server import MAX_INFLIGHT_CALLS

    with _util.scratch_dir() as tmp:
        root = Path(tmp)
        fake = _fake(root, execution=BLOCK)
        client = _Client(root, ['--python', fake])
        try:
            client.initialize()
            is_error, payload = client.call('lkpr_run', {'request': _request()})
            job_id = payload['job']['job_id']
            pid = int(_await_file(root / 'execution.started'))
            waits = [f'wait-{index}' for index in range(MAX_INFLIGHT_CALLS)]
            for ident in waits:
                client.send(
                    _call(ident, 'lkpr_result', {'job_id': job_id, 'wait_seconds': 30})
                )
            is_error, payload = _payload(
                client.request(
                    _call(
                        'extra', 'lkpr_result', {'job_id': job_id, 'wait_seconds': 30}
                    )
                )
            )
            assert is_error and payload['error']['code'] == 'server_busy'
            start = time.monotonic()
            is_error, payload = client.call('lkpr_status', {'job_id': job_id})
            assert not is_error and payload['job']['state'] == 'running'
            is_error, payload = client.call('lkpr_list_jobs')
            assert not is_error and payload['active'] == 1
            is_error, payload = client.call('lkpr_capabilities')
            assert not is_error
            is_error, payload = client.call('lkpr_cancel', {'job_id': job_id})
            assert not is_error and payload['was_active'] is True
            assert time.monotonic() - start < 10
            for ident in waits:
                is_error, payload = _payload(client.response(ident, timeout=20))
                assert is_error and payload['job']['state'] == 'cancelled'
            _assert_stopped(pid)
            assert client.close() == 0
        finally:
            client.kill()


def test_duplicate_cancel_is_idempotent_and_reaps_the_backend():
    with _util.scratch_dir() as tmp:
        root = Path(tmp)
        fake = _fake(root, execution=BLOCK)
        client = _Client(root, ['--python', fake])
        try:
            client.initialize()
            is_error, payload = client.call('lkpr_run', {'request': _request()})
            job_id = payload['job']['job_id']
            pid = int(_await_file(root / 'execution.started'))
            first = client.call('lkpr_cancel', {'job_id': job_id})
            second = client.call('lkpr_cancel', {'job_id': job_id})
            assert first[0] is False and second[0] is False
            assert first[1]['was_active'] is True
            is_error, payload = client.call(
                'lkpr_result', {'job_id': job_id, 'wait_seconds': 20}
            )
            assert is_error
            job = payload['job']
            assert job['state'] == 'cancelled'
            assert job['error']['code'] == 'cancelled'
            assert job['backend_response'] is None
            assert job['cleanup'] == {
                'status': 'complete',
                'reaped': True,
                'error': None,
            }
            assert [event['state'] for event in job['events']][-1] == 'cancelled'
            third = client.call('lkpr_cancel', {'job_id': job_id})
            assert third[1]['was_active'] is False
            assert third[1]['job']['state'] == 'cancelled'
            assert third[1]['job']['events'] == job['events']
            _assert_stopped(pid)
            assert client.close() == 0
        finally:
            client.kill()


def test_deadline_times_out_and_backend_crash_fails_visibly():
    with _util.scratch_dir() as tmp:
        root = Path(tmp) / 'slow'
        other = Path(tmp) / 'crash'
        root.mkdir()
        other.mkdir()
        fake = _fake(root, execution=BLOCK)
        crash = _fake(
            other,
            execution='os.kill(os.getpid(), signal.SIGKILL)',
            name='crashing python',
        )
        slow = _Client(root, ['--python', fake])
        broken = _Client(other, ['--python', crash])
        try:
            slow.initialize()
            broken.initialize('2024-11-05')
            is_error, payload = slow.call(
                'lkpr_run', {'request': _request(), 'timeout_seconds': 1.0}
            )
            job_id = payload['job']['job_id']
            is_error, payload = slow.call(
                'lkpr_result', {'job_id': job_id, 'wait_seconds': 20}
            )
            assert is_error
            assert payload['job']['state'] == 'timed_out'
            assert payload['job']['error']['code'] == 'timed_out'
            assert payload['job']['timeout_seconds'] == 1.0
            assert payload['job']['cleanup']['status'] == 'complete'
            for phase in ('handshake', 'execution'):
                if (root / (phase + '.started')).exists():
                    _assert_stopped(int(_await_file(root / (phase + '.started'))))
            is_error, payload = broken.call('lkpr_run', {'request': _request()})
            job_id = payload['job']['job_id']
            reply = broken.request(
                _call('crash', 'lkpr_result', {'job_id': job_id, 'wait_seconds': 20})
            )
            assert 'structuredContent' not in reply['result']
            is_error, payload = _payload(reply)
            assert is_error
            assert payload['job']['state'] == 'failed'
            assert payload['job']['error']['code'] == 'child_crash'
            assert payload['job']['backend_response'] is None
            assert slow.close() == 0
            assert broken.close() == 0
        finally:
            slow.kill()
            broken.kill()


def test_bounded_wait_and_request_cancellation_leave_the_job_running():
    with _util.scratch_dir() as tmp:
        root = Path(tmp)
        fake = _fake(root, execution=BLOCK)
        client = _Client(root, ['--python', fake])
        try:
            client.initialize()
            is_error, payload = client.call('lkpr_run', {'request': _request()})
            job_id = payload['job']['job_id']
            _await_file(root / 'execution.started')
            start = time.monotonic()
            is_error, payload = client.call(
                'lkpr_result', {'job_id': job_id, 'wait_seconds': 0.3}
            )
            assert time.monotonic() - start >= 0.3
            assert is_error and payload['error']['code'] == 'job_active'
            assert payload['job']['state'] == 'running'
            client.send(
                _call(
                    'long-wait', 'lkpr_result', {'job_id': job_id, 'wait_seconds': 30}
                )
            )
            client.send(
                _message('notifications/cancelled', params={'requestId': 'long-wait'})
            )
            assert client.request(_message('ping', 'after'))['result'] == {}
            time.sleep(0.3)
            assert client.request(_message('ping', 'later'))['result'] == {}
            assert 'long-wait' not in client.pending
            is_error, payload = client.call('lkpr_status', {'job_id': job_id})
            assert not is_error
            assert payload['job']['state'] == 'running'
            assert payload['terminal'] is False
            assert payload['result_available'] is False
            (root / 'release').write_text('go')
            is_error, payload = client.call(
                'lkpr_result', {'job_id': job_id, 'wait_seconds': 20}
            )
            assert not is_error and payload['job']['state'] == 'succeeded'
            is_error, payload = client.call('lkpr_status', {'job_id': job_id})
            assert payload['result_available'] is True
            assert 'backend_response' not in payload['job']
            assert client.close() == 0
        finally:
            client.kill()
        assert 'long-wait' not in client.pending
        assert all(item.get('id') != 'long-wait' for item in client.drained())


def test_stdin_eof_cancels_owned_jobs_and_keeps_stdout_protocol_only():
    with _util.scratch_dir() as tmp:
        root = Path(tmp)
        fake = _fake(
            root,
            execution="sys.stderr.write('backend noise\\n' * 50)\nsys.stderr.flush()\n"
            + BLOCK,
        )
        client = _Client(root, ['--python', fake])
        try:
            client.initialize()
            is_error, payload = client.call('lkpr_run', {'request': _request()})
            pid = int(_await_file(root / 'execution.started'))
            start = time.monotonic()
            assert client.close(timeout=15) == 0
            assert time.monotonic() - start < 10
            _assert_stopped(pid)
        finally:
            client.kill()
        stderr = ''.join(client.stderr)
        assert 'Shutting down (stdin EOF); cancelling 1 active job(s)' in stderr
        assert 'ended cancelled; cleanup complete' in stderr
        assert 'backend noise' not in b''.join(client.raw).decode()
        for line in client.raw:
            assert json.loads(line)['jsonrpc'] == '2.0'


def test_closed_stdout_stops_the_server_without_further_input():
    with _util.scratch_dir() as tmp:
        root = Path(tmp)
        fake = _fake(root, execution=BLOCK)
        log = root / 'server.err'
        with open(log, 'wb') as errors:
            process = subprocess.Popen(
                [sys.executable, '-m', 'lammpkeeper.mcp_server', '--python', fake],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=errors,
                cwd=root,
                env=_env(root),
            )
        try:
            for message in (
                _init('2025-11-25', 'init'),
                _message('notifications/initialized'),
                _call('run', 'lkpr_run', {'request': _request()}),
            ):
                process.stdin.write(json.dumps(message).encode() + b'\n')
            process.stdin.flush()
            replies = [json.loads(process.stdout.readline()) for _ in range(2)]
            assert [reply['id'] for reply in replies] == ['init', 'run']
            job_id = _payload(replies[1])[1]['job']['job_id']
            pid = int(_await_file(root / 'execution.started'))
            process.stdout.close()
            process.stdin.write(
                json.dumps(
                    _call('wait', 'lkpr_result', {'job_id': job_id, 'wait_seconds': 1})
                ).encode()
                + b'\n'
            )
            process.stdin.flush()
            assert process.wait(15) == 0
            _assert_stopped(pid)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(5)
            process.stdin.close()
        stderr = log.read_text()
        assert 'Shutting down (stdout closed); cancelling 1 active job(s)' in stderr
        assert 'ended cancelled; cleanup complete' in stderr


def test_sigterm_cancels_owned_jobs_and_exits():
    with _util.scratch_dir() as tmp:
        root = Path(tmp)
        fake = _fake(root, execution=BLOCK)
        client = _Client(root, ['--python', fake])
        try:
            client.initialize()
            client.call('lkpr_run', {'request': _request()})
            pid = int(_await_file(root / 'execution.started'))
            client.process.send_signal(signal.SIGTERM)
            assert client.process.wait(15) == 0
            _assert_stopped(pid)
        finally:
            client.kill()
        for pump in client.pumps:
            pump.join(5)
        assert 'Shutting down (SIGTERM)' in ''.join(client.stderr)


def test_invalid_backend_interpreter_or_arguments_fail_at_startup():
    with _util.scratch_dir() as tmp:
        root = Path(tmp)
        for args, text in (
            (['--python', str(root / 'missing python')], 'invalid_interpreter'),
            (['--surprise'], 'unexpected arguments'),
        ):
            done = subprocess.run(
                [sys.executable, '-m', 'lammpkeeper.mcp_server'] + args,
                input=b'',
                capture_output=True,
                cwd=root,
                env=_env(root),
                timeout=60,
            )
            assert done.returncode == 2
            assert done.stdout == b''
            assert text in done.stderr.decode()
        done = subprocess.run(
            [sys.executable, '-m', 'lammpkeeper.mcp_server', '--help'],
            capture_output=True,
            cwd=root,
            env=_env(root),
            timeout=60,
        )
        assert done.returncode == 0
        assert b'usage: python -m lammpkeeper.mcp_server' in done.stdout
