#!/usr/bin/env bash
# verify-lkpr: doctor + tests + one-shot post (+ prep smoke in full mode).
# Usage: verify.sh [quick|full]      Evidence: $LKPR_VERIFY_DIR (default ~/.cache/lkpr-verify)
set -uo pipefail

MODE="${1:-quick}"
case "$MODE" in quick|full) ;; *) echo "usage: $0 [quick|full]" >&2; exit 2 ;; esac

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
cd "$ROOT" || exit 2
PY="${PYTHON:-python3}"
# Import from this checkout even when the package is not pip-installed.
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
FIXTURE="$ROOT/tests/fixtures/ace_examples/regular_MD/traj.dump"
WATER_DIR="$ROOT/tests/fixtures/spce_water"

SHA="$(git rev-parse --short HEAD 2>/dev/null || echo nogit)"
EVID_ROOT="${LKPR_VERIFY_DIR:-$HOME/.cache/lkpr-verify}"
STAMP="$(date +%Y%m%dT%H%M%S)"
# Each run owns a unique evidence directory. The first run keeps
# <stamp>-<sha>-<mode>. On collision, try <stamp>-<n>-<sha>-<mode> for
# n = 2, 3, ... so the name still matches the glob *-<sha>-<mode>.
# Existing evidence is never reused, overwritten or removed.
# Plain mkdir is not a safe lock: uutils mkdir 0.8.0 (measured on this host)
# can report success to two concurrent callers. A claim file made with
# noclobber (O_EXCL) is atomic, so it decides the owner of each name.
mkdir -p "$EVID_ROOT/.claims" || { echo "cannot create evidence root $EVID_ROOT" >&2; exit 2; }
EVID=""
n=1
while [ "$n" -le 1000 ]; do
  if [ "$n" -eq 1 ]; then name="$STAMP-$SHA-$MODE"; else name="$STAMP-$n-$SHA-$MODE"; fi
  cand="$EVID_ROOT/$name"
  # Skip a name that already exists, such as evidence from an older run.
  if [ ! -e "$cand" ] && ( set -C; : > "$EVID_ROOT/.claims/$name" ) 2>/dev/null; then
    # This run won the claim. A failing mkdir now is a real error.
    mkdir "$cand" || { echo "cannot create evidence dir $cand" >&2; exit 2; }
    EVID="$cand"; break
  fi
  # An unwritable claims dir fails every attempt; report it at once.
  [ -w "$EVID_ROOT/.claims" ] || { echo "cannot write claims in $EVID_ROOT/.claims" >&2; exit 2; }
  n=$((n+1))
done
# Every name was taken: fail visibly instead of reusing one.
[ -n "$EVID" ] || { echo "no free evidence dir under $EVID_ROOT for $STAMP-$SHA-$MODE" >&2; exit 2; }
# Without -e, an unchecked failed mktemp would leave HOME empty and turn
# "$WORK/post_out" into "/post_out". Refuse to start any isolated work unless
# both directories exist; the evidence directory survives with a FAIL line.
TMPHOME=""; WORK=""
cleanup() { [ -z "$TMPHOME" ] || rm -rf "$TMPHOME"; [ -z "$WORK" ] || rm -rf "$WORK"; }
trap cleanup EXIT
setup_fail() {
  echo "FAIL setup — $1" >&2
  echo "FAIL setup — $1" > "$EVID/summary.txt" 2>/dev/null || true
  exit 2
}
TMPHOME="$(mktemp -d)" && [ -d "$TMPHOME" ] \
  || { TMPHOME=""; setup_fail "mktemp failed to create temporary HOME directory"; }
# If this second call fails, cleanup (via the EXIT trap) removes TMPHOME.
WORK="$(mktemp -d)" && [ -d "$WORK" ] \
  || { WORK=""; setup_fail "mktemp failed to create temporary work directory"; }
# Own only these disposable paths. Evidence is outside them and must survive
# normal completion and failure so a failed verification can be investigated.
export HOME="$TMPHOME" LKPR_NO_HISTORY=1
export MPLCONFIGDIR="$TMPHOME/matplotlib"
declare -a RESULTS=()
# Keep machine-detectable PASS/FAIL/SKIP prefixes; only FAIL controls the exit
# status, while SKIP remains explicit evidence of an unverified optional path.
record() { RESULTS+=("$1 $2${3:+ — $3}"); }   # STATUS STEP NOTE
# Evidence that cannot be written or retained is a verification failure: a
# PASS without its proof must not exit zero (REV-VERIFY-3).
evidence_fail() { record FAIL evidence "$1"; echo "FAIL evidence — $1" >&2; }
: > "$EVID/outputs.txt" || evidence_fail "cannot create outputs.txt"

# ── Doctor ──────────────────────────────────────────────────────────────
if ! {
  echo "mode: $MODE"; echo "root: $ROOT"
  echo "git: $(git rev-parse --abbrev-ref HEAD 2>/dev/null) @ $SHA"
  echo "dirty files: $(git status --porcelain 2>/dev/null | wc -l)"
  "$PY" --version
  for m in numpy scipy ase matplotlib pandas MDAnalysis rich; do
    "$PY" -c "import $m; print('  ok  $m', getattr($m,'__version__',''))" 2>/dev/null \
      || echo "  MISSING $m"
  done
  { ls lammpkeeper/post/_dumpparse*.so >/dev/null 2>&1 || ls lammps_post/_dumpparse*.so >/dev/null 2>&1; } && echo "  native parser: present" \
      || echo "  native parser: absent (NumPy fallback)"
  [ -f "$FIXTURE" ] && echo "  fixture: present" || echo "  fixture: MISSING"
  [ -f "$WATER_DIR/in.spce" ] && [ -f "$WATER_DIR/data.spce" ] && [ -f "$WATER_DIR/traj.dump" ] \
    && echo "  water fixture: present" || echo "  water fixture: MISSING"
} > "$EVID/doctor.txt" 2>&1; then
  # The group's status is that of its last command, so a failed redirect shows here.
  evidence_fail "cannot write doctor.txt"
fi
cat "$EVID/doctor.txt" 2>/dev/null
# Probe the selected interpreter, not a different environment's installed
# package list. An import failure disables only the optional drive step.
have() { "$PY" -c "import $1" 2>/dev/null; }

# ── Tests ───────────────────────────────────────────────────────────────
if [ "$MODE" = full ]; then SLOW=1; else SLOW=0; fi
if HOME="$TMPHOME" LKPR_SLOW="$SLOW" "$PY" tests/run.py > "$EVID/tests.log" 2>&1 \
   && grep -qE '^[1-9][0-9]* passed, 0 failed, [0-9]+ skipped$' "$EVID/tests.log"; then
  record PASS tests "$(tail -n 1 "$EVID/tests.log")"
else
  record FAIL tests "$(tail -n 1 "$EVID/tests.log")"
fi
# Surface the runner's own SKIP lines (TEST-1): they name each skipped test
# and its reason. Do not guess from missing dependencies — a missing module
# only matters if a test actually skipped because of it, and the runner
# already says so. No SKIP lines means nothing was skipped.
while IFS= read -r line; do
  record SKIP "${line#SKIP }" ""
done < <(grep '^SKIP ' "$EVID/tests.log" || true)

FEO_STATUS=SKIP
WATER_STATUS=SKIP

# ── Drive: post one-shot + persisted analysis evidence on the fixture ────
if [ -f "$FIXTURE" ]; then
  # Full mode checks every expected plot; without matplotlib that check is a
  # named SKIP, never a silent omission.
  PLOT=()
  if [ "$MODE" = full ]; then
    if have matplotlib; then
      PLOT=(--plot all)
    else
      record SKIP plots "matplotlib not installed; plot all not run"
    fi
  fi
  post_bad=0
  if ! (cd "$WORK" && HOME="$TMPHOME" "$PY" -m lammpkeeper post --dump "$FIXTURE" \
        --analyze all ${PLOT[@]+"${PLOT[@]}"} --output "$WORK/post_out" < /dev/null) > "$EVID/post.log" 2>&1; then
    post_bad=1
  fi
  # Quick mode also needs persisted proof that every expected analysis ran.
  printf 'analyze all\nexport summary "%s/post_out/summary.txt"\n' "$WORK" > "$WORK/post.commands"
  if ! (cd "$WORK" && HOME="$TMPHOME" "$PY" -m lammpkeeper post --dump "$FIXTURE" \
        --batch "$WORK/post.commands" --output "$WORK/post_out" < /dev/null) > "$EVID/post-batch.log" 2>&1; then
    post_bad=1
  fi
  # Structure is generated on-demand by plot all, not by dump-only analyze all.
  for required in density_all spin dissociation penetration penetration_trend oar; do
    grep -qFx -- "--- $required ---" "$WORK/post_out/summary.txt" 2>/dev/null || post_bad=1
  done
  for required in msd rdf; do
    grep -qF -- "--- ${required}_" "$WORK/post_out/summary.txt" 2>/dev/null || post_bad=1
  done
  if [ ${#PLOT[@]} -gt 0 ]; then
    # Presence/size is a smoke gate, not image decoding or numerical validation.
    for required in density_profile msd_Fe o2_dissociation oar penetration penetration_trend rdf_Fe_O snapshots spin_evolution structure; do
      [ -s "$WORK/post_out/$required.png" ] || { echo "Missing/empty plot: $required.png" >> "$EVID/post.log"; post_bad=1; }
    done
  fi
  if [ "$post_bad" = 0 ] && ! grep -qiE 'Traceback|Error:|Analysis failed' "$EVID/post.log" "$EVID/post-batch.log"; then
    record PASS post "analyze all${PLOT:+ + plot all}; required analyses persisted"
    FEO_STATUS=PASS
  else
    FEO_STATUS=FAIL
    record FAIL post "missing analyses/plots or command failure; see post.log and post-batch.log"
  fi
  if [ -f "$WORK/post_out/summary.txt" ]; then
    # A partial copy would look like retained evidence; remove it on failure.
    cp "$WORK/post_out/summary.txt" "$EVID/post-summary.txt" \
      || { rm -f "$EVID/post-summary.txt"; evidence_fail "could not retain post-summary.txt in evidence dir"; }
  else
    # post ran, so the analysis summary must exist to be retained.
    evidence_fail "post ran but produced no summary.txt; post-summary.txt not retained"
  fi
  # find exits nonzero when post_out is absent (a post failure reported above);
  # tolerate that so only a real write failure counts as evidence loss.
  { find "$WORK/post_out" -type f 2>/dev/null || true; } | sed "s|$WORK/||" | sort > "$EVID/outputs.txt" \
    || evidence_fail "cannot write outputs.txt"
  # outputs.txt inventories disposable artifacts; only logs and the copied
  # analysis summary survive cleanup, not the plots or generated preparation.
else
  FEO_STATUS=FAIL
  echo "FAIL post — fixture missing: $FIXTURE" >&2
  record FAIL post "fixture missing: $FIXTURE; the Fe-O post drive did not run"
fi

# ── Drive: prep smoke (full mode, needs ASE) ────────────────────────────
if [ "$MODE" = full ]; then
  if have ase; then
    if (cd "$WORK" && HOME="$TMPHOME" "$PY" -m lammpkeeper prep --ff ace --temp 800 --o2 4 \
          --slab 4x4x8 --write "$WORK/prep_out" < /dev/null) > "$EVID/prep.log" 2>&1; then
      bad=0; n=0
      while IFS= read -r s; do
        n=$((n+1)); bash -n "$s" >> "$EVID/prep.log" 2>&1 || bad=1
      done < <(find "$WORK/prep_out" -type f \( -name '*.sh' -o -name '*.pbs' \) 2>/dev/null)
      { find "$WORK/prep_out" -type f 2>/dev/null || true; } | sed "s|$WORK/||" | sort >> "$EVID/outputs.txt" \
        || evidence_fail "cannot append prep outputs to outputs.txt"
      # An exit status of zero is insufficient: writers used to swallow errors.
      for required in ace_oxidation.in lammps_ace.data regions_ace.inc structure.xyz run.sh; do
        [ -s "$WORK/prep_out/$required" ] || { echo "Missing/empty artifact: $required" >> "$EVID/prep.log"; bad=1; }
      done
      # Text heuristic: any 'Error:'/'failed' in the log fails the step. Benign
      # wording can false-fail, which is the safe direction for a gate.
      if [ "$bad" = 0 ] && [ "$n" -gt 0 ] \
         && ! grep -qiE 'Traceback|Error:|failed' "$EVID/prep.log"; then
        record PASS prep "$n job script(s) pass bash -n; required artifacts present"
      else
        record FAIL prep "missing artifacts, reported failure or invalid script; see prep.log"
      fi
    else
      record FAIL prep "see prep.log"
    fi
  else
    record SKIP prep "ASE not installed"
  fi
fi

if [ "$MODE" = full ]; then
  if [ -f "$WATER_DIR/in.spce" ] && [ -f "$WATER_DIR/data.spce" ] && [ -f "$WATER_DIR/traj.dump" ]; then
    WATER_OUT="$WORK/water_out"
    {
      printf 'load input "%s/in.spce"\n' "$WATER_DIR"
      printf 'load data "%s/data.spce"\n' "$WATER_DIR"
      printf 'load dump "%s/traj.dump" --all-columns\n' "$WATER_DIR"
      printf 'analyze rdf O-O\nanalyze msd --species O\n'
      if have matplotlib; then
        printf 'plot rdf O-O\nplot msd O\nplot snapshot\nplot structure\n'
      fi
      if have pandas; then
        printf 'export csv rdf_O-O "%s/rdf_O-O.csv"\nexport csv msd_O "%s/msd_O.csv"\n' "$WATER_OUT" "$WATER_OUT"
      fi
      printf 'export summary "%s/summary.txt"\n' "$WATER_OUT"
    } > "$WORK/water.commands"
    water_bad=0
    if ! (cd "$WORK" && HOME="$TMPHOME" "$PY" -m lammpkeeper post \
          --batch "$WORK/water.commands" --output "$WATER_OUT" < /dev/null) > "$EVID/water-post.log" 2>&1; then
      water_bad=1
    fi
    for required in rdf_O-O msd_O; do
      grep -qFx -- "--- $required ---" "$WATER_OUT/summary.txt" 2>/dev/null \
        || { echo "Missing water analysis: $required" >> "$EVID/water-post.log"; water_bad=1; }
    done
    if have matplotlib; then
      for required in rdf_O_O msd_O snapshots structure; do
        [ -s "$WATER_OUT/$required.png" ] \
          || { echo "Missing/empty water plot: $required.png" >> "$EVID/water-post.log"; water_bad=1; }
      done
    else
      record SKIP water-plots "matplotlib not installed; water plots not run"
    fi
    if have pandas; then
      for required in rdf_O-O.csv msd_O.csv; do
        [ -s "$WATER_OUT/$required" ] \
          || { echo "Missing/empty water export: $required" >> "$EVID/water-post.log"; water_bad=1; }
      done
    else
      record SKIP water-exports "pandas not installed; water csv exports not run"
    fi
    if [ "$water_bad" = 0 ] && ! grep -qiE 'Traceback|Error:|Analysis failed' "$EVID/water-post.log"; then
      record PASS water-post "load input+data+dump; RDF O-O and MSD O persisted; plots and exports present"
    else
      water_bad=1
      record FAIL water-post "missing analyses/plots/exports or command failure; see water-post.log"
    fi
    if [ -f "$WATER_OUT/summary.txt" ]; then
      cp "$WATER_OUT/summary.txt" "$EVID/water-summary.txt" \
        || { rm -f "$EVID/water-summary.txt"; evidence_fail "could not retain water-summary.txt in evidence dir"; }
    else
      evidence_fail "water post produced no summary.txt; water-summary.txt not retained"
    fi
    { find "$WATER_OUT" -type f 2>/dev/null || true; } | sed "s|$WORK/||" | sort >> "$EVID/outputs.txt" \
      || evidence_fail "cannot append water outputs to outputs.txt"
    if (cd "$WORK" && HOME="$TMPHOME" "$PY" "$ROOT/.cursor/skills/verify-lkpr/scripts/water_molecules.py" "$WATER_DIR" \
          < /dev/null) > "$EVID/water-molecules.log" 2>&1; then
      record PASS water-molecules "216 molecules of 1 O + 2 H on every frame, matching the dump mol column"
    else
      water_bad=1
      record FAIL water-molecules "see water-molecules.log"
    fi
    if [ "$water_bad" = 0 ]; then WATER_STATUS=PASS; else WATER_STATUS=FAIL; fi
    record SKIP water-domain-analyses "OAR, penetration, charge, spin and O2 dissociation are Fe-O domain analyses: not applicable to the generic water system"
  else
    record SKIP water "SPC/E water fixture missing"
  fi
else
  record SKIP water "SPC/E water reference runs in full mode only"
fi

# ── Evidence summary ────────────────────────────────────────────────────
# Decide the exit status from the in-memory results, never by re-reading
# summary.txt: an unwritable or truncated file must not turn FAIL into exit 0.
STATUS=0
for r in "${RESULTS[@]+"${RESULTS[@]}"}"; do
  case "$r" in FAIL*) STATUS=1 ;; esac
done
if ! printf '%s\n' "${RESULTS[@]+"${RESULTS[@]}"}" | tee "$EVID/summary.txt"; then
  echo "FAIL evidence — cannot write summary.txt" >&2
  STATUS=1
fi
{
  echo "fe_oxidation (ace_examples/regular_MD): $FEO_STATUS"
  echo "spce_water: $WATER_STATUS"
} > "$EVID/systems.txt" || { echo "FAIL evidence — cannot write systems.txt" >&2; STATUS=1; }
cat "$EVID/systems.txt" 2>/dev/null
echo "evidence: $EVID"
exit "$STATUS"
