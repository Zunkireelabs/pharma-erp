"""One-off builder of scripts/bs_table.json from THREE independent B.S. calendar libraries (data files only, no library code is run):
  A  nepali-datetime 1.0.8.5 (PyPI) data/calendar_bs.csv      (1 Baisakh 1975 = 13 Apr 1918)
  B  nepali-date-converter 3.4.2 (npm) dist/lib/date-config.js
  C  nepali-date-library 1.1.16 (npm) dist/index.cjs
Usage: python3 -I scripts/build_bs_table.py <dir with A unzipped> <dir with B unpacked 'package'> <dir with C unpacked 'package'>
A year is VERIFIED (printed on bills) only if A, B and C all give the same 12 month lengths. Others are kept, flagged unverified."""
import csv, datetime, json, os, re, sys

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bs_table.json")
FIRST, LAST_WANTED = 2080, 2095


def load(a_dir, b_dir, c_dir):
    rows = list(csv.reader(open(os.path.join(a_dir, "nepali_datetime", "data", "calendar_bs.csv"))))
    A = {int(r[0]): [int(x) for x in r[1:13]] for r in rows[1:] if r[0].isdigit()}
    js = open(os.path.join(b_dir, "dist", "lib", "date-config.js")).read()
    B = {int(m.group(1)): [int(x) for x in re.findall(r":\s*(\d+)", m.group(2))] for m in re.finditer(r"'(\d{4})': \{([^}]*)\}", js)}
    c = open(os.path.join(c_dir, "dist", "index.cjs")).read()
    C = {int(m.group(1)): [int(x) for x in m.group(2).split(",")] for m in re.finditer(r"year:(\d{4}),days:\[([^\]]*)\]", c)}
    return A, B, C


def build(A, B, C):
    d = datetime.date(1918, 4, 13)  # 1 Baisakh 1975 B.S. in source A
    start = {}
    for y in range(1975, 2101):
        start[y] = d
        d += datetime.timedelta(days=sum(A[y]))
    verified, unverified = {}, {}
    for y in range(FIRST, LAST_WANTED + 1):
        a, b, c = A.get(y), B.get(y), C.get(y)
        agree = [n for n, x in (("A", a), ("B", b), ("C", c)) if x is not None and x == a]
        if a is not None and a == b == c and y <= 2084:
            verified[str(y)] = a
        else:
            who = {"A": a, "B": b, "C": c}
            note = ("sources agree for this year but it is beyond the range checked against all three" if a == b == c
                    else "sources DISAGREE: " + "; ".join(f"{k}={v}" for k, v in who.items() if v is not None) if len({tuple(v) for v in who.values() if v}) > 1
                    else "only one source has this year")
            unverified[str(y)] = {"days": a, "note": note, "agreeing_sources": agree}
    end = start[max(int(y) for y in verified) + 1] - datetime.timedelta(days=1)
    return {
        "about": "B.S. month lengths. Bills print a B.S. date ONLY for verified_years (all three sources agree); other dates print blank. Never a guess.",
        "sources": ["A: nepali-datetime 1.0.8.5 (PyPI) calendar_bs.csv", "B: nepali-date-converter 3.4.2 (npm) date-config.js", "C: nepali-date-library 1.1.16 (npm) index.cjs"],
        "anchor": {"bs": "2080-01-01", "ad": start[2080].isoformat()},
        "anchor_check": {"2000-01-01": start[2000].isoformat(), "2083-01-01": start[2083].isoformat(), "1975-01-01 (source A's own anchor)": "1918-04-13"},
        "verified_until_ad": end.isoformat(),
        "verified_years": verified,
        "unverified_years": unverified,
    }


if __name__ == "__main__":
    t = build(*load(*sys.argv[1:4]))
    json.dump(t, open(OUT, "w"), indent=1)
    print("wrote", OUT, "verified", sorted(t["verified_years"]), "until", t["verified_until_ad"])
