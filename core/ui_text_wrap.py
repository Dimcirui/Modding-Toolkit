"""Wrap a label's text to a pixel width, for dialogs of fixed width.

``invoke_props_dialog`` takes its width from the ``width`` argument alone: a label
wider than that is clipped, never wrapped, and never widens the popup.  So a long
note has to be broken into several labels by the caller, by its measured width.

From NLboom0258's DMC5 batch-export dialog (games/dmc5/batch_export_ui.py in his
fork), moved here so every scheme dialog can use it.  The built-in table is blf's
measurement of Blender's default UI font at ``blf.size(0, 11)``: half-width glyphs
are not one width (l/i 3, s/_ 6, 0/h 7, A 8, M 10, W 11), and estimating them
with one number breaks lines early.  ``measure`` re-measures with blf when it can,
so a changed UI font size, DPI or font is followed.

Widths are in "pixels at ui_scale 1", the unit ``DETAIL_PX`` is in.
"""

#: blf.dimensions of the printable ASCII range, default UI font, size 11.
CHAR_PX = {
    " ": 3, "!": 3, '"': 5, "#": 7, "$": 7, "%": 11, "&": 7, "'": 3,
    "(": 4, ")": 4, "*": 7, "+": 7, ",": 3, "-": 7, ".": 3, "/": 4,
    "0": 7, "1": 7, "2": 7, "3": 7, "4": 7, "5": 7, "6": 7, "7": 7,
    "8": 7, "9": 7, ":": 3, ";": 3, "<": 7, "=": 7, ">": 7, "?": 6,
    "@": 11, "A": 8, "B": 7, "C": 8, "D": 8, "E": 7, "F": 7, "G": 8,
    "H": 8, "I": 5, "J": 6, "K": 8, "L": 6, "M": 10, "N": 8, "O": 8,
    "P": 7, "Q": 8, "R": 7, "S": 7, "T": 7, "U": 8, "V": 8, "W": 11,
    "X": 8, "Y": 8, "Z": 7, "[": 4, "\\": 4, "]": 4, "^": 5, "_": 6,
    "`": 4, "a": 6, "b": 7, "c": 6, "d": 7, "e": 6, "f": 4, "g": 7,
    "h": 7, "i": 3, "j": 4, "k": 6, "l": 3, "m": 10, "n": 7, "o": 7,
    "p": 7, "q": 7, "r": 4, "s": 6, "t": 4, "u": 7, "v": 6, "w": 9,
    "x": 6, "y": 6, "z": 6, "{": 4, "|": 4, "}": 4, "~": 7,
}
#: CJK / full-width glyphs, measured all but uniform.
PX_CJK = 11
#: anything else (rare half-width glyphs).
PX_FALLBACK = 7
#: text width of the scheme dialog's detail column at ui_scale 1: a 600 px popup
#: split 0.35 / 0.65, less the box and label margins.
DETAIL_PX = 340
#: below this much room after the id, the note goes on lines of its own.
MIN_BODY_PX = 40


class Metrics:
    """Glyph widths: the built-in table, or blf's (see ``measure``)."""

    def __init__(self):
        self.ascii = dict(CHAR_PX)
        self.cjk = float(PX_CJK)
        self.fallback = float(PX_FALLBACK)

    def char(self, ch):
        px = self.ascii.get(ch)
        if px is not None:
            return px
        return self.cjk if ord(ch) > 0x2E7F else self.fallback

    def text(self, s):
        return sum(self.char(ch) for ch in s)

    def wrap(self, s, max_px):
        """*s* in lines no wider than *max_px*.  Broken at any character:
        Chinese has no spaces to break at."""
        lines, cur, cur_w = [], "", 0
        for ch in s:
            cw = self.char(ch)
            if cur and cur_w + cw > max_px:
                lines.append(cur)
                cur, cur_w = "", 0
            cur += ch
            cur_w += cw
        if cur:
            lines.append(cur)
        return lines or [""]


def ui_scale(context):
    """Preferences > Interface > Resolution Scale: fonts and pixels grow together."""
    prefs = getattr(context, "preferences", None)
    sys_prefs = getattr(prefs, "system", None) if prefs is not None else None
    return float(getattr(sys_prefs, "ui_scale", 1.0) or 1.0)


def measure(context, scale):
    """Metrics measured with blf at the current widget font size, or the built-in
    table when blf is not there to ask.  Once per dialog is enough: the UI font
    size cannot change while a dialog is open."""
    metrics = Metrics()
    try:
        import blf
        points = 11.0
        prefs = getattr(context, "preferences", None)
        styles = getattr(prefs, "ui_styles", None) if prefs is not None else None
        if styles is not None:
            points = float(getattr(styles[0].widget, "points", 11.0) or 11.0)
        blf.size(0, points * scale)
        for code in range(32, 127):
            ch = chr(code)
            metrics.ascii[ch] = blf.dimensions(0, ch)[0] / scale
        metrics.cjk = blf.dimensions(0, "中")[0] / scale
        metrics.fallback = metrics.ascii.get("n", metrics.fallback)
    except Exception:  # noqa: BLE001 - no blf / no font: keep the table
        pass
    return metrics


def note_lines(entry_id, note, metrics, scale=1.0, avail_px=DETAIL_PX):
    """The label texts for an entry's id and its note.

    The first line is ``"<id>  <note start>"``, and continuation lines are
    indented with spaces to where the note starts.  When the id leaves too little
    room, the id gets a line to itself and the note wraps at the full width."""
    if not note:
        return [entry_id]
    avail = avail_px / (scale or 1.0)
    prefix = f"{entry_id}  "
    indent_px = metrics.text(prefix)
    body = avail - indent_px
    if body < MIN_BODY_PX:
        return [entry_id] + metrics.wrap(note, max(float(MIN_BODY_PX), avail))
    indent = " " * max(1, int(indent_px / metrics.char(" ")))
    lines = metrics.wrap(note, body)
    return [prefix + lines[0]] + [indent + ln for ln in lines[1:]]
