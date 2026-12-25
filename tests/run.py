"""Dependency-free test runner: `python tests/run.py`.

Runs every callable `test_*` name in the explicitly registered modules below,
without requiring pytest. New modules must be added to MODULES; this runner
intentionally does not claim automatic filesystem discovery. Pytest can discover
the same files independently when installed. Set LKPR_SLOW=1 to include slower
RDF/MSD regressions and the independent fixture RDF oracle. Tests are ordinary
zero-argument callables: this runner does not implement pytest fixtures, plugins
or parameterization. A passing count certifies only the registered checks that
actually ran, not every optional integration or physical model.
"""

import os
import sys
import importlib
import traceback

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
if TESTS_DIR not in sys.path:
    sys.path.insert(0, TESTS_DIR)

from _util import Skip  # noqa: E402

MODULES = [
    'test_mapping',
    'test_display',
    'test_lkpr_cli',
    'test_fair_comparison',
    'test_regression_numeric',
    'test_parse_log_merge',
    'test_dump_reader',
    'test_engine',
    'test_periodicity',
    'test_skip_reporting',
    'test_history',
    'test_job_script_safety',
    'test_msd',
    'test_species_selection',
    'test_species_plot_labels',
    'test_gen4_domain_pack',
    'test_gen9_layout',
    'test_molecules',
    'test_rdf_reference_pair',
    'test_plot_species_threshold',
    'test_symop_grammar',
    'test_reference_images',
    'test_cell_validation',
    'test_o2_periodicity',
    'test_o2_pairing',
    'test_audit_analysis',
    'test_audit_parsers',
    'test_audit_workflow',
    'test_audit_prep',
    'test_audit_references_plots',
    'test_audit_verifier',
    'test_audit_rdf_oracle',
    'test_audit_integration',
    'test_slab_reference',
    'test_species_map',
    'test_audit_b_analysis_p3',
    'test_species_metadata',
    'test_species_session',
    'test_box_model',
    'test_box_geometry',
    'test_triclinic_io',
    'test_same_tick_rewrite',
    'test_triclinic_analysis',
    'test_triclinic_session',
    'test_log_integrity',
    'test_cif_occupancy',
    'test_copyback_safety',
    'test_execution_contract',
    'test_jobs',
    'test_jobs_child_path',
    'test_charge_integrity',
    'test_charge_integrity_session',
    'test_charge_region',
    'test_density_options',
    'test_analysis_params',
    'test_nonfinite_z',
    'test_session_overrides',
    'test_spin_species',
    'test_rdf_precision',
    'test_dump_comment_tokens',
    'test_boundary_flags',
    'test_stale_cache',
    'test_rust_cli',
    'test_run_metadata',
    'test_session_metadata',
    'test_input_math',
    'test_rdf_cutoff',
    'test_rdf_box_pbc',
    'test_verify_refs',
    'test_output_failures',
    'test_cli_flags',
    'test_parser_edges',
    'test_stream_mutation',
    'test_row_width',
    'test_thermo_steps',
    'test_pair_coeff_mapping',
    'test_rdf_extreme_wrap',
    'test_recipe_alias',
    'test_prep_masses',
    'test_prep_audit_p3',
    'test_prep_batch_flags',
    'test_wrap_face',
    'test_wrap_nonperiodic',
    'test_empty_mask',
    'test_verify_native_doctor',
    'test_dump_whitespace',
    'test_dump_units_time',
    'test_dump_step_order',
    'test_z_range_prompt',
    'test_check_tool',
    'test_dt_provenance',
    'test_log_timestep',
    'test_msd_comoving',
    'test_type_mass_mismatch',
    'test_staged_input_links',
    'test_job_signals',
    'test_image_bounds',
    'test_export_provenance',
    'test_overwrite_notice',
    'test_runlog_link',
    'test_exclusive_claim',
    'test_boundary_protocol',
    'test_o2_endpoints',
    'test_ace_seeds',
    'test_ace_dump_junction',
    'test_prep_baseline',
    'test_prep_recipe',
    'test_prep_cli_recipe',
    'test_prep_manifest',
    'test_prep_generic_md',
    'test_site_baseline',
    'test_site_profiles',
    'test_jobscript',
    'test_site_adapter',
    'test_site_selection',
    'test_site_failure_injection',
    'test_run_labels',
    'test_forcefield_registry',
    'test_presets_view',
    'test_templates_registry',
    'test_prep_o2_oracle',
    'test_prep_placement',
    'test_prep_structure',
    'test_builder_parity',
    'test_cif_case_seam',
    'test_batch_recipes',
    'test_guess_warning',
    'test_spce_water_reference',
    'test_fs_conversion',
    'test_io_p3',
    'test_shell_exit_status',
    'test_runner_baseexception',
    'test_main_import_guard',
    'test_exec_input_guards',
    'test_native_build_script',
    'test_verify_evidence_dirs',
]


def main():
    """Run registered checks deterministically and return nonzero on any failure.

    Skip is a distinct outcome, never a pass. Import failures remain visible
    outside the per-test catch so an unavailable or broken test module cannot
    silently disappear from the suite's reported coverage.
    """
    passed = failed = skipped = 0
    for modname in MODULES:
        mod = importlib.import_module(modname)
        for name in sorted(dir(mod)):
            if not name.startswith('test_'):
                continue
            fn = getattr(mod, name)
            if not callable(fn):
                continue
            # Tests use ordinary zero-argument callables so pytest is optional;
            # traceback evidence is retained rather than aborting after one bug.
            try:
                fn()
                print(f'PASS {modname}.{name}')
                passed += 1
            except Skip as e:
                print(f'SKIP {modname}.{name}: {e}')
                skipped += 1
            except KeyboardInterrupt:
                print(f'INTERRUPTED {modname}.{name}')
                failed += 1
                print(f'\n{passed} passed, {failed} failed, {skipped} skipped')
                return 130
            except BaseException:
                print(f'FAIL {modname}.{name}')
                traceback.print_exc()
                failed += 1
    print(f'\n{passed} passed, {failed} failed, {skipped} skipped')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
