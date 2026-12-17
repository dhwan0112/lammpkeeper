# REV-ANALYSIS-12: a loaded log's timestep as session dt_fs evidence

Status: implemented on branch `fix/rev-analysis-12-log-timestep`, not committed or pushed.
Source: follow-up of REV-ANALYSIS-10 (AUDIT-20261104 B-2, issue draft 1 option a); approved as a new item under the accepted ADR-0005, ADR unchanged.

## Scope

After REV-ANALYSIS-10 a dump-only session labels its dt as guessed (0.25 fs for ACE) even when the user also loaded the run's own log, which echoes `units metal` and `timestep 0.001`. `parse_log` already derived `dt_fs` but it stayed in `log_data` and was only used by thermo plots. Now it is session evidence.

Out of scope: log units becoming session units (the unit guess is untouched), per-segment timelines for variable timesteps, dump timestep versus log timestep checks, any ADR edit.

## ADR-0005 clauses relied on

- Units and time: dt_fs only when units and timestep are established, finite and positive; variable or multiple differing timesteps are never one guessed dt_fs; a heuristic must not replace a declared timestep.
- Session and public interface: sources go through candidate resolution; a rejected candidate keeps the previous session and diagnoses the conflict (do_load already restores `__dict__` on any exception).
- Explicit evidence: log data is explicit evidence when echoed (units and numeric `timestep` commands).

## Design

- `parse_log` also returns `timestep` (native units, None unless numeric and unambiguous). Changing timesteps and mixed units still raise inside the parser, so such a load is rejected as before.
- `SessionState.log_dt_field()` builds the explicit dt field (source = log path, note `log <path>: units U, timestep T`) or None; `log_dt_rejection()` gives the reason when a log contributes nothing.
- `effective_metadata` applies the log after the input/dump/heuristic resolution: explicit units that differ from the log raise; an already explicit dt (input, or input timestep with dump ITEM: UNITS) that differs by `np.isclose` raises, equal keeps the input field; otherwise the log field replaces the dt (including a heuristic guess or an unresolved partial declaration, since log supplies both units and timestep). Manual overrides are applied afterwards as before.
- Shell: `load log` and `unload log` call `_publish_metadata()` inside the existing transaction, so a conflict rolls back the whole load (log, caches). A log that contributes nothing prints `Log timestep not used as session dt_fs: <reason>`. Because every source load recomputes metadata from the session, load order cannot change the result. Input loaded after a conflicting log is rejected by the same check.
- Caches: load and unload clear the cache as `set dt` does.

## Decisions

| Choice | Rejected alternative |
| --- | --- |
| Reject at load, in both orders | Warn only: a wrong time axis would be published; plot-time check only: late, after results are cached |
| Units conflict (log vs explicit input/dump units) also rejects, only when the log would supply dt | Ignore units: a log dt in fs derived from other units than the input would be mislabelled |
| Log fills dt even for partial input declarations (pair_style without timestep) | Keep unresolved: the log establishes units and timestep, which is what the ADR asks for before a dt exists |
| `set dt` not expired by `load log` | Expire: loading a log is not a typed trajectory change and manual intent is documented as winning |
| Add `timestep` to the parse_log result | Re-parse the log or format the note from dt_fs: lossy (1.0 fs vs 0.001) |

## Verification (measured)

- `tests/test_log_timestep.py`: 3 of 12 pass before the change (manual wins, changing-timestep rejection, equal values in all six orders, which hold by construction), 12 of 12 after.
- 14 neighbouring modules: 0 failures, no skips (see BACKLOG row).
- Existing test changed: `test_session_metadata.test_log_input_disagreement_is_diagnosed_in_both_load_orders` expected both sources to load and the conflict to appear only at plot time; it now expects the second load to raise with both sources named and the first source kept. Its docstring was removed because it described the old behaviour.

## Limits

- Session unit_system still comes from the unit guess; only dt_fs uses the log. A ReaxFF-guessed (real) dump with a metal log gets a dt in fs but real-unit energy labels.
- The log may describe a different run than the dump; nothing ties them (as for the thermo plots).
- Slow suite, remote machines and full tests/run.py not run.

## Docstrings removed

The docstrings of `parse_log`, `SessionState.effective_metadata` and `LammpsPostShell._load_source` were deleted under the no-comment rule because the change touched or falsified them (the return schema gained `timestep`; the metadata resolution gained the log layer; the log is no longer metadata-inert). The resolution rules of `effective_metadata` are kept in the section below; the parse_log return schema and the load rules are covered by ADR-0005 and this devlog.

## Metadata resolution rules after this change

The docstring of `SessionState.effective_metadata` was removed because this
change made it incomplete. Its rules, extended by the log layer, are kept here.

- `effective_metadata` returns `(RunMetadata, values)`. The metadata object records
  evidence only (explicit / guessed / unresolved, with sources); `values` holds the
  legacy `forcefield`, `unit_system` and `dt_fs` that feed `ff_info`, with manual
  overrides applied when `with_overrides` is true.
- Fields come from the loaded input first (ADR-0005). An explicit `pair_style`
  always replaces the heuristic force field, including `generic`. The legacy guessed
  dt is allowed only when the input declares none of `pair_style`, `units`,
  `timestep`; any partial explicit declaration leaves dt unresolved unless units
  and timestep give it. Guessed units never turn an explicit timestep into fs.
- A dump written with `dump_modify units yes` declares its unit style explicitly
  (`ITEM: UNITS`). That layer sits between the input and the heuristic: explicit
  input units must match it (ValueError otherwise), it replaces the guessed units,
  and with an explicit input timestep it gives an explicit dt. A guessed dt is
  dropped when the heuristic's unit guess differs from the dump's unit style.
- New log layer (this item): a log with supported units and one numeric timestep
  gives an explicit dt (`log <path>: units …, timestep …`). It replaces a guessed
  or unresolved dt; an explicit dt or explicit units that differ raise
  "Conflicting explicit …" inside the load transaction, so the load that creates
  the conflict is rejected and the previous session stays. `set dt` is applied
  afterwards and still wins.
