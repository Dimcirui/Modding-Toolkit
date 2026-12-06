"""Bake assets/pinyin_kmandarin.txt from the Unicode Unihan database.

    python scripts/bake_pinyin.py path/to/Unihan.zip

Source: https://www.unicode.org/Public/UCD/latest/ucd/Unihan.zip, field
kMandarin of Unihan_Readings.txt (every CJK ideograph with a Mandarin reading,
Japanese-only forms such as 髪 included). Only the first reading is kept, tone
marks are stripped and ü is written v, which is all a name transliteration
needs. Output groups characters by syllable, one line per syllable, so the
file stays small and diffable.
"""

import collections
import sys
import unicodedata
import zipfile

OUT = "assets/pinyin_kmandarin.txt"


def plain(reading):
    s = unicodedata.normalize("NFKD", reading)
    out, prev = [], ""
    for ch in s:
        if ch == "\u0308" and prev == "u":      # ü -> v
            out[-1] = "v"
        elif not unicodedata.combining(ch):
            out.append(ch)
        prev = ch if not unicodedata.combining(ch) else prev
    return "".join(out).lower()


def main(zip_path):
    z = zipfile.ZipFile(zip_path)
    text = z.read("Unihan_Readings.txt").decode("utf-8")
    header = [l for l in text.splitlines()[:40] if l.startswith("#")]
    by_syl = collections.defaultdict(list)
    for line in text.splitlines():
        if "\tkMandarin\t" not in line:
            continue
        code, _field, value = line.split("\t", 2)
        ch = chr(int(code[2:], 16))
        syl = plain(value.split()[0])
        if syl.isascii() and syl.isalpha():
            by_syl[syl].append(ch)
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# Mandarin reading per CJK ideograph, for transliterating names to ASCII.\n")
        fh.write("# Baked by scripts/bake_pinyin.py from Unihan_Readings.txt (field kMandarin,\n")
        fh.write("# first reading, tone marks stripped, u-umlaut as v). One line per syllable.\n")
        fh.write("# Source header, including the Unicode license notice:\n")
        for l in header:
            fh.write(l + "\n")
        for syl in sorted(by_syl):
            fh.write(syl + "\t" + "".join(by_syl[syl]) + "\n")
    print(f"{sum(map(len, by_syl.values()))} characters, {len(by_syl)} syllables -> {OUT}")


if __name__ == "__main__":
    main(sys.argv[1])
