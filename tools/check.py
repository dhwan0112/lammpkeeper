#!/usr/bin/env python3
import argparse
import ast
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tokenize
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAINTAINER = "Kim Donghwan <e1075536@u.nus.edu>"
CO_AUTHOR = re.compile(r"^\s*co-authored-by\s*:", re.IGNORECASE | re.MULTILINE)
IDENT = re.compile(r"^(.*?<[^>]*>)")
HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
RUST_SUPPRESSION = re.compile(
    r"#!?\[\s*(?:allow|expect|cfg_attr\s*\(.*\b(?:allow|expect))\b"
)
RUST_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
RUST_RAW_TAIL = re.compile(r'(#*)"')
HEREDOC = re.compile(r"<<(-?)\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")
RUST_CRATES = ("rust/lkpr-rs", "native")
SKIPPED_PREFIXES = ("tests/fixtures/",)
SHELL_COMMENT_START = " \t\n;|&()"


def run(cmd, cwd=ROOT, env=None, stdin=None):
    return subprocess.run(
        cmd,
        cwd=cwd,
        env=env,
        input=stdin,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def git(*args):
    result = run(["git", "-c", "core.quotePath=false", *args])
    if result.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout


def kind_of(path, text):
    if path.startswith(SKIPPED_PREFIXES):
        return None
    suffix = Path(path).suffix
    if suffix == ".py":
        return "python"
    if suffix == ".rs":
        return "rust"
    if suffix == ".sh" or path.startswith(".githooks/"):
        return "shell"
    if suffix == ".toml":
        return "toml"
    if suffix in (".yaml", ".yml"):
        return "yaml"
    first = text.split("\n", 1)[0] if text else ""
    if first.startswith("#!"):
        if "python" in first:
            return "python"
        if re.search(r"\b(?:ba|z|k|da)?sh\b", first):
            return "shell"
    return None


def python_comment_lines(text):
    found = {}
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except (tokenize.TokenError, SyntaxError) as exc:
        return {0: f"cannot tokenize: {exc}"}
    for tok in tokens:
        if tok.type == tokenize.COMMENT:
            line = tok.start[0]
            if line == 1 and tok.string.startswith("#!"):
                continue
            found[line] = "comment"
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        found[exc.lineno or 0] = f"syntax error: {exc.msg}"
        return found
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            for line in range(node.lineno, (node.end_lineno or node.lineno) + 1):
                found.setdefault(line, "docstring or bare string statement")
    return found


def rust_comment_lines(text):
    found = {}
    i, n, line = 0, len(text), 1
    while i < n:
        c = text[i]
        if c == "\n":
            line += 1
            i += 1
        elif text.startswith("//", i):
            found[line] = "comment"
            end = text.find("\n", i)
            i = n if end < 0 else end
        elif text.startswith("/*", i):
            start, depth, j = line, 1, i + 2
            while j < n and depth:
                if text.startswith("/*", j):
                    depth += 1
                    j += 2
                elif text.startswith("*/", j):
                    depth -= 1
                    j += 2
                else:
                    if text[j] == "\n":
                        line += 1
                    j += 1
            for k in range(start, line + 1):
                found[k] = "comment"
            i = j
        elif c.isalpha() or c == "_":
            word = RUST_WORD.match(text, i)
            j = word.end()
            raw = (
                RUST_RAW_TAIL.match(text, j)
                if word.group() in ("r", "br", "cr")
                else None
            )
            if raw:
                close = '"' + raw.group(1)
                end = text.find(close, raw.end())
                end = n if end < 0 else end + len(close)
                line += text.count("\n", i, end)
                i = end
            else:
                i = j
        elif c == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            j = min(j + 1, n)
            line += text.count("\n", i, j)
            i = j
        elif c == "'":
            if text.startswith("\\", i + 1):
                end = text.find("'", i + 3)
                i = n if end < 0 else end + 1
            elif i + 2 < n and text[i + 2] == "'" and text[i + 1] != "\n":
                i += 3
            else:
                i += 1
        else:
            i += 1
    for number, content in enumerate(text.split("\n"), start=1):
        if RUST_SUPPRESSION.search(content):
            found.setdefault(number, "lint suppression")
    return found


def shell_comment_lines(text):
    found = {}
    lines = text.split("\n")
    number = 0
    quote = None
    pending = []
    while number < len(lines):
        content = lines[number]
        number += 1
        prev = "\n" if quote is None else ""
        i = 0
        while i < len(content):
            c = content[i]
            if quote == "'":
                if c == "'":
                    quote = None
            elif quote == '"':
                if c == "\\":
                    i += 1
                elif c == '"':
                    quote = None
            elif c == "\\":
                i += 1
            elif c in "'\"":
                quote = c
            elif c == "#" and prev in SHELL_COMMENT_START:
                if not (number == 1 and content.startswith("#!")):
                    found[number] = "comment"
                break
            elif content.startswith("<<", i) and not content.startswith("<<<", i):
                match = HEREDOC.match(content, i)
                if match:
                    pending.append((match.group(3), match.group(1) == "-"))
                    i = match.end()
                    prev = content[i - 1]
                    continue
            prev = c
            i += 1
        for delimiter, strip_tabs in pending:
            while number < len(lines):
                body = lines[number]
                number += 1
                if (body.lstrip("\t") if strip_tabs else body) == delimiter:
                    break
        pending = []
    return found


def toml_comment_lines(text):
    found = {}
    i, n, line = 0, len(text), 1
    while i < n:
        c = text[i]
        if c == "\n":
            line += 1
            i += 1
        elif text.startswith('"""', i) or text.startswith("'''", i):
            delim = text[i : i + 3]
            end = text.find(delim, i + 3)
            end = n if end < 0 else end + 3
            line += text.count("\n", i, end)
            i = end
        elif c in "\"'":
            j = i + 1
            while j < n and text[j] not in (c, "\n"):
                j += 2 if (c == '"' and text[j] == "\\") else 1
            i = j + 1
        elif c == "#":
            found[line] = "comment"
            end = text.find("\n", i)
            i = n if end < 0 else end
        else:
            i += 1
    return found


def yaml_comment_lines(text):
    found = {}
    for number, content in enumerate(text.split("\n"), start=1):
        quote = None
        prev = " "
        for c in content:
            if quote:
                if c == quote:
                    quote = None
            elif c in "\"'" and prev in " :[{,-":
                quote = c
            elif c == "#" and prev in " \t":
                found[number] = "comment"
                break
            prev = c
    return found


SCANNERS = {
    "python": python_comment_lines,
    "rust": rust_comment_lines,
    "shell": shell_comment_lines,
    "toml": toml_comment_lines,
    "yaml": yaml_comment_lines,
}


def added_lines(diff):
    result = {}
    path = None
    for line in diff.split("\n"):
        if line.startswith("+++ "):
            target = line[4:]
            path = (
                None
                if target == "/dev/null"
                else target[2:]
                if target.startswith("b/")
                else target
            )
            if path is not None:
                result.setdefault(path, set())
        elif path is not None:
            match = HUNK.match(line)
            if match:
                start = int(match.group(1))
                count = 1 if match.group(2) is None else int(match.group(2))
                result[path].update(range(start, start + count))
    return {p: lines for p, lines in result.items() if lines}


def diff_and_reader(commit_range):
    if commit_range:
        base, _, head = commit_range.partition("..")
        head = head or "HEAD"
        diff = git(
            "diff",
            "-U0",
            "--no-color",
            "--no-ext-diff",
            "--diff-filter=AMR",
            base,
            head,
        )
        return (
            diff,
            lambda path: git("show", f"{head}:{path}"),
            lambda path: previous_text(base, path),
        )
    diff = git(
        "diff", "--cached", "-U0", "--no-color", "--no-ext-diff", "--diff-filter=AMR"
    )
    return (
        diff,
        lambda path: git("show", f":{path}"),
        lambda path: previous_text("HEAD", path),
    )


def previous_text(revision, path):
    result = run(["git", "show", f"{revision}:{path}"])
    return result.stdout if result.returncode == 0 else ""


def whole_line_key(line, reason):
    return reason, re.sub(r"\s+", "", line)


def comment_text_key(line, reason):
    at = line.find("#") if reason == "comment" else -1
    return whole_line_key(line[at:] if at >= 0 else line, reason)


def python_code_signature(text):
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return None
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            node.value.value = " ".join(node.value.value.split())
    return ast.dump(tree)


def only_layout_changed(kind, old_text, new_text):
    if kind != "python" or not old_text:
        return False
    signature = python_code_signature(old_text)
    return signature is not None and signature == python_code_signature(new_text)


def new_comment_lines(kind, old_text, new_text, changed):
    scan = SCANNERS[kind]
    key_of = (
        comment_text_key
        if only_layout_changed(kind, old_text, new_text)
        else whole_line_key
    )
    old_lines = old_text.split("\n")
    pool = (
        Counter(
            key_of(old_lines[number - 1], reason)
            for number, reason in scan(old_text).items()
            if 0 < number <= len(old_lines)
        )
        if old_text
        else Counter()
    )
    new_lines = new_text.split("\n")
    found = {}
    for number, reason in sorted(scan(new_text).items()):
        if number != 0 and number not in changed:
            continue
        key = (
            key_of(new_lines[number - 1], reason)
            if 0 < number <= len(new_lines)
            else None
        )
        if key is not None and pool[key] > 0:
            pool[key] -= 1
            continue
        found[number] = reason
    return found


def comment_findings(commit_range=None):
    diff, read, read_previous = diff_and_reader(commit_range)
    findings = []
    for path, lines in sorted(added_lines(diff).items()):
        text = read(path)
        kind = kind_of(path, text)
        if kind is None:
            continue
        for number, reason in new_comment_lines(
            kind, read_previous(path), text, lines
        ).items():
            findings.append(f"{path}:{number}: {reason}")
    return findings


def staged_paths():
    return [
        p
        for p in git("diff", "--cached", "--name-only", "--diff-filter=AMR").split("\n")
        if p
    ]


def check_comments(commit_range=None):
    findings = comment_findings(commit_range)
    for finding in findings:
        print(f"no-comments: {finding}")
    if findings:
        print(
            "Remove these comments or docstrings; put the reason in the commit message "
            "or docs/decisions.tsv (AGENTS.md §5)."
        )
    return not findings


def check_python_compiles(paths):
    ok = True
    for path in paths:
        if not path.endswith(".py") or path.startswith(SKIPPED_PREFIXES):
            continue
        try:
            compile(git("show", f":{path}"), path, "exec", dont_inherit=True)
        except SyntaxError as exc:
            print(f"compile: {path}:{exc.lineno}: {exc.msg}")
            ok = False
    return ok


def tool(name):
    local = ROOT / ".venv" / "bin" / name
    if local.exists():
        return str(local)
    return shutil.which(name)


def check_ruff():
    ruff = tool("ruff")
    if ruff is None:
        print("ruff: not found; run `.venv/bin/pip install -e .[all,dev]`")
        return False
    result = run([ruff, "check", "--no-cache", "--quiet", "."])
    if result.returncode != 0:
        print(result.stdout + result.stderr)
    formatted = run([ruff, "format", "--check", "--no-cache", "--quiet", "."])
    if formatted.returncode != 0:
        print(formatted.stdout + formatted.stderr)
        print("ruff format: run `.venv/bin/ruff format .` and stage the result")
    return result.returncode == 0 and formatted.returncode == 0


def tracked_shell_files():
    files = []
    for entry in git("ls-files", "-s").split("\n"):
        if not entry:
            continue
        meta, path = entry.split("\t", 1)
        mode = meta.split()[0]
        if path.startswith(SKIPPED_PREFIXES):
            continue
        candidate = ROOT / path
        head = ""
        if candidate.is_file():
            with open(candidate, "rb") as handle:
                head = handle.readline(200).decode("utf-8", "replace")
        if kind_of(path, head) == "shell":
            files.append((path, mode))
    return files


def check_modes():
    bad = [path for path, mode in tracked_shell_files() if mode != "100755"]
    for path in bad:
        print(
            f"modes: {path} is not executable in the index; run `git update-index --chmod=+x {path}`"
        )
    return not bad


def check_shellcheck():
    shellcheck = shutil.which("shellcheck")
    if shellcheck is None:
        print("shellcheck: not found on PATH")
        return False
    files = [path for path, _ in tracked_shell_files()]
    if not files:
        return True
    result = run([shellcheck, "--severity=warning", *files])
    if result.returncode != 0:
        print(result.stdout + result.stderr)
    return result.returncode == 0


def touched_crates(paths, everything):
    return [
        c
        for c in RUST_CRATES
        if everything or any(p.startswith(c + "/") for p in paths)
    ]


def cargo(crate, *args):
    result = run(["cargo", *args], cwd=ROOT / crate)
    if result.returncode != 0:
        print(
            f"cargo {' '.join(args)} in {crate} failed:\n{result.stdout}{result.stderr}"
        )
    return result.returncode == 0


def check_rust_lint(crates):
    ok = True
    for crate in crates:
        ok &= cargo(crate, "fmt", "--check")
        ok &= cargo(crate, "clippy", "--all-targets", "--", "-D", "warnings")
    return ok


def ident(var):
    value = run(["git", "var", var]).stdout.strip()
    match = IDENT.match(value)
    return match.group(1) if match else value


def check_identity_now():
    ok = True
    for var in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT"):
        who = ident(var)
        if who != MAINTAINER:
            print(f"identity: {var} is {who!r}, expected {MAINTAINER!r}")
            ok = False
    return ok


def message_body(text):
    return "\n".join(line for line in text.split("\n") if not line.startswith("#"))


def check_message(text):
    if CO_AUTHOR.search(message_body(text)):
        print(
            "commit-msg: co-author lines are not allowed; commits carry only the maintainer's identity"
        )
        return False
    return True


def check_commits(revisions):
    ok = True
    if not revisions:
        return ok
    log = git("log", "--format=%H%x00%an <%ae>%x00%cn <%ce>%x00%B%x01", *revisions)
    for record in log.split("\x01"):
        record = record.strip("\n")
        if not record:
            continue
        sha, author, committer, body = record.split("\x00", 3)
        for role, who in (("author", author), ("committer", committer)):
            if who != MAINTAINER:
                print(f"commits: {sha[:10]} {role} is {who!r}, expected {MAINTAINER!r}")
                ok = False
        if CO_AUTHOR.search(body):
            print(f"commits: {sha[:10]} has a co-author line")
            ok = False
    return ok


def python_for_tests():
    local = ROOT / ".venv" / "bin" / "python"
    return str(local) if local.exists() else sys.executable


def hook_test_environment(**overrides):
    env = {
        key: value for key, value in os.environ.items() if not key.startswith("GIT_")
    }
    env.pop("LKPR_SLOW", None)
    env.update(overrides)
    return env


def run_python_tests():
    with tempfile.TemporaryDirectory() as home:
        env = hook_test_environment(HOME=home)
        result = subprocess.run(
            [python_for_tests(), "tests/run.py"],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    summary = result.stdout.strip().split("\n")[-1] if result.stdout.strip() else ""
    print(f"tests/run.py: {summary}")
    if result.returncode != 0:
        failures = [
            line for line in result.stdout.split("\n") if line.startswith("FAIL")
        ]
        print("\n".join(failures[:40]))
    return result.returncode == 0


def run_rust_tests():
    ok = True
    env = hook_test_environment(LKPR_PYTHON=python_for_tests())
    for crate in RUST_CRATES:
        args = ["test"] if crate == "rust/lkpr-rs" else ["build"]
        result = run(["cargo", *args], cwd=ROOT / crate, env=env)
        if result.returncode != 0:
            print(
                f"cargo {args[0]} in {crate} failed:\n{result.stdout[-4000:]}{result.stderr[-4000:]}"
            )
            ok = False
    return ok


def pushed_revisions(stdin_text):
    revisions = []
    zero = "0" * 40
    for line in stdin_text.split("\n"):
        parts = line.split()
        if len(parts) != 4 or parts[1] == zero:
            continue
        local_sha, remote_sha = parts[1], parts[3]
        if remote_sha == zero:
            revisions += [local_sha, "--not", "--remotes"]
        else:
            revisions += [f"{remote_sha}..{local_sha}"]
    return revisions


def report(results):
    failed = [name for name, ok in results if not ok]
    for name, ok in results:
        print(f"{'PASS' if ok else 'FAIL'} {name}")
    return 1 if failed else 0


def pre_commit(everything=False):
    paths = staged_paths()
    results = [
        ("identity", check_identity_now()),
        ("no-comments", check_comments()),
        ("python-compile", check_python_compiles(paths)),
        ("ruff", check_ruff()),
        ("modes", check_modes()),
        ("shellcheck", check_shellcheck()),
        ("rust fmt+clippy", check_rust_lint(touched_crates(paths, everything))),
    ]
    return report(results)


def pushed_tips(stdin_text):
    zero = "0" * 40
    return [
        parts[1]
        for parts in (line.split() for line in stdin_text.split("\n"))
        if len(parts) == 4 and parts[1] != zero
    ]


def check_pushed_tree(stdin_text):
    head = git("rev-parse", "HEAD").strip()
    other = [sha for sha in pushed_tips(stdin_text) if sha != head]
    if other:
        print(
            "pre-push: the tests run on the working tree, so push only the checked-out branch "
            f"(pushed {', '.join(sha[:10] for sha in other)}, HEAD is {head[:10]})"
        )
        return False
    dirty = [
        line
        for line in git("status", "--porcelain", "--untracked-files=no").split("\n")
        if line
    ]
    if dirty:
        print(
            "pre-push: tracked files are modified; commit or restore them so the tests see the pushed tree"
        )
        return False
    return True


def pre_push(stdin_text):
    results = [("pushed tree", check_pushed_tree(stdin_text))]
    if not results[0][1]:
        return report(results)
    results.append(("commits", check_commits(pushed_revisions(stdin_text))))
    results.append(("python tests", run_python_tests()))
    results.append(("rust build+tests", run_rust_tests()))
    return report(results)


def install_hooks():
    git("config", "core.hooksPath", ".githooks")
    print("core.hooksPath = .githooks")
    return 0 if check_modes() else 1


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tools/check.py")
    sub = parser.add_subparsers(dest="command", required=True)
    pc = sub.add_parser("pre-commit")
    pc.add_argument("--all-crates", action="store_true")
    cm = sub.add_parser("commit-msg")
    cm.add_argument("message_file")
    pp = sub.add_parser("pre-push")
    pp.add_argument("remote", nargs="?")
    pp.add_argument("url", nargs="?")
    co = sub.add_parser("comments")
    co.add_argument("--range", dest="commit_range")
    cs = sub.add_parser("commits")
    cs.add_argument("revisions", nargs="*")
    sub.add_parser("modes")
    sub.add_parser("hooks-install")
    args = parser.parse_args(argv)
    if args.command == "pre-commit":
        return pre_commit(args.all_crates)
    if args.command == "commit-msg":
        text = Path(args.message_file).read_text(encoding="utf-8", errors="replace")
        return report(
            [("identity", check_identity_now()), ("message", check_message(text))]
        )
    if args.command == "pre-push":
        return pre_push(sys.stdin.read())
    if args.command == "comments":
        return 0 if check_comments(args.commit_range) else 1
    if args.command == "commits":
        revisions = args.revisions or ["HEAD", "--not", "--remotes"]
        return 0 if check_commits(revisions) else 1
    if args.command == "modes":
        return 0 if check_modes() else 1
    return install_hooks()


if __name__ == "__main__":
    sys.exit(main())
