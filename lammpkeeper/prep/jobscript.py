from dataclasses import dataclass

from lammpkeeper.sites import SiteError

RESOURCE_KEYS = ('ncpus', 'memory_gb', 'walltime_hr')


@dataclass(frozen=True)
class Job:
    input_name: str
    required: tuple
    lammps_vars: str
    job_name: str
    ncpus: object = None
    memory_gb: object = None
    walltime_hr: object = None
    queue: object = None
    modules: object = None
    lammps_bin: object = None

    def __post_init__(self):
        object.__setattr__(self, 'required', tuple(self.required))
        if self.modules is not None:
            object.__setattr__(self, 'modules', tuple(self.modules))


def _default_site_note(site):
    return (
        f"Note: no site profile chosen, so run.sh uses the default '{site.name}' "
        f'({site.description}); choose another with --site NAME, the config key '
        f'"site" or \'set site NAME\''
    )


def _resources(job, site):
    fallbacks = site.resource_fallbacks
    return {
        key: fallbacks[key] if getattr(job, key) is None else getattr(job, key)
        for key in RESOURCE_KEYS
    }


def _substitute(text, values, site):
    out = []
    index = 0
    while index < len(text):
        if text.startswith('@@', index):
            out.append('@')
            index += 2
        elif text[index] == '@':
            end = text.index('@', index + 1)
            token = text[index + 1 : end]
            value = values[token]
            if value is None:
                raise SiteError(
                    f'{site.source}: header line {text!r} needs @{token}@, but '
                    f'neither the job nor the profile {site.name!r} gives one'
                )
            out.append(f'{value}')
            index = end + 1
        else:
            out.append(text[index])
            index += 1
    return ''.join(out)


def _header(site, values):
    lines = []
    for text, condition in site.header:
        if condition is not None and values[condition] is None:
            continue
        lines.append(_substitute(text, values, site))
    return lines


def _submit_dir(site):
    if site.submit_dir_var is None:
        return 'CurrDir="$(pwd)"'
    return f'CurrDir="${{{site.submit_dir_var}:-$(pwd)}}"'


def _job_id(site):
    if site.job_id_var is None:
        return 'JOBID="local_$$"'
    return f'JOBID="${{{site.job_id_var}:-local_$$}}"'


def _modules(job, site):
    modules = site.modules
    if modules is None:
        if job.modules is not None:
            raise SiteError(
                f'{site.source}: profile {site.name!r} has no modules section, so '
                f'the modules {list(job.modules)} cannot be loaded'
            )
        return []
    names = ' '.join(modules['load'] if job.modules is None else job.modules)
    lines = []
    if modules['init'] is not None:
        lines.append(f'source {modules["init"]} 2>/dev/null || true')
    if modules['purge']:
        lines.append('module purge 2>/dev/null')
    if site.checks == 'legacy':
        lines.append(
            f'module load {names} 2>/dev/null || echo "Warning: module load failed"'
        )
        return lines
    lines.append(
        f'module load {names} || {{ echo "Error: module load failed: {names}"; '
        f'exit 1; }}'
    )
    if modules['verify']:
        lines += [
            f'for lkpr_module in {names}; do',
            '    case ":${LOADEDMODULES:-}:" in',
            '        *":$lkpr_module:"*|*":$lkpr_module/"*) ;;',
            '        *) echo "Error: module not loaded: $lkpr_module"; exit 1 ;;',
            '    esac',
            'done',
        ]
    return lines


def _environment(site):
    lines = []
    for entry in site.environment:
        name = entry['name']
        if 'prepend' in entry:
            joined = ':'.join(entry['prepend'])
            lines.append(f'export {name}="{joined}${{{name}:+:${{{name}}}}}"')
        elif entry['quote']:
            lines.append(f'export {name}="{entry["value"]}"')
        else:
            lines.append(f'export {name}={entry["value"]}')
    return lines


def _lammps(job, site):
    lammps = site.lammps if job.lammps_bin is None else {'path': job.lammps_bin}
    if site.checks == 'legacy':
        return [
            f'LAMMPS_EXECUTABLE="{lammps["path"]}"',
            'if [ ! -x "$LAMMPS_EXECUTABLE" ]; then',
            '    LAMMPS_EXECUTABLE=$(which lmp 2>/dev/null || which lmp_mpi 2>/dev/null)',
            '    if [ -z "$LAMMPS_EXECUTABLE" ]; then echo "Error: LAMMPS not found"; exit 1; fi',
            'fi',
        ]
    executable = (
        'if [ ! -x "$LAMMPS_EXECUTABLE" ]; then echo "Error: LAMMPS executable '
        'not found or not executable: $LAMMPS_EXECUTABLE"; exit 1; fi'
    )
    if 'path' in lammps:
        lines = [f'LAMMPS_EXECUTABLE="{lammps["path"]}"', executable]
    else:
        command = lammps['command']
        lines = [
            f'LAMMPS_EXECUTABLE=$(command -v {command}) || {{ echo "Error: '
            f'{command} not found on PATH"; exit 1; }}',
            executable,
        ]
    program = site.launcher[0]
    lines.append(
        f'command -v {program} >/dev/null 2>&1 || {{ echo "Error: {program} not '
        f'found on PATH"; exit 1; }}'
    )
    return lines


def _nprocs(site, ncpus):
    nodefile = site.nprocs['nodefile']
    count = f'NPROCS=${{{site.nprocs["count_var"]}:-{ncpus}}}'
    if nodefile is None:
        return count
    return (
        f'if [ -f "${nodefile}" ]; then NPROCS=$(wc -l < "${nodefile}"); '
        f'else {count}; fi'
    )


def _block(lines):
    return ''.join(line + '\n' for line in lines)


def render_job_script(job, site):
    resources = _resources(job, site)
    ncpus = resources['ncpus']
    values = {
        'job_name': job.job_name,
        'queue': site.queue if job.queue is None else job.queue,
        **resources,
    }
    header = _block(_header(site, values))
    required_str = ' '.join(job.required)
    submit_dir = _submit_dir(site)
    job_id = _job_id(site)
    environment = _block(_modules(job, site) + _environment(site) + _lammps(job, site))
    nprocs = _nprocs(site, ncpus)
    scratch = site.scratch_default
    launcher = ' '.join(site.launcher)

    return (
        '#!/bin/bash\n'
        + header
        + f"""\
lammps_input_script="{job.input_name}"
required_files="{required_str}"
LAMMPS_VARS="{job.lammps_vars}"
{submit_dir}
{job_id}
RUNLOG="$CurrDir/run.log"
RUNLOG_NOTE=""
if [ -L "$RUNLOG" ] || {{ [ -e "$RUNLOG" ] && [ ! -f "$RUNLOG" ]; }}; then
    RUNLOG_NOTE="Warning: $RUNLOG is a symlink or not a regular file; logging to run_${{JOBID}}.log instead"
    echo "$RUNLOG_NOTE"
    RUNLOG="$CurrDir/run_${{JOBID}}.log"
    if [ -L "$RUNLOG" ] || [ -e "$RUNLOG" ]; then
        echo "Error: $RUNLOG already exists; not appending to it"
        exit 1
    fi
fi
exec > >(trap '' TERM; exec tee -i -a "$RUNLOG") 2>&1
if [ -n "$RUNLOG_NOTE" ]; then echo "$RUNLOG_NOTE"; fi
echo "=== 1. Environment ==="
echo "Start: $(date)"
echo "Host: $(hostname)"
echo "Dir: $CurrDir"
echo "Job ID: $JOBID"
"""
        + environment
        + f"""\
echo "LAMMPS: $LAMMPS_EXECUTABLE"
echo "=== File Check ==="
MISSING=0
for file in $lammps_input_script $required_files; do
    if [ -f "$CurrDir/$file" ]; then echo "  OK: $file"; else echo "  MISSING: $file"; MISSING=1; fi
done
if [ $MISSING -eq 1 ]; then echo "Error: required files missing"; exit 1; fi
{nprocs}
echo "Input: $lammps_input_script | Cores: $NPROCS"
echo "=== 2. Scratch ==="
tdir="${{LKPR_SCRATCH:-{scratch}}}"
scratch_error() {{
    echo "Error: $1"
    echo "Scratch kept for manual recovery (if created): $tdir"
    exit 1
}}
claim_directory() {{
    [ -d "$1" ] && [ ! -L "$1" ] && ( set -C; echo "$JOBID" > "$1/.lkpr-claim" ) 2>/dev/null
}}
case "$tdir" in
    /*) ;;
    *) scratch_error "scratch path must be absolute" ;;
esac
mkdir -p "$(dirname -- "$tdir")" || scratch_error "cannot create scratch parent: $tdir"
# Never mix this run with stale results or follow an existing scratch symlink.
mkdir -- "$tdir" || scratch_error "cannot create fresh scratch directory: $tdir"
claim_directory "$tdir" || scratch_error "scratch directory is already claimed by another job: $tdir"
cp "$CurrDir/$lammps_input_script" "$tdir/" || scratch_error "cannot stage input"
for file in $required_files; do
    cp "$CurrDir/$file" "$tdir/" || scratch_error "cannot stage required file: $file"
done
cd "$tdir" || scratch_error "cannot enter scratch directory"
echo "=== 3. LAMMPS Run: $(date) ==="
SIGNAL_NAME=""
SOLVER_PID=""
forward_signal() {{
    SIGNAL_NAME="$1"
    echo "Signal $1 received at $(date): stopping LAMMPS, then copying results back"
    if [ -n "$SOLVER_PID" ]; then kill -s TERM "$SOLVER_PID" 2>/dev/null; fi
}}
trap 'forward_signal TERM' TERM
trap 'forward_signal INT' INT
{launcher} "$LAMMPS_EXECUTABLE" $LAMMPS_VARS -in "$lammps_input_script" &
SOLVER_PID=$!
while :; do
    wait "$SOLVER_PID"
    EXIT_CODE=$?
    if [ -z "$SIGNAL_NAME" ] || ! kill -0 "$SOLVER_PID" 2>/dev/null; then break; fi
done
if [ -n "$SIGNAL_NAME" ]; then
    wait "$SOLVER_PID" 2>/dev/null
    LAST_STATUS=$?
    if [ $LAST_STATUS -ne 127 ]; then EXIT_CODE=$LAST_STATUS; fi
    echo "Interrupted by SIG$SIGNAL_NAME; restart_*.a/.b hold the latest periodic restart"
fi
echo "=== LAMMPS Done: $(date) | exit=$EXIT_CODE ==="
echo "=== 4. Copy Results ==="
if [ $EXIT_CODE -eq 0 ]; then
    DEST="$CurrDir"
    DEST_READY=1
else
    DEST="$CurrDir/failed_${{JOBID}}"
    DEST_READY=0
    # Exclusive creation rejects existing directories and even dangling symlinks.
    if mkdir -- "$DEST" && claim_directory "$DEST"; then DEST_READY=1; fi
fi
# Preflight protects copyback on a stable, trusted filesystem, not against
# concurrent mutation, hardlinks or mount aliases. Never remove user symlinks.
copyback_path_safe() {{
    local source_path="$1" destination_path="$2" child
    local children=()
    # Check links before -d/-e: both directory links and dangling links reject.
    if [ -L "$destination_path" ]; then
        echo "Error: unsafe copyback destination symlink: $destination_path"
        return 1
    fi
    # cp -a preserves source links as artifacts; do not traverse their targets.
    # Only existing real directory merges can contain deeper destination links.
    if [ -d "$source_path" ] && [ ! -L "$source_path" ] && [ -d "$destination_path" ]; then
        children=("$source_path"/*)
        for child in "${{children[@]}}"; do
            copyback_path_safe "$child" "$destination_path/${{child##*/}}" || return 1
        done
    fi
    return 0
}}
staged_input_unchanged() {{
    local name="$1" file
    for file in $lammps_input_script $required_files; do
        if [ "${{file##*/}}" = "$name" ]; then
            [ -f "$tdir/$name" ] && [ ! -L "$tdir/$name" ] && cmp -s -- "$tdir/$name" "$CurrDir/$file"
            return
        fi
    done
    return 1
}}
COPY_OK=0
if [ $DEST_READY -eq 1 ]; then
    # Trailing slashes and '/.' must not hide the named destination root link.
    # Earlier path components remain trusted; this is not pathname isolation.
    while [[ "$DEST" != / ]]; do
        case "$DEST" in
            */) DEST="${{DEST%/}}" ;;
            */.) DEST="${{DEST%/.}}"; [ -n "$DEST" ] || DEST=/ ;;
            *) break ;;
        esac
    done
    # Copy children, including hidden outputs, NOT the scratch root's attributes:
    # cp -a scratch/. DEST/ changes DEST's mode and may relax access permissions.
    shopt -s dotglob nullglob
    outputs=()
    for output in "$tdir"/*; do
        if [ "${{output##*/}}" = .lkpr-claim ]; then continue; fi
        if [ $EXIT_CODE -eq 0 ] && staged_input_unchanged "${{output##*/}}"; then
            echo "  Unchanged staged input, not copied back: ${{output##*/}}"
            continue
        fi
        outputs+=("$output")
    done
    PREFLIGHT_OK=1
    if [ -L "$DEST" ] || [ ! -d "$DEST" ]; then
        echo "Error: unsafe copyback destination root (symlink or non-directory): $DEST"
        PREFLIGHT_OK=0
    else
        # Finish the entire walk before the single result-copy command. A late
        # collision must not allow earlier outputs to overwrite ordinary files.
        for output in "${{outputs[@]}}"; do
            if ! copyback_path_safe "$output" "$DEST/${{output##*/}}"; then
                PREFLIGHT_OK=0
                break
            fi
        done
    fi
    if [ $PREFLIGHT_OK -eq 1 ]; then
        if [ ${{#outputs[@]}} -eq 0 ] || cp -a -- "${{outputs[@]}}" "$DEST"/; then COPY_OK=1; fi
    fi
    shopt -u dotglob nullglob
fi
if [ $COPY_OK -ne 1 ]; then
    echo "Error: failed to copy results to $DEST"
    echo "Scratch kept for manual recovery: $tdir"
    if [ $EXIT_CODE -eq 0 ]; then exit 1; else exit $EXIT_CODE; fi
fi
cd "$CurrDir" || scratch_error "cannot leave scratch directory after copying results"
if ! rm -rf -- "$tdir"; then
    echo "Error: scratch cleanup incomplete; inspect retained path: $tdir"
    exit 1
fi
if [ $EXIT_CODE -eq 0 ]; then
    echo "Success: results copied to $DEST"
else
    echo "Failed: results copied to $DEST"
fi
echo "=== Complete: $(date) ==="
exit $EXIT_CODE
"""
    )
