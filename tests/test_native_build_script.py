import os
import shutil
import stat
import subprocess
import tempfile

import _util

SCRIPT = os.path.join(_util.REPO_ROOT, 'native', 'build.sh')


def test_build_replaces_the_installed_object_instead_of_overwriting_it():
    if shutil.which('bash') is None:
        _util.skip('bash not available')
    with tempfile.TemporaryDirectory() as tmp:
        native = os.path.join(tmp, 'native')
        post = os.path.join(tmp, 'lammps_post')
        fakebin = os.path.join(tmp, 'bin')
        for d in (native, post, fakebin):
            os.mkdir(d)
        shutil.copy(SCRIPT, os.path.join(native, 'build.sh'))
        cargo = os.path.join(fakebin, 'cargo')
        with open(cargo, 'w') as fh:
            fh.write(
                '#!/bin/sh\n'
                'mkdir -p target/release\n'
                'printf new > target/release/lib_dumpparse.so\n'
            )
        os.chmod(cargo, os.stat(cargo).st_mode | stat.S_IXUSR)
        target = os.path.join(post, '_dumpparse.abi3.so')
        with open(target, 'w') as fh:
            fh.write('old')
        before = os.stat(target).st_ino
        env = dict(os.environ, PATH=fakebin + os.pathsep + os.environ['PATH'])
        proc = subprocess.run(
            ['bash', os.path.join(native, 'build.sh')],
            capture_output=True,
            text=True,
            env=env,
            timeout=60,
        )
        assert proc.returncode == 0, (proc.stdout, proc.stderr)
        with open(target) as fh:
            assert fh.read() == 'new'
        assert os.stat(target).st_ino != before, (
            'the installed file was overwritten in place'
        )
        assert os.listdir(post) == ['_dumpparse.abi3.so'], os.listdir(post)
