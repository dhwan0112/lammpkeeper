import os
import warnings
import numpy as np

from lammpkeeper.post import (
    WONG_PALETTE,
    BAR_TO_GPA,
    ATM_TO_GPA,
    DENSITY_CONVERSION,
    Q_OXIDIZED_E,
)
from lammpkeeper.domains.fe_oxidation.labels import (
    AMORPHOUS_FEO_NOTE,
    AMORPHOUS_FEO_PEAK_A,
    CHARGE_EVOLUTION_TITLE,
    CHARGE_PROFILE_LABEL,
    CHARGE_YLABEL,
    OXIDIZED_COUNT_TITLE,
    OXIDIZED_PERCENT_YLABEL,
    PLOT_FE_ELEMENTS,
    PLOT_FE_LABELS,
    PLOT_O_ELEMENTS,
    PLOT_O_LABELS,
    RDF_BOND_REFERENCES,
    SPECIES_PALETTE_INDEX,
    SPIN_DOWN_COUNT_LABEL,
    SPIN_DOWN_FRACTION_LABEL,
    SPIN_UP_COUNT_LABEL,
    SPIN_UP_FRACTION_LABEL,
    SURFACE_LABEL,
    is_fe_o_pair_label,
    oxidation_rate_title,
    oxidized_count_ylabel,
    oxidized_fraction_title,
    surface_label_with_z,
)
from lammpkeeper.post.display import C, progress_msg
from lammpkeeper.common.display import announce_overwrite

CLR = {
    **{name: WONG_PALETTE[i] for name, i in SPECIES_PALETTE_INDEX.items()},
    'avg': WONG_PALETTE[5],
    'smooth': WONG_PALETTE[0],
    'temp': WONG_PALETTE[6],
    'pe': WONG_PALETTE[5],
    'etotal': WONG_PALETTE[3],
    'press': WONG_PALETTE[7],
    'vol': WONG_PALETTE[2],
    'density': WONG_PALETTE[1],
    'oar': WONG_PALETTE[3],
    'ads': WONG_PALETTE[6],
    'near': WONG_PALETTE[3],
    'frac': WONG_PALETTE[7],
    'o2': WONG_PALETTE[3],
    'diss': WONG_PALETTE[6],
    'up': WONG_PALETTE[5],
    'down': WONG_PALETTE[6],
    'max': WONG_PALETTE[1],
    'oxidized': WONG_PALETTE[3],
}

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    HAS_MPL = True
except ImportError:
    HAS_MPL = False


def _setup_plot_style(theme='default'):
    base = {
        'font.size': 11,
        'axes.labelsize': 12,
        'axes.titlesize': 13,
        'legend.fontsize': 9,
        'figure.dpi': 100,
        'savefig.dpi': 150,
        'axes.prop_cycle': plt.cycler('color', WONG_PALETTE),
    }

    if theme == 'publication':
        base.update(
            {
                'font.family': 'sans-serif',
                'font.sans-serif': ['Arial', 'Helvetica', 'DejaVu Sans'],
                'font.size': 10,
                'axes.labelsize': 11,
                'axes.titlesize': 12,
                'axes.labelweight': 'bold',
                'axes.linewidth': 0.6,
                'axes.grid': False,
                'axes.spines.top': True,
                'axes.spines.right': True,
                'legend.fontsize': 8,
                'legend.framealpha': 1.0,
                'legend.edgecolor': '#CCCCCC',
                'xtick.direction': 'in',
                'ytick.direction': 'in',
                'xtick.major.width': 0.4,
                'ytick.major.width': 0.4,
                'lines.linewidth': 1.2,
                'lines.markersize': 4,
                'savefig.dpi': 300,
                'figure.dpi': 150,
            }
        )
    elif theme == 'presentation':
        base.update(
            {
                'font.size': 14,
                'axes.labelsize': 16,
                'axes.titlesize': 18,
                'axes.labelweight': 'bold',
                'legend.fontsize': 12,
                'lines.linewidth': 2.0,
                'lines.markersize': 6,
                'axes.grid': True,
                'grid.alpha': 0.3,
                'savefig.dpi': 200,
            }
        )
    else:
        base.update(
            {
                'axes.grid': True,
                'grid.alpha': 0.3,
            }
        )

    plt.rcParams.update(base)


if HAS_MPL:
    _setup_plot_style()


_SAVE_FORMAT = 'png'


def _save_fig(fig, outpath, dpi=150, save_format=None):
    global _SAVE_FORMAT
    fmt = save_format or _SAVE_FORMAT

    outdir = os.path.dirname(outpath) if os.path.dirname(outpath) else '.'
    os.makedirs(outdir, exist_ok=True)

    base, _ = os.path.splitext(outpath)

    pdf_path = base + '.pdf'
    svg_path = base + '.svg'

    def save(path, **kwargs):
        with announce_overwrite(path):
            fig.savefig(path, bbox_inches='tight', **kwargs)

    if fmt == 'png':
        save(outpath, dpi=dpi)
        progress_msg(f"Saved: {C.ok(outpath)}")
    elif fmt == 'pdf':
        save(pdf_path)
        progress_msg(f"Saved: {C.ok(pdf_path)}")
    elif fmt == 'svg':
        save(svg_path)
        progress_msg(f"Saved: {C.ok(svg_path)}")
    elif fmt == 'both':
        save(outpath, dpi=dpi)
        save(pdf_path)
        save(svg_path)
        progress_msg(f"Saved: {C.ok(outpath)} + {C.ok(pdf_path)} + {C.ok(svg_path)}")
    else:
        save(outpath, dpi=dpi)
        progress_msg(f"Saved: {C.ok(outpath)}")

    plt.close(fig)


def _require_matplotlib():
    if not HAS_MPL:
        raise RuntimeError(
            'matplotlib is required for requested plotting; install the post extra'
        )


_PLOT_FE_LABELS = PLOT_FE_LABELS
_PLOT_O_LABELS = PLOT_O_LABELS


def resolve_plot_species(atom_types, species=None):
    if all(isinstance(k, int) and not isinstance(k, bool) for k in atom_types):
        rows = [(int(t), str(label), None) for t, label in atom_types.items()]
    else:
        ordered = sorted(atom_types, key=str)
        rows = [(i + 1, str(atom_types[e]), str(e)) for i, e in enumerate(ordered)]
    labels = {t: label for t, label, _element in rows}

    def pick(name, label_set, elements):
        if species is not None and name in species:
            return tuple(sorted(int(t) for t in species[name]))
        return tuple(
            sorted(
                t
                for t, label, element in rows
                if label in label_set or element in elements
            )
        )

    return (
        pick('O', _PLOT_O_LABELS, PLOT_O_ELEMENTS),
        pick('Fe', _PLOT_FE_LABELS, PLOT_FE_ELEMENTS),
        labels,
    )


def _thermo_time(log_data, dt_fs):
    step = np.asarray(log_data['step'], dtype=float)
    if 'elapsed_md_steps' in log_data and log_data['elapsed_md_steps'] is None:
        raise ValueError(
            'Optimizer-only thermo has no elapsed MD timeline; plot iterations separately'
        )
    if 'time_ps' in log_data:
        time = np.asarray(log_data['time_ps'], dtype=float)
    else:
        if (
            log_data.get('timeline_valid') is False
            and 'elapsed_md_steps' not in log_data
        ):
            raise ValueError(
                'Ambiguous thermo timeline: elapsed MD steps or explicit time_ps required'
            )
        increments = np.asarray(log_data.get('elapsed_md_steps', step), dtype=float)
        if dt_fs is None:
            warnings.warn(
                'Thermo timestep unknown: assuming 1 fs for the time axis; '
                'supply confirmed dt_fs',
                RuntimeWarning,
                stacklevel=3,
            )
            dt_fs = 1.0
        if not np.isfinite(dt_fs) or dt_fs <= 0:
            raise ValueError('Thermo dt_fs must be finite and positive')
        time = increments * dt_fs / 1000.0
    if (
        time.shape != step.shape
        or not np.all(np.isfinite(time))
        or np.any(np.diff(time) < 0)
    ):
        raise ValueError(
            'Thermo MD time must be finite, aligned with rows and nondecreasing'
        )
    return time


def _pressure_scale(unit_system, pressure_unit):
    native_gpa = {'metal': BAR_TO_GPA, 'real': ATM_TO_GPA}
    if unit_system not in native_gpa:
        raise ValueError(f'Unsupported LAMMPS pressure units style: {unit_system!r}')
    display = pressure_unit.lower()
    if display not in ('bar', 'gpa'):
        raise ValueError(f'Unsupported pressure display unit: {pressure_unit!r}')
    return (
        native_gpa[unit_system] / (BAR_TO_GPA if display == 'bar' else 1.0),
        'bar' if display == 'bar' else 'GPa',
    )


def _slab_volume_scale(log_data, slab_z_range, n_frames):
    bounds = np.asarray(slab_z_range, dtype=float)
    if (
        bounds.shape != (2,)
        or not np.all(np.isfinite(bounds))
        or bounds[1] <= bounds[0]
    ):
        raise ValueError('slab_z_range must be finite (z_lo, z_hi) with z_hi > z_lo')
    thickness = bounds[1] - bounds[0]
    try:
        lz = np.asarray(log_data.get('lz', []), dtype=float)
        if lz.shape != (n_frames,) or not np.all(np.isfinite(lz)):
            raise ValueError('lz must contain one finite box height per thermo sample')
        if np.any(lz <= 0) or np.any(lz < thickness):
            raise ValueError(
                'lz must be positive and at least the chosen slab thickness'
            )
        for key in ('lx', 'ly', 'vol'):
            if key in log_data:
                values = np.asarray(log_data[key], dtype=float)
                if (
                    values.shape != (n_frames,)
                    or not np.all(np.isfinite(values))
                    or np.any(values <= 0)
                ):
                    raise ValueError(
                        f'{key} must contain positive finite per-frame values'
                    )
        if all(key in log_data for key in ('lx', 'ly', 'vol')):
            if not np.allclose(
                np.asarray(log_data['lx']) * np.asarray(log_data['ly']) * lz,
                log_data['vol'],
                rtol=1e-4,
                atol=1e-8,
            ):
                raise ValueError('lx*ly*lz does not match the supplied box volume')
        return lz / thickness
    except (TypeError, ValueError) as exc:
        warnings.warn(
            f'Slab pressure left uncorrected: {exc}', RuntimeWarning, stacklevel=3
        )
        return None


def plot_thermo(
    log_data,
    output_dir,
    dpi=150,
    dt_fs=None,
    pressure_unit='bar',
    total_mass_amu=None,
    figsize=None,
    slab_z_range=None,
    unit_system='metal',
):
    _require_matplotlib()
    if log_data is None:
        return

    d = log_data
    step = d.get('step', np.array([]))
    if len(step) == 0:
        return

    t = _thermo_time(d, dt_fs)

    has_vol = 'vol' in d and len(d['vol']) == len(step)
    has_density = has_vol and total_mass_amu is not None and total_mass_amu > 0
    has_stress = all(k in d and len(d[k]) == len(step) for k in ('pxx', 'pyy', 'pzz'))

    if 'press' not in d and has_stress:
        d['press'] = (d['pxx'] + d['pyy'] + d['pzz']) / 3.0

    n_panels = 4 + int(has_stress) + int(has_vol) + int(has_density)
    if n_panels <= 4:
        nrows, ncols = 2, 2
    elif n_panels <= 6:
        nrows, ncols = 2, 3
    else:
        nrows, ncols = 3, 3

    if figsize is None:
        figsize = (7 * ncols, 5 * nrows)

    fig, axes = plt.subplots(nrows, ncols, figsize=figsize)
    fig.suptitle('Thermodynamic Properties')
    axes_flat = list(axes.flat)

    press_scale, punit = _pressure_scale(unit_system, pressure_unit)
    press_label = f'Pressure ({punit})'

    energy_unit = 'kcal/mol' if unit_system == 'real' else 'eV'
    specs = [
        ('temp', 'Temperature (K)', CLR['temp']),
        ('pe', f'Potential Energy ({energy_unit})', CLR['pe']),
        ('etotal', f'Total Energy ({energy_unit})', CLR['etotal']),
        ('press', press_label, CLR['press']),
    ]

    for ax, (key, ylabel, color) in zip(axes_flat, specs):
        if key in d:
            data = d[key] * press_scale if key == 'press' else d[key]
            ax.plot(t, data, color=color, lw=0.5, alpha=0.7)
            w = max(10, len(data) // 100)
            if len(data) > w:
                smooth = np.convolve(data, np.ones(w) / w, mode='valid')
                t_s = t[w // 2 : w // 2 + len(smooth)]
                ax.plot(
                    t_s, smooth, color=CLR['smooth'], lw=1.5, label=f'Avg ({w} pts)'
                )
                ax.legend()
            if key == 'press' and slab_z_range is not None and has_vol:
                z_lo, z_hi = slab_z_range
                ax.set_title(
                    f'(box pressure — slab {z_lo:.0f}-{z_hi:.0f} Å)',
                    fontsize=8,
                    style='italic',
                )
        ax.set_xlabel('Time (ps)')
        ax.set_ylabel(ylabel)

    panel_idx = 4

    if has_stress:
        ax = axes_flat[panel_idx]
        pxx = d['pxx'] * press_scale
        pyy = d['pyy'] * press_scale
        pzz = d['pzz'] * press_scale
        p_in = (pxx + pyy) / 2

        ax.plot(t, pxx, color=CLR['temp'], lw=0.3, alpha=0.4, label='Pxx')
        ax.plot(t, pyy, color=CLR['pe'], lw=0.3, alpha=0.4, label='Pyy')
        ax.plot(t, pzz, color=CLR['etotal'], lw=0.3, alpha=0.4, label='Pzz')

        w = max(10, len(p_in) // 100)
        if len(p_in) > w:
            smooth = np.convolve(p_in, np.ones(w) / w, mode='valid')
            t_s = t[w // 2 : w // 2 + len(smooth)]
            ax.plot(
                t_s,
                smooth,
                color=CLR['smooth'],
                lw=1.5,
                label=f'In-plane avg ({w} pts)',
            )
        ax.set_xlabel('Time (ps)')
        ax.set_ylabel(f'Stress ({press_label.split("(")[1]}')
        ax.legend()
        ax.set_title('Stress Tensor (Pxx, Pyy, Pzz)', fontsize=9)
        panel_idx += 1

    if has_vol:
        ax = axes_flat[panel_idx]
        ax.plot(t, d['vol'], color=CLR['vol'], lw=0.5, alpha=0.7)
        w = max(10, len(d['vol']) // 100)
        if len(d['vol']) > w:
            smooth = np.convolve(d['vol'], np.ones(w) / w, mode='valid')
            t_s = t[w // 2 : w // 2 + len(smooth)]
            ax.plot(t_s, smooth, color=CLR['smooth'], lw=1.5, label=f'Avg ({w} pts)')
            ax.legend()
        ax.set_xlabel('Time (ps)')
        ax.set_ylabel(r'Volume ($\AA^3$)')
        panel_idx += 1

    if has_density:
        ax = axes_flat[panel_idx]
        density = (total_mass_amu * DENSITY_CONVERSION) / d['vol']
        ax.plot(t, density, color=CLR['smooth'], lw=0.5, alpha=0.7)
        w = max(10, len(density) // 100)
        if len(density) > w:
            smooth = np.convolve(density, np.ones(w) / w, mode='valid')
            t_s = t[w // 2 : w // 2 + len(smooth)]
            ax.plot(t_s, smooth, color=CLR['density'], lw=1.5, label=f'Avg ({w} pts)')
            ax.legend()
        ax.set_xlabel('Time (ps)')
        ax.set_ylabel(r'Density ($g/cm^3$)')
        panel_idx += 1

    for idx in range(panel_idx, nrows * ncols):
        axes_flat[idx].set_visible(False)

    plt.tight_layout()
    _save_fig(fig, os.path.join(output_dir, 'thermo.png'), dpi)


def plot_thermostat_summary(
    log_data,
    output_dir,
    dpi=150,
    dt_fs=None,
    pressure_unit='bar',
    figsize=None,
    unit_system='metal',
):
    _require_matplotlib()
    if log_data is None:
        return

    d = log_data
    step = d.get('step', np.array([]))
    if len(step) == 0 or 'temp' not in d:
        return

    t = _thermo_time(d, dt_fs)
    xlabel = 'Time (ps)'

    if figsize is None:
        figsize = (10, 5)

    fig, ax1 = plt.subplots(figsize=figsize)

    ax1.set_xlabel(xlabel)
    ax1.set_ylabel('Temperature (K)', color=CLR['temp'])
    ax1.plot(t, d['temp'], color=CLR['temp'], alpha=0.8, lw=1.0)
    ax1.tick_params(axis='y', labelcolor=CLR['temp'])

    if 'press' in d:
        ax2 = ax1.twinx()
        pscale, punit = _pressure_scale(unit_system, pressure_unit)
        press = d['press'] * pscale
        plabel = f'Pressure ({punit})'
        ax2.set_ylabel(plabel, color=CLR['pe'])
        ax2.plot(t, press, color=CLR['pe'], alpha=0.6, lw=1.0)
        ax2.tick_params(axis='y', labelcolor=CLR['pe'])

    fig.suptitle('Thermostat Summary')
    fig.tight_layout()
    _save_fig(fig, os.path.join(output_dir, 'thermostat_summary.png'), dpi)


def plot_pressure(
    log_data,
    output_dir,
    dpi=150,
    dt_fs=None,
    pressure_unit='bar',
    slab_z_range=None,
    figsize=None,
    unit_system='metal',
):
    if slab_z_range is not None and log_data is not None:
        cell = log_data.get('cell')
        tilted = any(
            np.any(np.asarray(log_data.get(key, 0)) != 0)
            for key in ('tilt', 'tilt_factors', 'xy', 'xz', 'yz')
        )
        if tilted or (cell is not None and not cell.is_orthogonal):
            raise ValueError(
                'Slab pressure normalization is orthogonal-only; '
                'triclinic geometry is unsupported'
            )
    _require_matplotlib()
    if log_data is None:
        return

    d = log_data
    step = d.get('step', np.array([]))
    if len(step) == 0:
        return

    has_stress = all(k in d and len(d[k]) == len(step) for k in ('pxx', 'pyy', 'pzz'))

    if 'press' not in d and has_stress:
        d['press'] = (d['pxx'] + d['pyy'] + d['pzz']) / 3.0

    if 'press' not in d:
        return

    t = _thermo_time(d, dt_fs)

    pscale, punit = _pressure_scale(unit_system, pressure_unit)

    press = d['press'] * pscale

    w = max(10, len(press) // 100)

    if has_stress:
        n_cols = 3 if slab_z_range is not None else 2
        fig, axes = plt.subplots(1, n_cols, figsize=figsize or (6 * n_cols, 5))
        if n_cols == 1:
            axes = [axes]

        pxx = d['pxx'] * pscale
        pyy = d['pyy'] * pscale
        pzz = d['pzz'] * pscale
        p_in = (pxx + pyy) / 2

        ax = axes[0]
        ax.plot(t, pxx, color=CLR['temp'], lw=0.3, alpha=0.3, label='Pxx')
        ax.plot(t, pyy, color=CLR['pe'], lw=0.3, alpha=0.3, label='Pyy')
        ax.plot(t, pzz, color=CLR['etotal'], lw=0.3, alpha=0.3, label='Pzz')
        if len(press) > w:
            for data, clr, lbl in [
                (pxx, CLR['temp'], None),
                (pyy, CLR['pe'], None),
                (pzz, CLR['etotal'], None),
            ]:
                sm = np.convolve(data, np.ones(w) / w, mode='valid')
                ax.plot(t[w // 2 : w // 2 + len(sm)], sm, color=clr, lw=1.2)
        ax.set(
            xlabel='Time (ps)',
            ylabel=f'Stress ({punit})',
            title='(a) Stress Components',
        )
        ax.legend()

        ax = axes[1]
        ax.plot(
            t, p_in, color=CLR['avg'], lw=0.3, alpha=0.4, label='In-plane (Pxx+Pyy)/2'
        )
        ax.plot(t, pzz, color=CLR['press'], lw=0.3, alpha=0.4, label='Normal Pzz')
        if len(press) > w:
            sm_in = np.convolve(p_in, np.ones(w) / w, mode='valid')
            sm_zz = np.convolve(pzz, np.ones(w) / w, mode='valid')
            t_s = t[w // 2 : w // 2 + len(sm_in)]
            ax.plot(
                t_s, sm_in, color=CLR['avg'], lw=1.5, label=f'In-plane avg ({w} pts)'
            )
            ax.plot(t_s, sm_zz, color=CLR['press'], lw=1.5, label=f'Pzz avg ({w} pts)')
            ax.axhline(np.mean(sm_in), color=CLR['avg'], ls=':', alpha=0.5)
            ax.axhline(np.mean(sm_zz), color=CLR['press'], ls=':', alpha=0.5)
        ax.set(
            xlabel='Time (ps)',
            ylabel=f'Pressure ({punit})',
            title='(b) In-plane vs Normal',
        )
        ax.legend()

        if slab_z_range is not None and n_cols == 3:
            ax = axes[2]
            volume_scale = _slab_volume_scale(d, slab_z_range, len(step))
            if volume_scale is not None:
                p_corr = p_in * volume_scale
                label = 'Volume-rescaled in-plane P'
                note = (
                    'Assumes z-aligned slab, full box area,\n'
                    'all box stress assigned to chosen slab;\n'
                    'not a local/material pressure estimate.'
                )
            else:
                p_corr = p_in
                label = 'Uncorrected in-plane box P'
                note = 'No valid Lz/slab volume ratio; includes vacuum.'

            ax.plot(t, p_corr, color=CLR['avg'], lw=0.3, alpha=0.4, label=label)
            ax.text(0.02, 0.98, note, transform=ax.transAxes, va='top', fontsize=7)
            if len(p_corr) > w:
                sm = np.convolve(p_corr, np.ones(w) / w, mode='valid')
                t_s = t[w // 2 : w // 2 + len(sm)]
                ax.plot(t_s, sm, color=CLR['smooth'], lw=1.5, label=f'Avg ({w} pts)')
                mean_val = np.mean(sm)
                ax.axhline(mean_val, color=CLR['smooth'], ls=':', alpha=0.5)
                ax.text(
                    t_s[-1],
                    mean_val,
                    f' {mean_val:.1f} {punit}',
                    va='bottom',
                    fontsize=8,
                    color=CLR['smooth'],
                )
            ax.set(
                xlabel='Time (ps)', ylabel=f'Pressure ({punit})', title=f'(c) {label}'
            )
            ax.legend()

    else:
        n_cols = 2 if slab_z_range is not None else 1
        fig, axes = plt.subplots(1, n_cols, figsize=figsize or (6 * n_cols, 5))
        if n_cols == 1:
            axes = [axes]

        ax = axes[0]
        ax.plot(t, press, color=CLR['press'], lw=0.5, alpha=0.6)
        if len(press) > w:
            sm = np.convolve(press, np.ones(w) / w, mode='valid')
            t_s = t[w // 2 : w // 2 + len(sm)]
            ax.plot(t_s, sm, color=CLR['smooth'], lw=1.5, label=f'Avg ({w} pts)')
            mean_val = np.mean(sm)
            ax.axhline(mean_val, color=CLR['smooth'], ls=':', alpha=0.5)
            ax.text(
                t_s[-1],
                mean_val,
                f' {mean_val:.1f} {punit}',
                va='bottom',
                fontsize=8,
                color=CLR['smooth'],
            )
        ax.set(
            xlabel='Time (ps)', ylabel=f'Pressure ({punit})', title='Total Box Pressure'
        )
        ax.legend()

        if slab_z_range is not None and n_cols == 2:
            warnings.warn(
                'Slab pressure left uncorrected: Pxx/Pyy/Pzz are required '
                'for in-plane volume rescaling',
                RuntimeWarning,
                stacklevel=2,
            )
            ax = axes[1]
            ax.plot(t, press, color=CLR['press'], lw=0.5, alpha=0.6)
            if len(press) > w:
                ax.plot(t_s, sm, color=CLR['smooth'], lw=1.5)
            z_lo, z_hi = slab_z_range
            ax.set(
                xlabel='Time (ps)',
                ylabel=f'Pressure ({punit})',
                title=f'Uncorrected Box P (slab {z_lo:.0f}-{z_hi:.0f} A)',
            )
            ax.text(
                0.05,
                0.95,
                'Note: Box P includes vacuum.\n'
                'Add Pxx/Pyy/Pzz to thermo_style\n'
                'for in-plane pressure analysis.',
                transform=ax.transAxes,
                fontsize=8,
                va='top',
                bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5),
            )

    fig.suptitle('Pressure Analysis')
    plt.tight_layout()
    _save_fig(fig, os.path.join(output_dir, 'pressure_analysis.png'), dpi)


def _time_label(data):
    basis = data.get('time_basis') if isinstance(data, dict) else None
    if basis and basis.get('source') == 'guessed':
        return f"Time (ps; guessed dt_fs={float(basis['dt_fs']):g} fs)"
    return 'Time (ps)'


def plot_charge_evolution(data, output_dir, dpi=150, normalize=False, figsize=None):
    _require_matplotlib()
    if data is None:
        return

    thr = data.get('q_thr', Q_OXIDIZED_E)
    fig, (a1, a2) = plt.subplots(1, 2, figsize=figsize or (13, 5))
    fig.suptitle(CHARGE_EVOLUTION_TITLE)

    a1.plot(data['time'], data['avg'], color=CLR['avg'], lw=2, label='Average')
    a1.plot(
        data['time'],
        data['max'],
        color=CLR['max'],
        ls='--',
        lw=1,
        alpha=0.6,
        label='Max',
    )
    a1.set(xlabel=_time_label(data), ylabel=CHARGE_YLABEL)
    a1.legend()

    if normalize and 'frac_oxidized' in data:
        a2.plot(data['time'], data['frac_oxidized'] * 100, color=CLR['oxidized'], lw=2)
        a2.set(
            xlabel=_time_label(data),
            ylabel=OXIDIZED_PERCENT_YLABEL,
            title=oxidized_fraction_title(thr),
        )
    else:
        a2.plot(data['time'], data['n_oxidized'], color=CLR['oxidized'], lw=2)
        a2.set(
            xlabel=_time_label(data),
            ylabel=oxidized_count_ylabel(thr),
            title=OXIDIZED_COUNT_TITLE,
        )

    plt.tight_layout()
    _save_fig(fig, os.path.join(output_dir, 'charge_evolution.png'), dpi)


def plot_charge_z(
    data, output_dir, dpi=150, normalize=False, z_focus=None, figsize=None
):
    _require_matplotlib()
    if data is None:
        return

    fig, a1 = plt.subplots(figsize=figsize or (8, 6))
    fig.suptitle('z-Direction Charge Distribution')

    m = data['fe_count'] > 0
    a1.scatter(
        data['z'][m],
        data['fe_charge'][m],
        c=CLR['Fe'],
        s=25,
        alpha=0.7,
        label=CHARGE_PROFILE_LABEL,
    )
    a1.set(xlabel=r'$z$ (Å)', ylabel=CHARGE_YLABEL)

    a2 = a1.twinx()
    if normalize:
        total_o = data['o_count'].sum()
        o_frac = data['o_count'] / total_o * 100 if total_o > 0 else data['o_count']
        a2.fill_between(data['z'], 0, o_frac, alpha=0.15, color=CLR['O'])
        a2.plot(data['z'], o_frac, color=CLR['O'], lw=1.2)
        a2.set_ylabel('O fraction per bin (%)', color=CLR['O'])
    else:
        a2.fill_between(data['z'], 0, data['o_count'], alpha=0.15, color=CLR['O'])
        a2.plot(data['z'], data['o_count'], color=CLR['O'], lw=1.2)
        a2.set_ylabel('O count', color=CLR['O'])

    if z_focus:
        a1.set_xlim(z_focus)

    a1.legend(loc='upper left')
    plt.tight_layout()
    _save_fig(fig, os.path.join(output_dir, 'charge_z_distribution.png'), dpi)


def _rdf_md_label(data):
    window = data.get('frame_window')
    if window:
        from lammpkeeper.post.analysis import describe_frame_window

        return f'MD, {describe_frame_window(window)}'
    return f'MD ({data["n_frames"]} frames)'


def _mark_rdf_incomplete(ax, data):
    from lammpkeeper.post.analysis import rdf_incomplete_from

    limit = rdf_incomplete_from(data)
    if limit is None:
        return
    ax.axvline(
        limit,
        color='black',
        ls='-.',
        lw=1.0,
        label=f'r_complete {limit:g} Å (undercounted beyond)',
    )
    ax.axvspan(limit, data['r_max'], color='grey', alpha=0.15, lw=0)


def plot_rdf(data, output_dir, dpi=150, figsize=None, ref_rdfs=None):
    _require_matplotlib()
    if data is None:
        return

    file_label = data['label']
    label = data.get('display_label', file_label)

    if ref_rdfs:
        n_curves = 1 + len(ref_rdfs)
        fig, ax = plt.subplots(figsize=figsize or (8, 2 + 1.5 * n_curves))

        ref_colors = [
            WONG_PALETTE[1],
            WONG_PALETTE[3],
            WONG_PALETTE[7],
            WONG_PALETTE[2],
            WONG_PALETTE[6],
        ]
        offset_step = 1.2

        all_curves = list(ref_rdfs) + [data]
        for i, curve in enumerate(all_curves):
            is_md = i == len(all_curves) - 1
            r = curve['r']
            g = curve['g'].copy()

            g_max = np.max(g) if np.max(g) > 0 else 1.0
            g_norm = g / g_max

            offset = i * offset_step
            y = g_norm + offset

            if is_md:
                color = CLR['avg']
                lw = 2.0
                curve_label = _rdf_md_label(data)
            else:
                color = ref_colors[i % len(ref_colors)]
                lw = 1.2
                curve_label = curve['label']

            ax.plot(r, y, color=color, lw=lw)

            label_y = offset + 0.5
            ax.text(
                data['r'][-1] * 0.98,
                label_y,
                curve_label,
                color=color,
                fontsize=9,
                fontweight='bold',
                va='center',
                ha='right',
                bbox=dict(facecolor='white', alpha=0.7, edgecolor='none', pad=1),
            )

        if is_fe_o_pair_label(label):
            ax.axvline(AMORPHOUS_FEO_PEAK_A, color='grey', ls=':', alpha=0.6, lw=0.8)
            ax.text(
                AMORPHOUS_FEO_PEAK_A,
                (n_curves - 1) * offset_step + 1.1,
                AMORPHOUS_FEO_NOTE,
                color='grey',
                fontsize=7,
                ha='center',
                va='bottom',
                style='italic',
            )

        _mark_rdf_incomplete(ax, data)
        ax.set_yticks([])
        ax.set_ylabel('Intensity (a.u.)')
        ax.set_xlabel(r'$r$ (Å)')
        ax.set_title(f'{label} RDF — Phase Comparison')
        ax.set_xlim(0, None)

    else:
        fig, ax = plt.subplots(figsize=figsize or (8, 5))

        ax.plot(data['r'], data['g'], color=CLR['avg'], lw=2, label=_rdf_md_label(data))
        ax.axhline(1, linestyle='--', color='grey', alpha=0.5, lw=0.8)

        if is_fe_o_pair_label(label):
            for name, pos, index in RDF_BOND_REFERENCES:
                c = 'gray' if index is None else WONG_PALETTE[index]
                ax.axvline(pos, color=c, ls='--', alpha=0.5, label=f'{name} ({pos} Å)')

        _mark_rdf_incomplete(ax, data)
        ax.set(
            xlabel=r'$r$ (Å)', ylabel=r'$g(r)$', title=f'{label} RDF', xlim=(0, None)
        )
        ax.legend()

    plt.tight_layout()
    _save_fig(
        fig, os.path.join(output_dir, f'rdf_{file_label.replace("-", "_")}.png'), dpi
    )


def plot_oar(data, output_dir, dpi=150, normalize=False, figsize=None):
    _require_matplotlib()
    if data is None:
        return

    fig, (a1, a2) = plt.subplots(1, 2, figsize=figsize or (12, 5))
    fig.suptitle('Oxygen Absorption')

    a1.plot(data['time'], data['oar'] * 100, color=CLR['oar'], lw=2)
    a1.set(xlabel=_time_label(data), ylabel='OAR (%)', title='(a) Absorption Rate')

    if normalize:
        a2.plot(data['time'], data['oar'] * 100, color=CLR['ads'], lw=2)
        a2.set(
            xlabel=_time_label(data),
            ylabel='O absorbed (%)',
            title='(b) Absorbed O Fraction',
        )
    else:
        a2.plot(data['time'], data['n_absorbed'], color=CLR['ads'], lw=2)
        a2.set(
            xlabel=_time_label(data),
            ylabel='N(O absorbed)',
            title='(b) Absorbed O Count',
        )

    plt.tight_layout()
    _save_fig(fig, os.path.join(output_dir, 'oar.png'), dpi)


def plot_or(data, output_dir, dpi=150, figsize=None):
    _require_matplotlib()
    if data is None:
        return

    thr = data.get('q_thr', Q_OXIDIZED_E)
    fig, ax = plt.subplots(figsize=figsize or (8, 5))
    ax.plot(data['time'], data['or'], color=CLR['avg'], lw=2)
    ax.set(
        xlabel=_time_label(data),
        ylabel='Oxidation Rate',
        title=oxidation_rate_title(thr),
    )
    plt.tight_layout()
    _save_fig(fig, os.path.join(output_dir, 'oxidation_rate.png'), dpi)


def plot_penetration(data, output_dir, dpi=150, normalize=False, figsize=None):
    _require_matplotlib()
    if data is None:
        return

    fig, axes = plt.subplots(1, 3, figsize=figsize or (16, 5))
    fig.suptitle('Oxygen Penetration Analysis')

    sz = data['surface_z']
    t = data['time']

    axes[0].plot(t, sz - data['o_min_z'], color=CLR['avg'], lw=1)
    axes[0].set(
        xlabel=_time_label(data),
        ylabel='Max Penetration Depth (Å)',
        title='(a) Penetration Depth',
    )

    if normalize and 'frac_adsorbed' in data:
        axes[1].plot(
            t,
            data['frac_adsorbed'] * 100,
            color=CLR['ads'],
            lw=1,
            label='Below surface',
        )
        axes[1].plot(
            t,
            data['frac_near_surface'] * 100,
            color=CLR['near'],
            lw=1,
            label='Near surface',
        )
        axes[1].set(
            xlabel=_time_label(data),
            ylabel='O atom fraction (%)',
            title='(b) Adsorbed O Fraction',
        )
    else:
        axes[1].plot(
            t, data['n_adsorbed'], color=CLR['ads'], lw=1, label='Below surface'
        )
        axes[1].plot(
            t, data['n_near_surface'], color=CLR['near'], lw=1, label='Near surface'
        )
        axes[1].set(
            xlabel=_time_label(data),
            ylabel='O atom count',
            title='(b) Adsorbed O Count',
        )
    axes[1].legend()

    frac = np.where(
        data['n_adsorbed'] + data['n_near_surface'] > 0,
        data['n_adsorbed'] / (data['n_adsorbed'] + data['n_near_surface']) * 100,
        0,
    )
    axes[2].plot(t, frac, color=CLR['frac'], lw=1)
    axes[2].set(
        xlabel=_time_label(data),
        ylabel='Fraction (%)',
        title='(c) Penetration Fraction',
    )

    plt.tight_layout()
    _save_fig(fig, os.path.join(output_dir, 'penetration.png'), dpi)


def plot_density(data_list, output_dir, dpi=150, z_focus=None, figsize=None):
    _require_matplotlib()
    if not data_list:
        return

    fig, ax = plt.subplots(figsize=figsize or (10, 6))
    fig.suptitle('z-Direction Density Profile')

    for i, d in enumerate(data_list):
        ax.plot(
            d['z'],
            d['density'],
            color=WONG_PALETTE[(i + 1) % len(WONG_PALETTE)],
            lw=1.5,
            label=d['species'],
        )

    ax.set(xlabel=r'$z$ (Å)', ylabel=r'Density (atoms/Å$^3$)')
    if z_focus:
        ax.set_xlim(z_focus)
    ax.legend()
    plt.tight_layout()
    _save_fig(fig, os.path.join(output_dir, 'density_profile.png'), dpi)


def plot_dissociation(data, output_dir, dpi=150, normalize=False, figsize=None):
    _require_matplotlib()
    if data is None:
        return

    fig, ax = plt.subplots(figsize=figsize or (8, 5))

    if normalize and 'frac_in_o2' in data:
        ax.plot(
            data['time'],
            data['frac_in_o2'] * 100,
            color=CLR['o2'],
            lw=1.5,
            label='O in O2 (%)',
        )
        ax.plot(
            data['time'],
            data['frac_dissociated'] * 100,
            color=CLR['diss'],
            lw=1.5,
            label='Dissociated O (%)',
        )
        ax.set(
            xlabel=_time_label(data),
            ylabel='Fraction of total O (%)',
            title='O2 Dissociation (normalized)',
        )
    else:
        ax.plot(
            data['time'], data['n_o2'], color=CLR['o2'], lw=1.5, label='O2 molecules'
        )
        ax.plot(
            data['time'],
            data['n_dissociated'],
            color=CLR['diss'],
            lw=1.5,
            label='Dissociated O atoms',
        )
        ax.set(
            xlabel=_time_label(data), ylabel='Count', title='O2 Dissociation Tracking'
        )

    ax.legend()
    plt.tight_layout()
    _save_fig(fig, os.path.join(output_dir, 'o2_dissociation.png'), dpi)


def plot_spin(data, output_dir, dpi=150, normalize=False, figsize=None):
    _require_matplotlib()
    if data is None:
        return

    fig, (a1, a2) = plt.subplots(2, 1, figsize=figsize or (12, 8))
    fig.suptitle('Magnetic Species Evolution (ACE)')

    t = data['time']

    if normalize and 'up_fraction' in data:
        a1.plot(
            t,
            data['up_fraction'] * 100,
            color=CLR['up'],
            lw=1,
            label=SPIN_UP_FRACTION_LABEL,
        )
        a1.plot(
            t,
            data.get('down_fraction', 1 - data['up_fraction']) * 100,
            color=CLR['down'],
            lw=1,
            label=SPIN_DOWN_FRACTION_LABEL,
        )
        if 'o_fraction' in data:
            a1.plot(
                t,
                data['o_fraction'] * 100,
                color=CLR['oar'],
                lw=1,
                label='O / all atoms',
            )
        a1.set(
            xlabel=_time_label(data),
            ylabel='Fraction (%; denominators in legend)',
            title='(a) Species Fractions (different denominators)',
        )
    else:
        a1.plot(t, data['n_up'], color=CLR['up'], lw=1, label=SPIN_UP_COUNT_LABEL)
        a1.plot(t, data['n_down'], color=CLR['down'], lw=1, label=SPIN_DOWN_COUNT_LABEL)
        a1.plot(t, data['n_o'], color=CLR['oar'], lw=1, label='O (type 3)')
        a1.set(xlabel=_time_label(data), ylabel='Count', title='(a) Species Count')
    a1.legend()

    a2.plot(t, data['up_fraction'], color=CLR['smooth'], lw=1)
    a2.axhline(
        1 / 3,
        color=CLR['up'],
        ls='--',
        alpha=0.5,
        label='1:2 population (1/3; encoding dependent)',
    )
    a2.axhline(
        2 / 3,
        color=CLR['up'],
        ls=':',
        alpha=0.5,
        label='2:1 population (2/3; reversed encoding)',
    )
    a2.axhline(
        0.5,
        color=CLR['down'],
        ls='--',
        alpha=0.5,
        label='Equal populations (1/2; order not established)',
    )
    a2.set(
        xlabel=_time_label(data),
        ylabel='Fe_up / (Fe_up + Fe_down)',
        title='(b) Spin Up Fraction',
        ylim=(0, 1),
    )
    a2.legend()

    plt.tight_layout()
    _save_fig(fig, os.path.join(output_dir, 'spin_evolution.png'), dpi)


def plot_msd(data, species_name, output_dir, dpi=150, figsize=None):
    _require_matplotlib()
    if data is None:
        return

    fig, ax = plt.subplots(figsize=figsize or (8, 5))
    ax.plot(data['time'], data['msd'], color=CLR['avg'], lw=1.5)
    title = f'Mean Square Displacement — {data.get("display_label", species_name)}'
    convention = data.get('msd_convention')
    if convention:
        marks = []
        if convention.get('frame') != 'lab':
            marks.append(f"{convention['frame']} frame")
        if convention.get('remove_com'):
            marks.append('COM removed')
        if marks:
            title += f" ({', '.join(marks)})"
    ax.set(xlabel=_time_label(data), ylabel=r'MSD (Å$^2$)', title=title)
    plt.tight_layout()
    _save_fig(fig, os.path.join(output_dir, f'msd_{species_name}.png'), dpi)


def plot_performance(stage_times, output_dir, dpi=150, figsize=None):
    _require_matplotlib()
    if not stage_times:
        return

    fig, (a1, a2) = plt.subplots(1, 2, figsize=figsize or (13, 5))
    fig.suptitle('Simulation Performance')

    labels = list(stage_times.keys())
    times_hr = [stage_times[s] / 3600 for s in labels]
    colors = WONG_PALETTE[1:6]

    bars = a1.bar(
        labels, times_hr, color=colors[: len(labels)], edgecolor='black', lw=0.5
    )
    for bar, t in zip(bars, times_hr):
        a1.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 0.05,
            f'{t:.2f} hr',
            ha='center',
            fontsize=9,
            fontweight='bold',
        )
    a1.set_ylabel('Wall Time (hours)')
    a1.set_title('Stage-wise Wall Time')

    if len(times_hr) > 1:
        a2.bar(labels, times_hr, color=colors[: len(labels)], edgecolor='black', lw=0.5)
        total = sum(times_hr)
        for bar, t in zip(a2.patches, times_hr):
            a2.text(
                bar.get_x() + bar.get_width() / 2,
                bar.get_height() / 2,
                f'{t / total * 100:.1f}%',
                ha='center',
                va='center',
                fontsize=10,
            )
        a2.set_ylabel('Wall Time (hours)')
        a2.set_title(f'Time Distribution (Total: {total:.1f} hr)')

    plt.tight_layout()
    _save_fig(fig, os.path.join(output_dir, 'performance.png'), dpi)


def plot_structure(
    atoms_array,
    atom_types,
    output_dir,
    dpi=150,
    z_fixed=None,
    z_surface=None,
    z_focus=None,
    figsize=None,
    species=None,
):
    _require_matplotlib()
    if len(atoms_array) == 0:
        return

    types = atoms_array[:, 1].astype(int)
    z = atoms_array[:, 4]
    o_types, fe_types, type_names = resolve_plot_species(atom_types, species)

    fig, (a1, a2) = plt.subplots(1, 2, figsize=figsize or (14, 8))
    fig.suptitle('Final Structure Analysis')

    bin_size = 2.87
    k_lo = min(0, int(np.floor(z.min() / bin_size)))
    k_hi = int(np.ceil((z.max() + 5) / bin_size))
    bins = np.arange(k_lo, k_hi) * bin_size
    bin_centers = bins + bin_size / 2
    colors_map = {
        1: WONG_PALETTE[6],
        2: WONG_PALETTE[5],
        3: WONG_PALETTE[3],
        4: WONG_PALETTE[7],
    }

    for t_val in sorted(set(types)):
        t_mask = types == t_val
        counts = np.array(
            [np.sum(t_mask & (z >= b) & (z < b + bin_size)) for b in bins]
        )
        name = type_names.get(t_val, f'Type {t_val}')
        a1.barh(
            bin_centers[: len(counts)],
            counts,
            height=bin_size * 0.9,
            color=colors_map.get(t_val, 'gray'),
            alpha=0.8,
            label=name,
        )

    if z_fixed:
        a1.axhline(z_fixed, color='gray', ls='--', lw=1.5)
    if z_surface:
        a1.axhline(z_surface, color='red', ls='--', lw=1.5)
    a1.set(ylabel=r'$z$ (Å)', xlabel='Atom count', title='z-Resolved Type Distribution')
    if z_focus:
        a1.set_ylim(z_focus)
    a1.legend()

    if o_types:
        o_z = z[np.isin(types, o_types)]
        if len(o_z) > 0:
            a2.hist(
                o_z,
                bins=30,
                color='#2ECC71',
                edgecolor='black',
                alpha=0.8,
                orientation='horizontal',
            )
    else:
        print(
            C.warn(
                "  No O species in the atom type map; the O histogram is left empty."
            )
        )
        a2.text(
            0.5,
            0.5,
            'no O species in the atom type map',
            transform=a2.transAxes,
            ha='center',
            va='center',
            color='gray',
        )
    fe_z = z[np.isin(types, fe_types)] if fe_types else z[:0]
    guide = None
    if len(fe_z) > 0:
        guide = surface_label_with_z(np.max(fe_z))
        a2.axhline(np.max(fe_z), color='red', ls='-', lw=2, label=guide)
    elif z_surface:
        guide = f'Surface guide ({z_surface:.1f} Å)'
        a2.axhline(z_surface, color='red', ls='--', lw=1.5, label=guide)
    if guide:
        a2.legend()
    a2.set(ylabel=r'$z$ (Å)', xlabel='O atom count', title='O Atom z-Distribution')
    if z_focus:
        a2.set_ylim(z_focus)

    plt.tight_layout()
    _save_fig(fig, os.path.join(output_dir, 'structure.png'), dpi)


def plot_snapshot(
    frames,
    col_idx,
    atom_types,
    output_dir,
    indices=None,
    dpi=150,
    z_focus=None,
    figsize=None,
    species=None,
):
    if not frames:
        return

    if indices is None:
        n = len(frames)
        indices = [0, n // 4, n // 2, 3 * n // 4, n - 1]
        indices = sorted(set(i for i in indices if 0 <= i < n))

    from lammpkeeper.post.analysis import _orthogonal_box

    for idx in indices:
        _orthogonal_box(frames[idx], 'Snapshot plotting')
    _require_matplotlib()
    xi, zi_col, ti = col_idx['x'], col_idx['z'], col_idx['type']
    n_snap = len(indices)
    fig, axes = plt.subplots(1, n_snap, figsize=figsize or (4 * n_snap, 8), sharey=True)
    if n_snap == 1:
        axes = [axes]

    o_types, fe_types, type_names = resolve_plot_species(atom_types, species)
    if not fe_types and not o_types:
        print(
            C.warn(
                "  No Fe or O species in the atom type map; snapshots show atoms by type only."
            )
        )

    for ax, idx in zip(axes, indices):
        fr = frames[idx]
        atoms = fr['atoms']
        types = atoms[:, ti].astype(int)

        fe_mask = np.isin(types, fe_types)
        o_mask = np.isin(types, o_types)
        other = ~(fe_mask | o_mask)

        drawn = False
        if fe_types:
            ax.scatter(
                atoms[fe_mask, xi],
                atoms[fe_mask, zi_col],
                c=CLR['Fe'],
                s=3,
                alpha=0.6,
                label='Fe',
            )
            drawn = True
        if o_types:
            ax.scatter(
                atoms[o_mask, xi],
                atoms[o_mask, zi_col],
                c=CLR['O'],
                s=5,
                alpha=0.8,
                label='O',
            )
            drawn = True
        if other.any():
            names = ', '.join(
                type_names.get(int(t), f'Type {t}') for t in sorted(set(types[other]))
            )
            ax.scatter(
                atoms[other, xi],
                atoms[other, zi_col],
                c='gray',
                s=3,
                alpha=0.5,
                label=f'other: {names}',
            )
            drawn = True
        ax.set_xlabel(r'$x$ (Å)')
        ax.set_title(f'Frame {idx}\n(step {fr["timestep"]})')
        if z_focus:
            ax.set_ylim(z_focus)
        if drawn:
            ax.legend(loc='upper right')

    axes[0].set_ylabel(r'$z$ (Å)')
    fig.suptitle('Oxidation Snapshots (side view)')
    plt.tight_layout()
    _save_fig(fig, os.path.join(output_dir, 'snapshots.png'), dpi)


def plot_penetration_profile(
    data, output_dir, dpi=150, figsize=None, z_focus=None, n_snapshots=8
):
    _require_matplotlib()
    if data is None:
        return

    time = data['time']
    o_z = np.asarray(data['o_z_traj'])
    surface = data['surface_z']
    min_z = data['min_o_z']
    cross_times = np.sort(data['cross_times'])
    n_o = data['n_o']
    n_frames = len(time)
    timeline_population = data.get('n_initial_o', n_o)
    if 'n_initial_o' in data:
        initially_present = np.flatnonzero(np.isfinite(o_z[0]))
        initial_crossings = []
        for j in initially_present:
            below = o_z[:, j] < surface
            if np.any(below):
                initial_crossings.append(time[np.argmax(below)])
        cross_times = np.sort(initial_crossings)

    if z_focus is None:
        all_z = o_z[np.isfinite(o_z)]
        if not len(all_z):
            raise ValueError(
                'Cannot plot penetration profile without any finite O positions'
            )
        z_lo = np.min(all_z) - 5
        finite_surface = np.asarray(surface)[np.isfinite(surface)]
        z_hi = max(
            np.max(all_z) + 5,
            np.max(finite_surface) if len(finite_surface) else -np.inf,
        )
    else:
        z_lo, z_hi = z_focus

    fig, ax = plt.subplots(figsize=figsize or (12, 6))
    for j in range(o_z.shape[1]):
        ax.plot(time, o_z[:, j], lw=0.5, alpha=0.4, color=CLR['O'])
    ax.plot(time, surface, color=CLR['Fe'], lw=2, ls='--', label=SURFACE_LABEL)
    ax.plot(time, min_z, color=CLR['smooth'], lw=1.5, label='Deepest O')
    ax.set(
        xlabel=_time_label(data),
        ylabel=r'$z$ (Å)',
        title='Individual O Atom Trajectories',
    )
    ax.set_ylim(z_lo, z_hi)
    ax.legend()
    plt.tight_layout()
    _save_fig(fig, os.path.join(output_dir, 'o_trajectories.png'), dpi)

    n_zbins = 100
    z_edges = np.linspace(z_lo, z_hi, n_zbins + 1)
    z_centers = (z_edges[:-1] + z_edges[1:]) / 2

    heatmap = np.zeros((n_frames, n_zbins))
    for i in range(n_frames):
        h, _ = np.histogram(o_z[i, np.isfinite(o_z[i])], bins=z_edges)
        heatmap[i] = h

    fig, ax = plt.subplots(figsize=figsize or (12, 6))
    im = ax.pcolormesh(time, z_centers, heatmap.T, cmap='hot_r', shading='auto')
    ax.plot(time, surface, color=CLR['Fe'], lw=1.5, ls='--', label=SURFACE_LABEL)
    ax.set(
        xlabel=_time_label(data), ylabel=r'$z$ (Å)', title='O Atom Density Kymograph'
    )
    ax.legend(loc='upper right')
    plt.colorbar(im, ax=ax, label='O count per bin')
    plt.tight_layout()
    _save_fig(fig, os.path.join(output_dir, 'o_kymograph.png'), dpi)

    snap_indices = np.linspace(0, n_frames - 1, n_snapshots, dtype=int)
    colors = plt.cm.viridis(np.linspace(0.1, 0.9, n_snapshots))
    offset_step = max(1, n_o // 8)

    z_hist_edges = np.linspace(z_lo, z_hi, 40 + 1)
    z_hist_centers = (z_hist_edges[:-1] + z_hist_edges[1:]) / 2

    fig, ax = plt.subplots(figsize=figsize or (10, 2 + 1.2 * n_snapshots))
    for k, idx in enumerate(snap_indices):
        hist, _ = np.histogram(o_z[idx, np.isfinite(o_z[idx])], bins=z_hist_edges)
        offset = k * offset_step
        ax.fill_between(
            z_hist_centers, offset, hist + offset, alpha=0.3, color=colors[k]
        )
        ax.plot(z_hist_centers, hist + offset, color=colors[k], lw=1.5)
        ax.text(
            z_hi - 0.5,
            offset + offset_step * 0.5,
            f'{time[idx]:.0f} ps',
            fontsize=9,
            fontweight='bold',
            color=colors[k],
            ha='right',
            va='center',
            bbox=dict(facecolor='white', alpha=0.8, edgecolor='none', pad=1),
        )

    finite_surface = np.asarray(surface)[np.isfinite(surface)]
    if len(finite_surface):
        mean_surf = np.mean(finite_surface)
        ax.axvline(mean_surf, color=CLR['Fe'], ls='--', lw=1, alpha=0.6)
        ax.text(
            mean_surf + 0.3,
            n_snapshots * offset_step * 0.95,
            SURFACE_LABEL,
            color=CLR['Fe'],
            fontsize=8,
            rotation=90,
            va='top',
        )

    ax.set_yticks([])
    ax.set(
        xlabel=r'$z$ (Å)', ylabel='O count (offset)', title='O z-Distribution Evolution'
    )
    ax.set_xlim(z_lo, z_hi)
    plt.tight_layout()
    _save_fig(fig, os.path.join(output_dir, 'o_zdist_evolution.png'), dpi)

    fig, ax = plt.subplots(figsize=figsize or (10, 5))
    if len(cross_times) > 0:
        cumulative = np.arange(1, len(cross_times) + 1)
        ax.step(cross_times, cumulative, color=CLR['avg'], lw=2, where='post')
        half_count = int(np.ceil(timeline_population / 2))
        half_idx = half_count - 1
        if half_count > 0 and len(cross_times) >= half_count:
            ax.axhline(cumulative[half_idx], color='grey', ls=':', alpha=0.5)
            ax.axvline(cross_times[half_idx], color='grey', ls=':', alpha=0.5)
            ax.text(
                cross_times[half_idx],
                cumulative[half_idx] + 1,
                f' t₅₀ = {cross_times[half_idx]:.0f} ps',
                fontsize=9,
            )
        ax.set(
            xlabel=_time_label(data),
            ylabel='Cumulative O atoms adsorbed',
            title=f'O Adsorption Timeline — {len(cross_times)}/{timeline_population} '
            'initial O adsorbed',
        )
        ax.set_ylim(bottom=0, top=max(timeline_population, len(cross_times)) + 2)
    else:
        ax.text(
            0.5,
            0.5,
            'No O atoms crossed the surface',
            transform=ax.transAxes,
            ha='center',
            va='center',
            fontsize=12,
        )
        ax.set(
            xlabel=_time_label(data),
            ylabel='Cumulative O atoms adsorbed',
            title='O Adsorption Timeline',
        )
    plt.tight_layout()
    _save_fig(fig, os.path.join(output_dir, 'o_adsorption_timeline.png'), dpi)

    from mpl_toolkits.mplot3d import Axes3D as Axes3D

    fig = plt.figure(figsize=figsize or (12, 8))
    ax = fig.add_subplot(111, projection='3d')

    t_step = max(1, n_frames // 60)
    t_idx = np.arange(0, n_frames, t_step)
    T_grid, Z_grid = np.meshgrid(time[t_idx], z_centers)
    D_grid = heatmap[t_idx].T

    ax.plot_surface(
        T_grid,
        Z_grid,
        D_grid,
        cmap='viridis',
        alpha=0.85,
        rstride=1,
        cstride=1,
        linewidth=0,
        antialiased=True,
    )

    ax.plot(
        time[t_idx],
        surface[t_idx],
        zs=0,
        zdir='z',
        color=CLR['Fe'],
        lw=1.5,
        ls='--',
        alpha=0.6,
    )

    ax.set(xlabel=_time_label(data), ylabel=r'$z$ (Å)', zlabel='O count')
    ax.set_title('O Penetration Profile (3D)')
    ax.view_init(elev=25, azim=-60)
    plt.tight_layout()
    _save_fig(fig, os.path.join(output_dir, 'o_penetration_3d.png'), dpi)

    fig, axes = plt.subplots(2, 2, figsize=figsize or (12, 9))
    fig.suptitle('O Penetration Metrics')

    w = max(5, n_frames // 40)

    def _smooth(arr):
        if len(arr) > w:
            return np.convolve(arr, np.ones(w) / w, mode='valid'), time[
                w // 2 : w // 2 + len(arr) - w + 1
            ]
        return arr, time

    present = np.isfinite(o_z)
    present_count = np.sum(present, axis=1)
    mean_z = np.divide(
        np.sum(np.where(present, o_z, 0.0), axis=1),
        present_count,
        out=np.full(n_frames, np.nan),
        where=present_count > 0,
    )
    squared = np.where(present, (o_z - mean_z[:, None]) ** 2, 0.0)
    std_z = np.sqrt(
        np.divide(
            np.sum(squared, axis=1),
            present_count,
            out=np.full(n_frames, np.nan),
            where=present_count > 0,
        )
    )
    sm_mean, t_sm = _smooth(mean_z)
    sm_std, _ = _smooth(std_z)

    ax = axes[0, 0]
    ax.fill_between(time, mean_z - std_z, mean_z + std_z, alpha=0.15, color=CLR['O'])
    ax.plot(time, mean_z, color=CLR['O'], lw=0.5, alpha=0.4)
    ax.plot(t_sm, sm_mean, color=CLR['smooth'], lw=1.5, label='Mean O $z$')
    ax.plot(time, surface, color=CLR['Fe'], ls='--', lw=1, label=SURFACE_LABEL)
    ax.set(xlabel=_time_label(data), ylabel=r'$z$ (Å)', title='(a) Mean O Position')
    ax.legend()

    below_count = np.sum(present & (o_z < np.asarray(surface)[:, None]), axis=1)
    frac_below = np.divide(
        below_count,
        present_count,
        out=np.full(n_frames, np.nan),
        where=(present_count > 0) & np.isfinite(surface),
    )
    sm_frac, t_sm2 = _smooth(frac_below)

    ax = axes[0, 1]
    ax.plot(time, frac_below * 100, color=CLR['oar'], lw=0.5, alpha=0.4)
    ax.plot(t_sm2, sm_frac * 100, color=CLR['smooth'], lw=1.5, label='Adsorption ratio')
    ax.set(
        xlabel=_time_label(data),
        ylabel='Present O below surface (%)',
        title='(b) Adsorption Ratio',
        ylim=(-2, None),
    )
    ax.legend()

    ax = axes[1, 0]
    ax.plot(time, std_z, color=CLR['press'], lw=0.5, alpha=0.4)
    sm_spread, t_sm3 = _smooth(std_z)
    ax.plot(t_sm3, sm_spread, color=CLR['smooth'], lw=1.5, label='O $z$ spread (σ)')
    ax.set(
        xlabel=_time_label(data), ylabel=r'σ$_z$ (Å)', title='(c) O Distribution Width'
    )
    ax.legend()

    depth = np.maximum(surface - min_z, 0)
    sm_depth, t_sm4 = _smooth(depth)

    ax = axes[1, 1]
    ax.plot(time, depth, color=CLR['avg'], lw=0.5, alpha=0.4)
    ax.plot(t_sm4, sm_depth, color=CLR['smooth'], lw=1.5, label='Max depth')
    onset_mask = depth > 1.0
    if np.sum(onset_mask) > 10:
        onset_idx = np.argmax(onset_mask)
        t_onset = time[onset_idx]
        t_rel = time[onset_idx:] - t_onset
        d_rel = depth[onset_idx:]
        valid = (t_rel > 0) & np.isfinite(d_rel)
        if np.sum(valid) > 5:
            A = np.median(d_rel[valid] / np.sqrt(t_rel[valid]))
            t_model = np.linspace(0, t_rel[-1], 200)
            ax.plot(
                t_model + t_onset,
                A * np.sqrt(t_model),
                color=CLR['press'],
                ls=':',
                lw=1.5,
                label=f'√t guide: d={A:.1f}√t',
            )
    ax.set(
        xlabel=_time_label(data), ylabel='Depth (Å)', title='(d) Max Penetration Depth'
    )
    ax.legend()

    plt.tight_layout()
    _save_fig(fig, os.path.join(output_dir, 'o_penetration_metrics.png'), dpi)


def plot_penetration_trend(data, output_dir, dpi=150, figsize=None):
    _require_matplotlib()
    if data is None:
        return

    t = data['time']
    surface_z = data['surface_z']

    fig, axes = plt.subplots(3, 1, figsize=figsize or (10, 10), sharex=True)
    fig.suptitle('O Penetration Trend', fontsize=13, fontweight='bold')

    ax = axes[0]
    ax.plot(t, data['adsorption_ratio_raw'] * 100, color=CLR['oar'], lw=0.5, alpha=0.3)
    ax.plot(
        t,
        data['adsorption_ratio'] * 100,
        color=CLR['oar'],
        lw=2,
        label='O below surface (%)',
    )
    ax.set_ylabel('Adsorption ratio (%)')
    ax.set_title('(a) O Adsorption Ratio', fontsize=11)
    ax.set_ylim(bottom=-2)
    ax.legend(loc='upper left')

    ax = axes[1]
    mean_raw = data['mean_o_z_raw']
    std_raw = data['std_o_z_raw']
    ax.fill_between(
        t, mean_raw - std_raw, mean_raw + std_raw, alpha=0.12, color=CLR['O']
    )
    ax.plot(t, mean_raw, color=CLR['O'], lw=0.5, alpha=0.3)
    ax.plot(t, data['mean_o_z'], color=CLR['O'], lw=2, label='Mean O $z$')
    ax.axhline(
        surface_z,
        color=CLR['Fe'],
        ls='--',
        lw=1.2,
        alpha=0.7,
        label=surface_label_with_z(surface_z),
    )
    ax.set_ylabel(r'$z$ (Å)')
    ax.set_title('(b) Mean O Position (±σ)', fontsize=11)
    ax.legend(loc='upper right')

    ax = axes[2]
    ax.plot(t, data['max_depth_raw'], color=CLR['avg'], lw=0.5, alpha=0.3)
    ax.plot(t, data['max_depth'], color=CLR['avg'], lw=2, label='Max depth')
    ax.set_ylabel('Depth (Å)')
    ax.set_xlabel(_time_label(data))
    ax.set_title('(c) Maximum Penetration Depth', fontsize=11)
    ax.legend(loc='upper left')

    plt.tight_layout()
    _save_fig(fig, os.path.join(output_dir, 'penetration_trend.png'), dpi)
