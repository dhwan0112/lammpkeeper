from lammpkeeper.analysis.rdf import compute_rdf as _compute_rdf
from lammpkeeper.domains.fe_oxidation.constants import RDF_LABEL_A, RDF_LABEL_B


def compute_rdf(
    frames,
    col_idx,
    type_a=1,
    type_b=2,
    r_max=6.0,
    n_bins=200,
    max_frames=20,
    label_a=RDF_LABEL_A,
    label_b=RDF_LABEL_B,
    z_pbc=False,
    pbc=None,
):
    return _compute_rdf(
        frames,
        col_idx,
        type_a=type_a,
        type_b=type_b,
        r_max=r_max,
        n_bins=n_bins,
        max_frames=max_frames,
        label_a=label_a,
        label_b=label_b,
        z_pbc=z_pbc,
        pbc=pbc,
    )
