# REV-TEST-1: proven image ranges for the brute-force test oracles

## Scope

Review finding F-CORE-2 (REVIEW-20261028): the test oracles that enumerate
periodic images in a finite cube justified the cube by checking that the
optimum was not on its edge. That is not a completeness argument: for rows
`(1,0,0), (9,1,0), (0,0,1)` and displacement `(0, 0.6, 0)` the best image
inside `[-7, 7]^3` has squared norm 0.36 and sits inside the cube, while the
image `(-9, 1, 0)` outside it gives 0.16. Test-only item; production code is
unchanged and is not used as its own oracle.

## Bound

Let `B` hold the periodic lattice rows (full row rank), `D = pinv(B)` their dual
columns, `delta` a displacement and `d = delta - n B` any candidate image the
oracle found. The optimum `n*` satisfies `|d*_par| <= |d_par| = rho`, because the
component of `delta` perpendicular to the span of `B` is the same for every
image. From `n* B = delta_par - d*_par` and `n*_j = (n* B) . D_j`:

    n*_j  in  [ delta . D_j - rho |D_j| ,  delta . D_j + rho |D_j| ]

(Cauchy-Schwarz on `d*_par . D_j`). The interval only needs a feasible candidate,
so using the oracle's own best image is not circular: if the cube missed the
true optimum, the found image still bounds it, the interval still contains
`n*`, and the cube fails the check. For "all lattice vectors shorter than R"
(shell counts, the shortest-vector oracle) the same bound with `delta = 0` and
`rho = R` applies.

`tests/_image_bounds.py` computes these intervals with NumPy only (a relative
slack of 1e-9 against rounding) and `assert_minimum_image_covered` /
`assert_lattice_ball_covered` fail with the needed and the enumerated ranges.

## Oracles changed

| Oracle | Range | Check |
|---|---|---|
| `test_box_geometry._cartesian_oracle` | caller's `reach` (7, 12) | minimum-image intervals for every displacement; the interior check and its docstring, which said it was no proof, are removed |
| `test_box_geometry` rank-two exact oracle | `[-4, 4]^2` | intervals with the known translation as candidate; the 1e8 perpendicular component does not widen them |
| `test_triclinic_analysis._image` | `[-8, 8]` per periodic axis | minimum-image intervals; the docstring that called the range case-specific is removed |
| `test_rdf_cutoff._brute_radius` | `[-6, 6]` | lattice ball of the shortest vector found |
| `test_rdf_cutoff` periodic pair oracle | `[-2, 2]^3` | lattice ball of radius `r_max` plus the largest pair separation |
| `test_reference_images` cubic shell table | `[-4, 4]^3` | lattice ball of radius `r_max` |

Not changed: `test_reference_images._brute_force_counts` already derives its
reach from the plane spacing (`ceil(r_max / w) + 1`), which is a proof;
`test_audit_prep`'s `[-1, 1]` lateral images in an orthogonal box are separable
per axis with `|delta_j| < L_j`, so one image each way is enough.

## Verification

`tests/test_image_bounds.py` (6 tests): the F-CORE-2 cell rejects the 7-cube
and accepts the 12-cube with the true optimum `(-9, 1, 0)`; for 40 random skewed
cells and 25 shortest-vector cases every optimum found in a cube larger than
the bound lies inside the intervals; a perpendicular component leaves the
intervals unchanged; non-periodic axes get none; dependent rows raise. With the
checks in place, `test_box_geometry`, `test_triclinic_analysis`,
`test_rdf_cutoff`, `test_reference_images` and the new module pass (50 tests),
so every existing range is now proven sufficient.
