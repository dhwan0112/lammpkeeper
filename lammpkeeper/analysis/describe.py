def describe_frame_window(window):
    n = int(window['n_frames'])
    if n == 0 or window.get('first_step') is None:
        return '0 frames'
    word = 'frame' if n == 1 else 'frames'
    return (
        f"{window.get('selection', 'last')} {n} {word} "
        f"(steps {window['first_step']}\u2013{window['last_step']})"
    )


def describe_time_basis(basis):
    text = f"dt_fs={float(basis['dt_fs']):g} fs ({basis['source']}"
    if basis['source'] == 'guessed':
        text += ', not confirmed by an input or log'
    if basis.get('note'):
        text += f": {basis['note']}"
    return text + ')'
