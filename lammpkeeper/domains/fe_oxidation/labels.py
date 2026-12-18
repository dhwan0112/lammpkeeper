from lammpkeeper.common.mapping import FORCE_FIELDS

PLOT_FE_ELEMENTS = ('Fe', 'Mn')
PLOT_O_ELEMENTS = ('O',)
PLOT_FE_LABELS = frozenset(
    label
    for table in FORCE_FIELDS.values()
    for element, label in table.values()
    if element in PLOT_FE_ELEMENTS
)
PLOT_O_LABELS = frozenset(
    label
    for table in FORCE_FIELDS.values()
    for element, label in table.values()
    if element in PLOT_O_ELEMENTS
)

SPECIES_PALETTE_INDEX = {'Fe': 5, 'O': 6}

RDF_PAIR_ELEMENTS = ('Fe', 'O')
AMORPHOUS_FEO_PEAK_A = 1.76
AMORPHOUS_FEO_NOTE = 'amorph.\nFeO'
RDF_BOND_REFERENCES = (
    ('FeO amorph.', 1.76, None),
    ('FeO wustite', 2.16, 1),
    ('Fe₂O₃', 1.95, 3),
    ('Fe₃O₄', 2.06, 7),
)


def is_fe_o_pair_label(label):
    return all(element in label for element in RDF_PAIR_ELEMENTS)


CHARGE_EVOLUTION_TITLE = 'Fe Charge Evolution (ReaxFF)'
CHARGE_YLABEL = 'Fe Charge (e)'
OXIDIZED_PERCENT_YLABEL = 'Oxidized Fe (%)'
OXIDIZED_COUNT_TITLE = 'Oxidized Fe Count'
CHARGE_PROFILE_LABEL = 'Fe charge'
SURFACE_LABEL = 'Fe surface'
SPIN_UP_FRACTION_LABEL = 'Fe up / all Fe'
SPIN_DOWN_FRACTION_LABEL = 'Fe down / all Fe'
SPIN_UP_COUNT_LABEL = 'Fe up (type 1)'
SPIN_DOWN_COUNT_LABEL = 'Fe down (type 2)'


def oxidized_fraction_title(threshold_e):
    return f'Oxidized Fe Fraction (q > {threshold_e:g} e)'


def oxidized_count_ylabel(threshold_e):
    return f'N(Fe, q > {threshold_e:g})'


def oxidation_rate_title(threshold_e):
    return f'Fe Oxidation Rate (q > {threshold_e:g})'


def surface_label_with_z(z_A):
    return f'Fe surface ({z_A:.1f} Å)'
