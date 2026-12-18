#!/usr/bin/env python3
import sys


def annotate(path, labels):
    with open(path) as handle:
        lines = handle.read().split('\n')
    out = []
    in_masses = False
    for line in lines:
        stripped = line.strip()
        if stripped == 'Masses':
            in_masses = True
        elif in_masses and stripped and stripped[0].isalpha():
            in_masses = False
        if in_masses and stripped and stripped[0].isdigit() and '#' not in stripped:
            type_id = int(stripped.split()[0])
            line = f'{stripped} # {labels[type_id - 1]}'
        out.append(line)
    with open(path, 'w') as handle:
        handle.write('\n'.join(out))


if __name__ == '__main__':
    annotate(sys.argv[1], sys.argv[2:])
