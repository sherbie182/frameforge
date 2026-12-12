"""Build FrameForge's AS/NZS steel member table (freecad/frameforge/resources/profiles/steel_asnzs.json).

Sources:
  UB, UC, PFC, EA, UA, and SHS, RHS and CHS dimensions: the SPACE GASS 14.5 standard section library
  "Aust300" (LIBRARY_SECTION_Aust300.sls, "Australian Standard Sections (Grade 300 - Liberty 9 Ed)"), which
  carries the Liberty (formerly OneSteel/InfraBuild) Hot Rolled and Structural Steel Products 9th edition tables
  and the Austube Mills hollow section tables. Sections SPACE GASS marks "Obsolete" are left out.
  SHS C350L0: also the sizes in an Orrcon catalogue size list (CSV: size, b_mm, t_mm, ro_mm, ri_mm, area_mm2,
  kg_m_calc, kg_m_catalogue, struck_in_source), for the sizes the SPACE GASS library lacks.

Fields per size, as FrameForge reads them:
  I sections (UB, UC; drawn as FrameForge's IPE): Height d, Width bf, Thickness tw, Flange Thickness tf,
    Radius1 root radius r1.
  PFC (drawn as UPE): Width d, Height bf, Thickness tw, Flange Thickness tf, Radius1 r1, Radius2 0.
  EA, UA (drawn as FrameForge's angles): Height long leg, Width short leg, Thickness t, Radius1 root r1,
    Radius2 0. The tables give no toe radius, so toes are sharp.
  SHS, RHS: Height d, Width b, Thickness t, Radius1 outside corner ro, Radius2 inside corner ri, by the usual
    Australian rule: ro = 2t for t <= 3, 2.5t above, ri = ro - t (150x150x6.0 is ro 15, ri 9). The SPACE GASS
    library agrees except where DISAGREE lists it; the rule wins there.
  CHS (drawn as Pipe): Height outside diameter, Thickness t.
  Weight: kg/m. UB and UC: the catalogue mass in the designation (150 UB 14.0 is 14.0). SHS C350L0 sizes in
    the Orrcon list: its catalogue kg/m. Everything else: area from the library x 7850 kg/m3, to 2 dp.
Grades: UB, UC, PFC, EA, UA AS/NZS 3679.1-300; hollows AS/NZS 1163 C250L0, C350L0 or C450L0 by library group.

Usage: py -I make_asnzs_profiles.py <Aust300.sls> <SHS csv> <out.json>
"""
import csv
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

RHO_KG_MM2_M = 7850e-6  # kg/m per mm2 of area
DISAGREE = []
LIB = "SPACE GASS 14.5 Aust300 library (Liberty Hot Rolled and Structural Steel Products 9th ed.; Austube Mills hollow sections)"
ORRCON = "Orrcon catalogue SHS C350L0 sizes"


def num(x):
    return float(x or 0)


def fmt(x):
    return f"{x:.3f}".rstrip("0").rstrip(".")


def t1(x):
    """Hollow section thickness the way the catalogues print it: 6.0, 2.5, 12.5."""
    return f"{x:.1f}"


def sections(root, group):
    for g in root.find("Groups"):
        if g.findtext("Name") == group:
            for s in g.findall(".//Section"):
                if s.findtext("Availablility") == "Obsolete":
                    continue
                sh = s.find("Shapes/Shape")
                yield s.findtext("Name"), num(s.findtext("SectionProperties/A")), {
                    k: num(sh.findtext(k)) for k in ("D", "Bt", "Bb", "Tt", "Tb", "Tw", "Rr")}
            return
    raise KeyError(group)


def weight(area):
    return f"{area * RHO_KG_MM2_M:.2f}"


def nominal(name):
    """Designation numbers from a library name: "150*100*12 UA" -> [150, 100, 12]."""
    head = name.split()[0].replace("*", "x")
    return [float(v) for v in head.split("x")]


def family(norm, material, shape, sizes, fillet=True, source=LIB):
    return {"norm": norm, "unit": "Metric Units", "fillet": fillet, "material": material, "shape": shape,
            "image_material": "Metal", "source": source, "sizes": sizes}


def build(sls, shs_csv):
    root = ET.parse(sls).getroot()
    out = {}

    def i_sections(group):
        sizes = {}
        for name, a, d in sections(root, group):
            sizes[name] = {"Height": fmt(d["D"]), "Width": fmt(d["Bt"]), "Thickness": fmt(d["Tw"]),
                           "Flange Thickness": fmt(d["Tt"]), "Radius1": fmt(d["Rr"]),
                           "Weight": f"{float(name.split()[-1]):.2f}"}
        return dict(sorted(sizes.items(), key=lambda kv: (float(kv[1]["Height"]), float(kv[1]["Weight"]))))

    out["UB"] = family("AS/NZS 3679.1", "AS/NZS 3679.1-300", "IPE", i_sections("Universal beams"))
    out["UC"] = family("AS/NZS 3679.1", "AS/NZS 3679.1-300", "IPE", i_sections("Universal columns"))

    pfc = {}
    for name, a, d in sections(root, "Parallel flange channels"):
        pfc[name] = {"Width": fmt(d["D"]), "Height": fmt(d["Bt"]), "Thickness": fmt(d["Tw"]),
                     "Flange Thickness": fmt(d["Tt"]), "Radius1": fmt(d["Rr"]), "Radius2": "0", "Weight": weight(a)}
    out["PFC"] = family("AS/NZS 3679.1", "AS/NZS 3679.1-300", "UPE",
                        dict(sorted(pfc.items(), key=lambda kv: float(kv[1]["Width"]))))

    def angles(group, unequal):
        sizes = {}
        for name, a, d in sections(root, group):
            n = nominal(name)
            long_leg = d["D"]
            short_leg = d["Bb"] if unequal else d["D"]
            label = (f"{fmt(n[0])}x{fmt(n[1])}x{fmt(n[2])} UA" if unequal
                     else f"{fmt(n[0])}x{fmt(n[0])}x{fmt(n[1])} EA")
            sizes[label] = {"Height": fmt(long_leg), "Width": fmt(short_leg), "Thickness": fmt(d["Tw"]),
                            "Radius1": fmt(d["Rr"]), "Radius2": "0", "Weight": weight(a)}
        return dict(sorted(sizes.items(), key=lambda kv: tuple(float(v) for v in kv[0].split()[0].split("x"))))

    out["EA"] = family("AS/NZS 3679.1", "AS/NZS 3679.1-300", "Equal Leg Angles", angles("Equal angles", False))
    out["UA"] = family("AS/NZS 3679.1", "AS/NZS 3679.1-300", "Unequal Leg Angles", angles("Unequal angles", True))

    def hollow(d_, b_, t_, ri, area, name):
        ro = 2 * t_ if t_ <= 3 else 2.5 * t_
        if abs((ro - t_) - ri) > 0.01:
            DISAGREE.append(f"{name}: library ri {fmt(ri)}, rule ri {fmt(ro - t_)}")
        return {"Height": fmt(d_), "Width": fmt(b_), "Thickness": fmt(t_), "Radius1": fmt(ro),
                "Radius2": fmt(ro - t_), "Weight": weight(area)}

    def hollow_family(group, grade, kind):
        sizes = {}
        for name, a, d in sections(root, group):
            depth, t = d["D"], d["Tw"]
            width = d["D"] if kind == "SHS" else d["Bt"]
            label = f"{fmt(depth)}x{fmt(width)}x{t1(t)} {kind}"
            sizes[label] = hollow(depth, width, t, d["Rr"], a, f"{label} {grade}")
        return sizes

    def key_hollow(kv):
        return tuple(float(v) for v in kv[0].split()[0].split("x"))

    shs350 = hollow_family("SHS (Grade 350)", "C350L0", "SHS")
    added = []
    with open(shs_csv, newline="") as fd:
        for r in csv.DictReader(fd):
            if r["struck_in_source"].strip().lower() != "no":
                continue
            b, t = float(r["b_mm"]), float(r["t_mm"])
            key = f"{fmt(b)}x{fmt(b)}x{t1(t)} SHS"
            if key in shs350:
                shs350[key]["Weight"] = f"{float(r['kg_m_catalogue']):.2f}"
            else:
                ro, ri = float(r["ro_mm"]), float(r["ri_mm"])
                shs350[key] = {"Height": fmt(b), "Width": fmt(b), "Thickness": fmt(t), "Radius1": fmt(ro),
                               "Radius2": fmt(ri), "Weight": weight(float(r["area_mm2"]))}
                added.append(key)
    for kind, grades in (("SHS", (("350", "C350L0"), ("450", "C450L0"))),
                         ("RHS", (("350", "C350L0"), ("450", "C450L0")))):
        for g, grade in grades:
            sizes = shs350 if (kind, g) == ("SHS", "350") else hollow_family(f"{kind} (Grade {g})", grade, kind)
            src = LIB + ("; " + ORRCON if (kind, g) == ("SHS", "350") else "")
            out[f"{kind} {grade}"] = family("AS/NZS 1163", f"AS/NZS 1163 {grade}",
                                            "Square Hollow" if kind == "SHS" else "Rectangular Hollow",
                                            dict(sorted(sizes.items(), key=key_hollow)), source=src)
    for g, grade in (("250", "C250L0"), ("350", "C350L0")):
        sizes = {}
        for name, a, d in sections(root, f"CHS (Grade {g})"):
            sizes[f"{fmt(d['D'])}x{t1(d['Tw'])} CHS"] = {"Height": fmt(d["D"]), "Thickness": fmt(d["Tw"]),
                                                         "Weight": weight(a)}
        out[f"CHS {grade}"] = family("AS/NZS 1163", f"AS/NZS 1163 {grade}", "Pipe",
                                     dict(sorted(sizes.items(), key=key_hollow)), fillet=False)
    return out, added


def main(sls, shs_csv, dest):
    data, added = build(sls, shs_csv)
    Path(dest).write_text(json.dumps(data, indent=4) + "\n", encoding="utf-8")
    for k, v in data.items():
        print(f"{k}: {len(v['sizes'])}")
    print("SHS C350L0 added from the Orrcon list:", added)
    print(f"corner radius disagreements ({len(DISAGREE)}):", DISAGREE)


if __name__ == "__main__":
    main(*sys.argv[1:4])
