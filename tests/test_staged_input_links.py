import os

from test_copyback_safety import _assert_payloads, _job


def _link_staged_inputs(names):
    def seed(job):
        shared = job.root / 'shared inputs'
        shared.mkdir()
        job.links = {}
        for name in names(job):
            target = shared / name
            (job.work / name).replace(target)
            (job.work / name).symlink_to(target)
            job.links[name] = target

    return seed


def _potential(job):
    return [name for name in job.inputs if name.endswith('.yace')]


def _assert_links_intact(job):
    for name, target in job.links.items():
        link = job.work / name
        assert link.is_symlink(), name
        assert os.readlink(link) == str(target), name
        assert target.read_bytes() == job.inputs[name], name


def test_symlinked_potential_does_not_turn_a_successful_run_into_a_failure():
    with _job(seed=_link_staged_inputs(_potential)) as job:
        assert job.links, 'fixture has no potential file to link'
        assert job.result.returncode == 0, job.log
        assert 'Success:' in job.log, job.log
        _assert_payloads(job.work, job.inputs)
        _assert_links_intact(job)
        assert not job.scratch.exists(), job.log


def test_every_staged_input_may_be_a_symlink():
    with _job(seed=_link_staged_inputs(lambda job: list(job.inputs))) as job:
        assert job.result.returncode == 0, job.log
        _assert_payloads(job.work, job.inputs)
        _assert_links_intact(job)
        assert not job.scratch.exists(), job.log


def test_staged_input_changed_by_the_run_still_refuses_a_linked_destination():
    rewrite = 'for f in *.yace; do printf "rewritten by the run\\n" >> "$f"; done\n'
    with _job(seed=_link_staged_inputs(_potential), extra=rewrite) as job:
        (name,) = job.links
        assert job.result.returncode == 1, job.log
        assert 'Success:' not in job.log, job.log
        assert str(job.work / name) in job.log, job.log
        assert 'kept' in job.log.lower() and job.scratch.is_dir(), job.log
        assert 'scratch-cleanup\n' not in job.events, job.events
        assert 'result-copy\n' not in job.events, job.events
        assert job.links[name].read_bytes() == job.inputs[name], (
            'link target overwritten'
        )
        assert (job.scratch / name).read_bytes().endswith(b'rewritten by the run\n')


def test_regular_staged_inputs_still_reach_a_failure_archive():
    with _job(status=37, seed=_link_staged_inputs(_potential)) as job:
        assert job.result.returncode == 37, job.log
        _assert_payloads(job.archive, job.inputs)
        _assert_links_intact(job)
        assert not job.scratch.exists(), job.log
