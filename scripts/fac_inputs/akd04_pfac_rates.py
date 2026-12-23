"""FAC pfac Ar II effective collision strengths and Maxwellian rate check (research only)."""
from __future__ import annotations

import json
import os
from pathlib import Path

from pfac import fac

work = Path.cwd()
work.mkdir(parents=True, exist_ok=True)
fac.SetAtom("Ar")
fac.Config("1s2 2s2 2p6 3s2 3p5", group="g")
fac.Config("1s2 2s2 2p6 3s2 3p4 4s1", group="s")
fac.Config("1s2 2s2 2p6 3s2 3p4 4p1", group="p")
fac.Config("1s2 2s2 2p6 3s2 3p4 3d1", group="d")
fac.Config("1s2 2s2 2p6 3s2 3p4", group="ion")
fac.ConfigEnergy(0)
fac.OptimizeRadial(["g"])
fac.ConfigEnergy(1)
fac.Structure("ar2_pfac.lev.b", ["g", "s", "p", "d", "ion"])
fac.MemENTable("ar2_pfac.lev.b")
fac.PrintTable("ar2_pfac.lev.b", "ar2_pfac.lev", 1)
fac.CETable("ar2_pfac.ce.b", ["g"], ["s", "p", "d"])
fac.CITable("ar2_pfac.ci.b", ["g"], ["ion"])
te = [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5]
fac.MaxwellRate("ar2_pfac.ce.b", "ar2_pfac.cer", -1, -1, te)
fac.MaxwellRate("ar2_pfac.ci.b", "ar2_pfac.cir", -1, -1, te)
(work / "pfac_meta.json").write_text(json.dumps({
    "temperatures_eV": te,
    "configs": ["3s2 3p5", "3s2 3p4 4s", "3s2 3p4 4p", "3s2 3p4 3d", "3s2 3p4"],
    "outputs": ["ar2_pfac.lev", "ar2_pfac.cer", "ar2_pfac.cir"],
}, indent=2) + "\n", encoding="utf-8")
print("PFAC_RATES_OK")
