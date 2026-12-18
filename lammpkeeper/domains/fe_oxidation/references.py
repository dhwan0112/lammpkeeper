from decimal import Decimal, InvalidOperation
import os
import re
import numpy as np


def _cubic_cell(a):
    return np.diag([a, a, a])


def _hexagonal_cell(a, c):
    return np.array(
        [
            [a, 0, 0],
            [-a / 2, a * np.sqrt(3) / 2, 0],
            [0, 0, c],
        ]
    )


def _cell_from_params(a, b, c, alpha, beta, gamma):
    params = {'a': a, 'b': b, 'c': c, 'alpha': alpha, 'beta': beta, 'gamma': gamma}
    for name, value in params.items():
        if isinstance(value, (bool, np.bool_, str, bytes)):
            raise ValueError(f'cell parameter {name} must be a number, got {value!r}')
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise ValueError(
                f'cell parameter {name} must be a number, got {value!r}'
            ) from None
        if not np.isfinite(number):
            raise ValueError(f'cell parameter {name} must be finite, got {value!r}')
        params[name] = number
    for name in ('a', 'b', 'c'):
        if params[name] <= 0.0:
            raise ValueError(
                f'cell length {name} must be positive, got {params[name]:g}'
            )
    for name in ('alpha', 'beta', 'gamma'):
        if not 0.0 < params[name] < 180.0:
            raise ValueError(
                f'cell angle {name} must lie strictly between 0 and 180 degrees, '
                f'got {params[name]:g}'
            )
    a, b, c = params['a'], params['b'], params['c']
    alpha, beta, gamma = params['alpha'], params['beta'], params['gamma']

    alpha_r = np.radians(alpha)
    beta_r = np.radians(beta)
    gamma_r = np.radians(gamma)

    cos_a, cos_b, cos_g = np.cos(alpha_r), np.cos(beta_r), np.cos(gamma_r)
    sin_g = np.sin(gamma_r)

    residual = 1.0 - cos_a**2 - cos_b**2 - cos_g**2 + 2.0 * cos_a * cos_b * cos_g
    if residual <= 1e-12:
        raise ValueError(
            f'cell angles alpha={alpha:g}, beta={beta:g}, gamma={gamma:g} do not '
            f'describe a cell with positive volume; each angle must be smaller than '
            f'the sum of the other two and the three must sum to less than 360 degrees'
        )

    v2 = b * cos_g
    v3 = b * sin_g
    w2 = c * cos_b
    w3 = c * (cos_a - cos_b * cos_g) / sin_g
    w4 = c * np.sqrt(residual) / sin_g

    return np.array(
        [
            [a, 0, 0],
            [v2, v3, 0],
            [w2, w3, w4],
        ]
    )


def _frac_to_cart(frac_coords, cell):
    return frac_coords @ cell


_SYMOP_TERM = re.compile(
    r'([+-]?)(?:(\d+)\*?)?([xyz])|([+-]?)(\d+/\d+|\d*\.\d+|\d+\.?\d*)'
)


def _parse_symop(symop_str):
    if not isinstance(symop_str, str):
        raise ValueError(
            f'symmetry operation must be a string, got {type(symop_str).__name__}'
        )
    components = symop_str.lower().split(',')
    if len(components) != 3:
        raise ValueError(
            f'symmetry operation {symop_str!r} has {len(components)} comma-separated '
            f'component(s); exactly three (x, y, z) are required'
        )
    rotation = np.zeros((3, 3))
    translation = np.zeros(3)
    for i, component in enumerate(components):
        expr = re.sub(r'\s+', '', component)
        if not expr:
            raise ValueError(
                f'symmetry operation {symop_str!r}: component {i + 1} is empty'
            )
        pos = 0
        while pos < len(expr):
            m = _SYMOP_TERM.match(expr, pos)
            if m is None:
                raise ValueError(
                    f'symmetry operation {symop_str!r}: component {i + 1} '
                    f'({component.strip()!r}) has unrecognized text {expr[pos:]!r}; '
                    f'only signed x/y/z terms and numeric or fractional '
                    f'translations are supported'
                )
            sign, coeff, axis, const_sign, const = m.groups()
            if pos > 0 and not (sign or const_sign):
                raise ValueError(
                    f'symmetry operation {symop_str!r}: component {i + 1} '
                    f'({component.strip()!r}) has term {m.group(0)!r} without an '
                    f'explicit sign after {expr[:pos]!r}'
                )
            if axis:
                value = float(coeff) if coeff else 1.0
                rotation[i, 'xyz'.index(axis)] += -value if sign == '-' else value
            else:
                if '/' in const:
                    num, den = const.split('/')
                    if int(den) == 0:
                        raise ValueError(
                            f'symmetry operation {symop_str!r}: component {i + 1} '
                            f'has translation {const!r} with a zero denominator'
                        )
                    value = int(num) / int(den)
                else:
                    value = float(const)
                translation[i] += -value if const_sign == '-' else value
            pos = m.end()
    det = float(np.linalg.det(rotation))
    if abs(abs(det) - 1.0) > 1e-9:
        raise ValueError(
            f'symmetry operation {symop_str!r} has rotation determinant {det:g}; '
            f'a space-group operation must be unimodular (determinant +1 or -1)'
        )
    return rotation, translation


def _apply_symop(symop_str, frac):
    rotation, translation = _parse_symop(symop_str)
    return rotation @ np.asarray(frac, dtype=float) + translation


DUPLICATE_SITE_A = 0.01
MIN_SITE_SEPARATION_A = 0.5
_NEIGHBOUR_SHIFTS = np.array(
    [(i, j, k) for i in (-1, 0, 1) for j in (-1, 0, 1) for k in (-1, 0, 1)], dtype=float
)


def _expand_symmetry(asym_atoms, symops, cell):
    parsed = [_parse_symop(op) for op in symops]
    cell = np.asarray(cell, dtype=float)
    all_atoms = []
    kept = {}
    for elem, frac in asym_atoms:
        frac = np.asarray(frac, dtype=float)
        for rotation, translation in parsed:
            new_frac = (rotation @ frac + translation) % 1.0
            previous = kept.get(elem)
            if previous is not None:
                delta = new_frac - previous
                delta -= np.round(delta)
                images = delta[:, None, :] + _NEIGHBOUR_SHIFTS[None, :, :]
                distances = np.linalg.norm(images @ cell, axis=2).min(axis=1)
                nearest = int(np.argmin(distances))
                if distances[nearest] < DUPLICATE_SITE_A:
                    continue
                if distances[nearest] < MIN_SITE_SEPARATION_A:
                    raise ValueError(
                        f'symmetry-generated {elem} sites {previous[nearest].tolist()} '
                        f'and {new_frac.tolist()} are {distances[nearest]:.4f} A apart: '
                        f'closer than {MIN_SITE_SEPARATION_A} A but not the same site '
                        f'(within {DUPLICATE_SITE_A} A); disorder or inconsistent '
                        'coordinates are not supported'
                    )
                kept[elem] = np.vstack([previous, new_frac])
            else:
                kept[elem] = new_frac[None, :]
            all_atoms.append((elem, new_frac.tolist()))
    return all_atoms


CRYSTAL_DB = {}

CRYSTAL_DB['alpha-Fe'] = {
    'name': 'α-Fe (BCC)',
    'cell': _cubic_cell(2.8665),
    'atoms': [
        ('Fe', [0.0, 0.0, 0.0]),
        ('Fe', [0.5, 0.5, 0.5]),
    ],
}

_fcc_trans = [[0, 0, 0], [0.5, 0.5, 0], [0.5, 0, 0.5], [0, 0.5, 0.5]]
_feo_atoms = []
for t in _fcc_trans:
    _feo_atoms.append(('Fe', [(0.0 + t[0]) % 1, (0.0 + t[1]) % 1, (0.0 + t[2]) % 1]))
    _feo_atoms.append(('O', [(0.5 + t[0]) % 1, (0.5 + t[1]) % 1, (0.5 + t[2]) % 1]))
CRYSTAL_DB['FeO'] = {
    'name': 'FeO (wüstite)',
    'cell': _cubic_cell(4.326),
    'atoms': _feo_atoms,
}

_hematite_symops = [
    'x, y, z',
    '-y, x-y, z',
    '-x+y, -x, z',
    'x-y, -y, -z+1/2',
    '-x, -x+y, -z+1/2',
    'y, x, -z+1/2',
    '-x, -y, -z',
    'y, -x+y, -z',
    'x-y, x, -z',
    '-x+y, y, z+1/2',
    'x, x-y, z+1/2',
    '-y, -x, z+1/2',
    'x+2/3, y+1/3, z+1/3',
    '-y+2/3, x-y+1/3, z+1/3',
    '-x+y+2/3, -x+1/3, z+1/3',
    'x-y+2/3, -y+1/3, -z+1/2+1/3',
    '-x+2/3, -x+y+1/3, -z+1/2+1/3',
    'y+2/3, x+1/3, -z+1/2+1/3',
    '-x+2/3, -y+1/3, -z+1/3',
    'y+2/3, -x+y+1/3, -z+1/3',
    'x-y+2/3, x+1/3, -z+1/3',
    '-x+y+2/3, y+1/3, z+1/2+1/3',
    'x+2/3, x-y+1/3, z+1/2+1/3',
    '-y+2/3, -x+1/3, z+1/2+1/3',
    'x+1/3, y+2/3, z+2/3',
    '-y+1/3, x-y+2/3, z+2/3',
    '-x+y+1/3, -x+2/3, z+2/3',
    'x-y+1/3, -y+2/3, -z+1/2+2/3',
    '-x+1/3, -x+y+2/3, -z+1/2+2/3',
    'y+1/3, x+2/3, -z+1/2+2/3',
    '-x+1/3, -y+2/3, -z+2/3',
    'y+1/3, -x+y+2/3, -z+2/3',
    'x-y+1/3, x+2/3, -z+2/3',
    '-x+y+1/3, y+2/3, z+1/2+2/3',
    'x+1/3, x-y+2/3, z+1/2+2/3',
    '-y+1/3, -x+2/3, z+1/2+2/3',
]
_hematite_asym = [('Fe', [0.0, 0.0, 0.3553]), ('O', [0.3059, 0.0, 0.25])]
_hematite_cell = _hexagonal_cell(5.038, 13.772)
CRYSTAL_DB['Fe2O3'] = {
    'name': 'α-Fe₂O₃ (hematite)',
    'cell': _hematite_cell,
    'atoms': _expand_symmetry(_hematite_asym, _hematite_symops, _hematite_cell),
}

_spinel_u = 0.2549
_spinel_tet = [(0.125, 0.125, 0.125), (-0.125, -0.125, -0.125)]
_spinel_oct = [(0.5, 0.5, 0.5), (0.5, 0.75, 0.75), (0.75, 0.5, 0.75), (0.75, 0.75, 0.5)]
_spinel_oxygen = [
    (_spinel_u, _spinel_u, _spinel_u),
    (_spinel_u, 0.25 - _spinel_u, 0.25 - _spinel_u),
    (0.25 - _spinel_u, _spinel_u, 0.25 - _spinel_u),
    (0.25 - _spinel_u, 0.25 - _spinel_u, _spinel_u),
]
_spinel_oxygen += [tuple(-v for v in p) for p in _spinel_oxygen]
_magnetite_atoms = [
    (element, ((np.asarray(position) + translation) % 1.0).tolist())
    for element, motif in [
        ('Fe', _spinel_tet),
        ('Fe', _spinel_oct),
        ('O', _spinel_oxygen),
    ]
    for position in motif
    for translation in _fcc_trans
]
CRYSTAL_DB['Fe3O4'] = {
    'name': 'Fe₃O₄ (magnetite)',
    'cell': _cubic_cell(8.396),
    'atoms': _magnetite_atoms,
}


_CIF_SITE_CONSTRAINTS = (
    '_atom_site_occupancy',
    '_atom_site_disorder_assembly',
    '_atom_site_disorder_group',
)
_CIF_OCCUPANCY_NUMBER = re.compile(
    r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)'
    r'(?:(?:\([0-9]+\))?(?:[eE][+-]?[0-9]+)?|[eE][+-]?[0-9]+\([0-9]+\))'
)


def _cif_site_declarations(text, source):
    tags = set(_CIF_SITE_CONSTRAINTS)
    tags.update(
        tag.replace('_atom_site_', '_atom_site.') for tag in _CIF_SITE_CONSTRAINTS
    )
    declarations = []
    pos = 0
    while pos < len(text):
        if text[pos].isspace():
            pos += 1
            continue
        start = pos
        if text[pos] == '#':
            end = text.find('\n', pos)
            pos = len(text) if end < 0 else end + 1
            continue
        if text[pos] == ';' and (pos == 0 or text[pos - 1] == '\n'):
            end = text.find('\n;', pos + 1)
            if end >= 0:
                pos = end + 2
                continue
            kind = 'unterminated semicolon text'
        elif text[pos] in ('"', "'"):
            quote = text[pos]
            pos += 1
            closed = False
            while pos < len(text) and text[pos] not in '\r\n':
                if text[pos] == quote and (
                    pos + 1 == len(text) or text[pos + 1].isspace()
                ):
                    pos += 1
                    closed = True
                    break
                pos += 1
            if closed:
                continue
            kind = 'unterminated quoted value'
        else:
            while pos < len(text) and not text[pos].isspace():
                pos += 1
            token = text[start:pos]
            if token.lower() in tags:
                declarations.append((token, start))
            continue
        lineno = text.count('\n', 0, start) + 1
        tags_seen = (
            ', '.join(dict.fromkeys(tag for tag, _ in declarations))
            or 'occupancy/disorder'
        )
        row = text.splitlines()[lineno - 1]
        raise ValueError(
            f'{source}:{lineno}: unsupported CIF site metadata syntax '
            f'({tags_seen}): {kind}; row={row!r}'
        )
    return declarations


def _cif_site_fields(line, context):
    if line.startswith(';'):
        raise ValueError(
            f'{context}: unsupported multiline CIF site field; row={line!r}'
        )
    fields = []
    pos = 0
    while pos < len(line):
        while pos < len(line) and line[pos].isspace():
            pos += 1
        if pos == len(line) or line[pos] == '#':
            break
        start = pos
        if line[pos] in ('"', "'"):
            quote = line[pos]
            pos += 1
            while pos < len(line):
                if line[pos] == quote and (
                    pos + 1 == len(line) or line[pos + 1].isspace()
                ):
                    pos += 1
                    break
                pos += 1
            else:
                raise ValueError(
                    f'{context}: unsupported unterminated quoted field; row={line!r}'
                )
        else:
            while pos < len(line) and not line[pos].isspace():
                pos += 1
        fields.append(line[start:pos])
    return fields


def _cif_unquote(field):
    if len(field) >= 2 and field[0] in ('"', "'") and field[-1] == field[0]:
        return field[1:-1]
    return field


def _validate_cif_site_constraints(fields, col_map, context):
    for tag in _CIF_SITE_CONSTRAINTS:
        if tag not in col_map:
            continue
        raw = fields[col_map[tag]]
        if tag != '_atom_site_occupancy':
            if raw != '.':
                raise ValueError(
                    f'{context}: unsupported {tag}={raw!r}; only an unquoted '
                    "'.' (not applicable) is supported for disorder"
                )
            continue
        token = _cif_unquote(raw)
        nominal = None
        if _CIF_OCCUPANCY_NUMBER.fullmatch(token):
            try:
                nominal = Decimal(re.sub(r'\([0-9]+\)', '', token))
            except InvalidOperation:
                pass
        if nominal is None or not nominal.is_finite() or nominal != 1:
            raise ValueError(
                f'{context}: unsupported {tag}={raw!r}; only finite exact '
                'nominal occupancy 1 is supported; no partial/unknown-site weighting'
            )


_ELEMENT_SYMBOLS = frozenset(
    'H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu '
    'Zn Ga Ge As Se Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs '
    'Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt Au Hg Tl '
    'Pb Bi Po At Rn Fr Ra Ac Th Pa U Np Pu Am Cm Bk Cf Es Fm Md No Lr Rf Db Sg Bh '
    'Hs Mt Ds Rg Cn Nh Fl Mc Lv Ts Og'.split()
)


def _element_from_site_label(label, context):
    letters = re.match(r'[A-Za-z]+', label)
    run = letters.group(0) if letters else ''
    for width in (2, 1):
        candidate = run[:width].capitalize()
        if len(candidate) == width and candidate in _ELEMENT_SYMBOLS:
            return candidate
    raise ValueError(
        f'{context}: site label {label!r} does not start with a chemical element '
        'symbol; add an _atom_site_type_symbol column'
    )


def _symop_loop_row(line):
    rest = re.sub(r'^\d+\s+', '', line.strip())
    quoted = re.match(r"""^(?:'([^']*)'|"([^"]*)")""", rest)
    if quoted:
        return quoted.group(1) if quoted.group(1) is not None else quoted.group(2)
    return rest


def parse_cif(source):
    if source.lower().startswith('cod:'):
        cod_id = source.split(':')[1].strip()
        try:
            import urllib.request

            url = f'http://www.crystallography.net/cod/{cod_id}.cif'
            with urllib.request.urlopen(url, timeout=15) as resp:
                cif_text = resp.read().decode('utf-8', errors='replace')
        except Exception as e:
            print(f"  Failed to download COD {cod_id}: {e}")
            return None
    elif os.path.isfile(source):
        with open(source, 'r', errors='replace') as f:
            cif_text = f.read()
    else:
        print(f"  CIF source not found: {source}")
        return None

    def _get_value(tag):
        pattern = rf'''^\s*{re.escape(tag)}\s+('([^']*)'|"([^"]*)"|([^\s#]+))'''
        m = re.search(pattern, cif_text, re.MULTILINE | re.IGNORECASE)
        return next((v for v in m.groups()[1:] if v is not None), None) if m else None

    def _strip_uncertainty(val_str):
        if val_str is None:
            return None
        val_str = re.sub(r'\([^)]*\)', '', val_str)
        try:
            return float(val_str)
        except ValueError:
            return None

    def _cell_param(tag, default=None):
        raw = _get_value(tag)
        if raw is None:
            return default
        value = _strip_uncertainty(raw)
        if value is None:
            raise ValueError(f'CIF {tag} value {raw!r} is not a number')
        return value

    a = _cell_param('_cell_length_a')
    b = _cell_param('_cell_length_b')
    c = _cell_param('_cell_length_c')
    alpha = _cell_param('_cell_angle_alpha', 90.0)
    beta = _cell_param('_cell_angle_beta', 90.0)
    gamma = _cell_param('_cell_angle_gamma', 90.0)

    if a is None or b is None or c is None:
        print("  CIF: Missing cell parameters.")
        return None

    try:
        cell = _cell_from_params(a, b, c, alpha, beta, gamma)
    except ValueError as exc:
        raise ValueError(f'CIF cell parameters are invalid: {exc}') from None

    name = (
        _get_value('_chemical_name_mineral')
        or _get_value('_chemical_formula_sum')
        or source
    )

    site_constraints = _cif_site_declarations(cif_text, source)
    atom_labels = []
    frac_x = []
    frac_y = []
    frac_z = []

    loop_pattern = re.compile(
        r'^[ \t]*loop_\s+((?:_atom_site_\S+\s*)+)'
        r'((?:(?![ \t]*(?:loop_(?=\s|$)|_[a-z])).*\n?)*)',
        re.MULTILINE | re.IGNORECASE,
    )

    for m in loop_pattern.finditer(cif_text):
        header_block = m.group(1)
        data_block = m.group(2)

        if '_atom_site_fract_x' not in header_block.lower():
            continue

        columns = [
            tag.lower()
            for tag in re.findall(r'(_atom_site_\S+)', header_block, re.IGNORECASE)
        ]
        col_map = {tag: i for i, tag in enumerate(columns)}

        idx_label = col_map.get('_atom_site_label')
        idx_type = col_map.get('_atom_site_type_symbol')
        idx_fx = col_map.get('_atom_site_fract_x')
        idx_fy = col_map.get('_atom_site_fract_y')
        idx_fz = col_map.get('_atom_site_fract_z')

        if idx_fx is None or idx_fy is None or idx_fz is None:
            continue

        for tag, position in site_constraints:
            if not m.start(1) <= position < m.end(1):
                lineno = cif_text.count('\n', 0, position) + 1
                row = cif_text.splitlines()[lineno - 1]
                raise ValueError(
                    f'{source}:{lineno}: unsupported CIF {tag} placement; '
                    'occupancy/disorder metadata must belong to the first '
                    f'imported fractional atom-site loop; row={row!r}'
                )
        guarded = any(tag in col_map for tag in _CIF_SITE_CONSTRAINTS)
        if guarded and len(columns) != len(col_map):
            lineno = cif_text.count('\n', 0, m.start(1)) + 1
            duplicates = sorted({tag for tag in columns if columns.count(tag) > 1})
            raise ValueError(
                f'{source}:{lineno}: ambiguous CIF occupancy/disorder '
                f'atom-site header: duplicate columns {duplicates!r}'
            )

        first_line = cif_text.count('\n', 0, m.start(2)) + 1
        for lineno, line in enumerate(data_block.splitlines(), first_line):
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            if guarded:
                tag = next(tag for tag in _CIF_SITE_CONSTRAINTS if tag in col_map)
                context = f'{source}:{lineno}: CIF site row with {tag}'
                fields = _cif_site_fields(line, context)
                if len(fields) != len(columns):
                    raise ValueError(
                        f'{context}: malformed guarded row; expected '
                        f'{len(columns)} fields, got {len(fields)}; row={line!r}'
                    )
                parts = [_cif_unquote(field) for field in fields]
                idx_site = idx_label if idx_label is not None else idx_type
                site = parts[idx_site] if idx_site is not None else '<unlabelled>'
                _validate_cif_site_constraints(
                    fields, col_map, f'{source}:{lineno}: CIF site {site!r}'
                )
            else:
                if line.startswith('_') or line.startswith('loop'):
                    continue
                parts = line.split()
                if len(parts) < len(columns):
                    continue

            if idx_type is not None:
                elem = re.sub(r'[^A-Za-z]', '', parts[idx_type])
            elif idx_label is not None:
                elem = _element_from_site_label(
                    parts[idx_label], f'{source}:{lineno}: CIF site'
                )
            else:
                continue

            if idx_type is not None:
                elem = (
                    elem[0].upper() + elem[1:].lower()
                    if len(elem) > 1
                    else elem.upper()
                )

            fx = _strip_uncertainty(parts[idx_fx])
            fy = _strip_uncertainty(parts[idx_fy])
            fz = _strip_uncertainty(parts[idx_fz])

            if fx is not None and fy is not None and fz is not None:
                atom_labels.append(elem)
                frac_x.append(fx)
                frac_y.append(fy)
                frac_z.append(fz)

        break

    if not atom_labels:
        print("  CIF: No atom positions found.")
        return None

    symops = []
    for tag in ['_symmetry_equiv_pos_as_xyz', '_space_group_symop_operation_xyz']:
        symop_pattern = re.compile(
            rf'loop_\s*(?:_\S+\s*)*{re.escape(tag)}\s*((?:(?!loop_|_[a-z]).*\n?)*)',
            re.MULTILINE | re.IGNORECASE,
        )
        m = symop_pattern.search(cif_text)
        if m:
            data = m.group(1)
            for line in data.strip().split('\n'):
                line = line.strip()
                if not line or line.startswith('#'):
                    continue
                op = _symop_loop_row(line)
                try:
                    _parse_symop(op)
                except ValueError as exc:
                    raise ValueError(
                        f'CIF symmetry loop ({tag}) row {line!r} is not a '
                        f'valid operator: {exc}'
                    ) from None
                symops.append(op)
            break

    if not symops:
        numbers = [
            _get_value(tag)
            for tag in ('_space_group_IT_number', '_symmetry_Int_Tables_number')
        ]
        names = [
            _get_value(tag)
            for tag in (
                '_space_group_name_H-M_alt',
                '_symmetry_space_group_name_H-M',
                '_space_group_name_Hall',
            )
        ]
        declared = [v for v in numbers + names if v not in (None, '?', '.')]
        p1 = [v.strip() == '1' for v in numbers if v not in (None, '?', '.')] + [
            re.sub(r'\s+', '', v).lower() == 'p1'
            for v in names
            if v not in (None, '?', '.')
        ]
        if not declared or not all(p1):
            raise ValueError(
                'CIF symmetry is missing: explicit symmetry operations '
                'are required unless the declared space group is P1; '
                'cannot treat an asymmetric unit as a full cell.'
            )
        symops = ['x, y, z']

    asym_atoms = [
        (elem, [fx, fy, fz])
        for elem, fx, fy, fz in zip(atom_labels, frac_x, frac_y, frac_z)
    ]

    expanded = _expand_symmetry(asym_atoms, symops, cell)

    return {
        'name': name.strip("'\""),
        'cell': cell,
        'atoms': expanded,
    }


def _lattice_image_offsets(cell, r_max):
    cell = np.asarray(cell, dtype=float)
    if cell.shape != (3, 3) or not np.all(np.isfinite(cell)):
        raise ValueError(
            'reference cell must be a finite 3x3 matrix of lattice-vector rows'
        )
    volume = abs(float(np.linalg.det(cell)))
    if volume <= 0.0:
        raise ValueError(
            'reference cell is singular (zero volume); periodic images cannot be enumerated'
        )
    if not np.isfinite(r_max) or r_max <= 0.0:
        raise ValueError(f'r_max must be a positive distance, got {r_max!r}')
    widths = np.array(
        [
            volume / np.linalg.norm(np.cross(cell[(i + 1) % 3], cell[(i + 2) % 3]))
            for i in range(3)
        ]
    )
    bounds = np.ceil(r_max / widths + 0.5).astype(int)
    grids = np.meshgrid(*[np.arange(-m, m + 1) for m in bounds], indexing='ij')
    return np.stack([g.ravel() for g in grids], axis=1)


def compute_reference_rdf(phase_or_crystal, pair=('Fe', 'O'), r_max=6.0, n_bins=200):
    if isinstance(phase_or_crystal, str):
        if phase_or_crystal not in CRYSTAL_DB:
            return None
        crystal = CRYSTAL_DB[phase_or_crystal]
        phase_key = phase_or_crystal
    elif isinstance(phase_or_crystal, dict):
        crystal = phase_or_crystal
        phase_key = crystal.get('name', 'custom')
    else:
        return None

    cell = np.asarray(crystal['cell'], dtype=float)
    atoms_list = crystal['atoms']
    elements = np.array([elem for elem, _ in atoms_list], dtype=object)
    frac_all = np.array([frac for _, frac in atoms_list], dtype=float).reshape(-1, 3)

    elem_a, elem_b = pair
    frac_a = frac_all[elements == elem_a]
    frac_b = frac_all[elements == elem_b]
    if len(frac_a) == 0 or len(frac_b) == 0:
        return None

    offsets = _lattice_image_offsets(cell, r_max)
    vol = abs(float(np.linalg.det(cell)))

    dr = r_max / n_bins
    hist = np.zeros(n_bins)

    for fa in frac_a:
        frac_d = frac_b - fa
        frac_d -= np.round(frac_d)
        d = (frac_d[:, None, :] + offsets[None, :, :]) @ cell
        r = np.linalg.norm(d, axis=2).ravel()
        valid = (r > 0.01) & (r < r_max)
        bi = (r[valid] / dr).astype(int)
        bi = bi[bi < n_bins]
        np.add.at(hist, bi, 1)

    bins_edge = np.linspace(0, r_max, n_bins + 1)
    r_centers = (bins_edge[:-1] + bins_edge[1:]) / 2
    shell_vol = (4 / 3) * np.pi * (bins_edge[1:] ** 3 - bins_edge[:-1] ** 3)
    rho_b = len(frac_b) / vol
    g = hist / (len(frac_a) * shell_vol * rho_b)

    return {
        'r': r_centers,
        'g': g,
        'label': crystal['name'],
        'phase': phase_key,
    }


def get_available_phases():
    return [(k, v['name']) for k, v in CRYSTAL_DB.items()]


def get_phases_for_pair(pair=('Fe', 'O')):
    result = []
    elem_a, elem_b = pair
    for key, crystal in CRYSTAL_DB.items():
        elements_in_crystal = set(e for e, _ in crystal['atoms'])
        if elem_a in elements_in_crystal and elem_b in elements_in_crystal:
            result.append(key)
    return result
