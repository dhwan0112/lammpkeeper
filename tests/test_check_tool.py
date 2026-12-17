import importlib.util
from pathlib import Path

_PATH = Path(__file__).resolve().parent.parent / "tools" / "check.py"
_SPEC = importlib.util.spec_from_file_location("lkpr_check_tool", _PATH)
check = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(check)


def test_python_comments_and_docstrings_are_found_but_shebang_and_strings_are_not():
    text = (
        "#!/usr/bin/env python3\n"
        "def f():\n"
        "    \"\"\"Doc.\"\"\"\n"
        "    s = '# not a comment'\n"
        "    return s  # trailing\n"
        "class C:\n"
        "    '''two\n"
        "    lines'''\n"
        "x = 1  # noqa: F401\n"
    )
    found = check.python_comment_lines(text)
    assert sorted(found) == [3, 5, 7, 8, 9]


def test_python_syntax_error_is_reported():
    found = check.python_comment_lines("def f(:\n    pass\n")
    assert found and all(
        "syntax" in reason or "tokenize" in reason for reason in found.values()
    )


def test_rust_comments_strings_chars_and_lifetimes():
    text = (
        "/// doc\n"
        "fn f<'a>(s: &'a str) -> char {\n"
        "    let u = \"http://x\";\n"
        "    let r = r#\"a \"// b\" c\"#;\n"
        "    let c = '/';\n"
        "    let q = '\\'';\n"
        "    /* one\n"
        "       /* nested */ still */\n"
        "    let b = b\"//\";\n"
        "    '/' // tail\n"
        "}\n"
        "#[allow(dead_code)]\n"
        "//! inner\n"
    )
    found = check.rust_comment_lines(text)
    assert sorted(found) == [1, 7, 8, 10, 12, 13]
    assert found[12] == "lint suppression"


def test_shell_comments_skip_shebang_quotes_parameters_and_heredocs():
    text = (
        "#!/bin/sh\n"
        "echo \"# quoted\" '# single'\n"
        "n=$#; m=${#n}\n"
        "echo hi # tail\n"
        "cat <<'EOF'\n"
        "# inside heredoc\n"
        "don't break quoting\n"
        "EOF\n"
        "# real\n"
        "a=x#y\n"
    )
    found = check.shell_comment_lines(text)
    assert sorted(found) == [4, 9]


def test_toml_and_yaml_comments():
    toml = 'a = "# no"\nb = 1 # yes\n# full\nc = """\n# in string\n"""\n'
    assert sorted(check.toml_comment_lines(toml)) == [2, 3]
    yaml = "a: '# no'\nb: c # yes\n# full\nurl: http://x#frag\n"
    assert sorted(check.yaml_comment_lines(yaml)) == [2, 3]


def test_kind_detection():
    assert check.kind_of("a/b.py", "") == "python"
    assert check.kind_of("x.rs", "") == "rust"
    assert check.kind_of(".githooks/pre-commit", "#!/bin/sh") == "shell"
    assert check.kind_of("script", "#!/usr/bin/env bash\n") == "shell"
    assert check.kind_of("script", "#!/usr/bin/env python3\n") == "python"
    assert check.kind_of("tests/fixtures/x.py", "") is None
    assert check.kind_of("README.md", "") is None


def test_added_lines_parse_unified_zero_diff():
    diff = (
        "diff --git a/x.py b/x.py\n"
        "--- a/x.py\n"
        "+++ b/x.py\n"
        "@@ -3,0 +4,2 @@\n"
        "+a\n"
        "+b\n"
        "@@ -9 +11 @@\n"
        "-c\n"
        "+d\n"
        "@@ -20,2 +22,0 @@\n"
        "diff --git a/gone.py b/gone.py\n"
        "--- a/gone.py\n"
        "+++ /dev/null\n"
    )
    assert check.added_lines(diff) == {"x.py": {4, 5, 11}}


def test_reformatted_existing_comments_are_not_new():
    old = "x=1 # keep\ndef f():\n    '''doc'''\n    return foo(a, b)  # split\n"
    new = (
        "x = 1  # keep\n"
        "def f():\n"
        "    '''doc'''\n"
        "    return foo(\n"
        "        a, b\n"
        "    )  # split\n"
    )
    assert check.new_comment_lines("python", old, new, {1, 4, 5, 6}) == {}


def test_changed_code_beside_an_existing_comment_is_still_flagged():
    old = "x = 1  # keep\n"
    assert check.new_comment_lines("python", old, "x = 2  # keep\n", {1}) == {
        1: "comment"
    }
    assert check.new_comment_lines(
        "python", old, "x = 1  # keep\ny = 2  # keep\n", {2}
    ) == {2: "comment"}
    assert check.new_comment_lines("python", "", "y = 2  # new\n", {1}) == {
        1: "comment"
    }


def test_moved_comment_text_must_match_exactly():
    old = "x = 1  # keep\n"
    assert check.new_comment_lines("python", old, "x = 1  # kept\n", {1}) == {
        1: "comment"
    }
    assert check.new_comment_lines("python", old, "x = 1\n# keep\n", {2}) == {}
    rust_old = "let a = 1; // note\n"
    assert (
        check.new_comment_lines("rust", rust_old, "let a  =  1;  // note\n", {1}) == {}
    )
    assert check.new_comment_lines("rust", rust_old, "let a = 1; // other\n", {1}) == {
        1: "comment"
    }


def test_co_author_lines_are_rejected_outside_git_comment_lines():
    assert not check.check_message("fix: x\n\nCo-Authored-By: Someone <a@b>\n")
    assert not check.check_message("fix: x\n\nco-authored-by:Someone <a@b>\n")
    assert check.check_message("fix: x\n\n# Co-Authored-By: template line\n")
    assert check.check_message("fix: mention co-authored-by in prose\n")


def test_pushed_revisions_cover_new_and_updated_refs():
    zero = "0" * 40
    a, b = "a" * 40, "b" * 40
    stdin = f"refs/heads/x {a} refs/heads/x {zero}\nrefs/heads/y {a} refs/heads/y {b}\nrefs/heads/z {zero} refs/heads/z {b}\n"
    assert check.pushed_revisions(stdin) == [a, "--not", "--remotes", f"{b}..{a}"]


def test_pushed_tips_skip_deleted_refs():
    zero = "0" * 40
    a, b = "a" * 40, "b" * 40
    stdin = (
        f"refs/heads/x {a} refs/heads/x {b}\nrefs/heads/z {zero} refs/heads/z {b}\n\n"
    )
    assert check.pushed_tips(stdin) == [a]


def test_pre_push_accepts_the_remote_and_url_git_passes():
    calls = []
    original = check.pre_push
    check.pre_push = lambda stdin_text: calls.append(stdin_text) or 0
    try:
        import io
        import sys

        saved = sys.stdin
        sys.stdin = io.StringIO("")
        try:
            assert (
                check.main(["pre-push", "origin", "git@example.invalid:x/y.git"]) == 0
            )
        finally:
            sys.stdin = saved
    finally:
        check.pre_push = original
    assert calls == [""]


def test_hook_tests_do_not_inherit_the_hook_git_environment():
    from unittest.mock import patch

    hook_env = {
        "GIT_DIR": "/repo/.git/worktrees/x",
        "GIT_INDEX_FILE": "/repo/.git/index",
        "GIT_WORK_TREE": "/repo",
        "LKPR_SLOW": "1",
        "PATH": "/bin",
        "HOME": "/home/user",
    }
    with patch.dict(check.os.environ, hook_env, clear=True):
        env = check.hook_test_environment(HOME="/tmp/isolated")
    assert not any(key.startswith("GIT_") for key in env)
    assert "LKPR_SLOW" not in env
    assert env["PATH"] == "/bin" and env["HOME"] == "/tmp/isolated"


def test_python_sources_are_ruff_formatted():
    import _util

    ruff = check.tool("ruff")
    if ruff is None:
        _util.skip("ruff is not installed; it comes with the dev extra")
    result = check.run([ruff, "format", "--check", "--no-cache", "--quiet", "."])
    assert result.returncode == 0, result.stdout + result.stderr
