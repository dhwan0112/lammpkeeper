# REV-TEST-6: same-tick rewrite of a dump source

## Cause

`DumpReader._signature` was (st_dev, st_ino, st_size, st_mtime_ns, st_ctime_ns). Kernels with coarse timestamps (planck, Fedora kernel 5.9.16) give two writes inside one tick the same mtime and ctime. A same-size in-place rewrite then kept the whole signature, so an index built for the old content was accepted for the new content. Measured 2026-12-17 on planck: the stale-source test failed in 87 of 200 native repetitions; a 4096-byte rewrite probe kept the stat tuple in 191 of 200 cases. Kramers (kernel 7.0) does not show it. This is a correctness issue (a silent wrong answer), not only a flaky test.

## Design

The racy-git rule. A signature records whether the file mtime was within `_RACY_MARGIN_NS` (2 s) of the time of recording. A racy signature carries a blake2b digest of the whole file (streamed, 1 MiB chunks); a non-racy one carries None. Freshness checks (`_check_source`, `_check_stream_source`) call `_signature(stored)`: when the stored signature is racy and the stat tuple still matches, the digest is recomputed and a difference is reported with the existing "source changed" message. Index compatibility compares two snapshots directly, so a racy old index and a fresh reader's digest differ and the existing "index source" error fires. Upgrade: when a check finds the stat tuple and digest unchanged and the clock is past mtime + margin, the reader replaces its signature by the non-racy form (digest None), so later checks cost one stat. The reader keeps the original racy signature (`_racy_signature`) so indexes built while racy are still accepted after the upgrade; a rewrite before the upgrade changes the digest and is rejected, and the signature stays racy. Public signatures are unchanged; `_source_signature` is still an opaque tuple.

## Rejected alternatives

- Only changing the test (sleep or forced mtime): leaves the silent wrong answer for real users.
- Always hashing: reads every dump multiple GB at each snapshot and check.
- Comparing a head/tail sample: a same-size rewrite in the middle is missed.
- Raising the stat granularity assumption globally (rejecting any file younger than the margin): breaks reading live or just written dumps.

## Verification

`tests/test_same_tick_rewrite.py` restores mtime and atime with `os.utime`, pins ctime by wrapping `os.stat` for the one path, and checks: stale index rejected (fresh reader and original reader), unchanged racy source accepted, an hour-old source never calls `_content_digest`. Before the fix 2 of 3 failed (stale index accepted; the missing helper), after it 3 of 3 pass; the upgrade tests (hash once after the margin, keep hashing inside it, rewrite before upgrade detected) bring the module to 6 tests, all passing. test_triclinic_io, test_dump_reader, test_stream_mutation, test_audit_parsers, test_parser_edges, test_dump_step_order, test_dump_units_time, test_dump_whitespace and test_stale_cache pass on kramers; test_triclinic_io passes with LKPR_NO_NATIVE=1 and in 100 repetitions.

## Limits

- A forged mtime older than the margin with a rewrite after indexing is not detected (as before).
- A racy source is re-read in full on every check until the first check made after mtime + 2 s; one full read happens at that check and later checks only stat.
- A same-tick rewrite after the upgrade that also preserves mtime is not detected (same as a forged mtime).
- The rule assumes the file clock and time.time_ns agree within the margin (network filesystems with skew may hash more or less often).
- The planck repetition of the original test after the fix has not been run.
