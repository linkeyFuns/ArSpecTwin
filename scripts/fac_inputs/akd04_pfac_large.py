from __future__ import annotations

import json
from pathlib import Path

from pfac import fac

work = Path.cwd()
work.mkdir(parents=True, exist_ok=True)
fac.SetAtom("Ar")
fac.Config("1s2 2s2 2p6 3s2 3p5", group="g")
fac.Config("1s2 2s2 2p6 3s2 3p4 4s1", group="s")
fac.Config("1s2 2s2 2p6 3s2 3p4 4p1", group="p")
fac.Config("1s2 2s2 2p6 3s2 3p4 3d1", group="d")
fac.Config("1s2 2s2 2p6 3s2 3p4 5s1", group="s5")
fac.Config("1s2 2s2 2p6 3s2 3p4 5p1", group="p5")
fac.Config("1s2 2s2 2p6 3s2 3p4 4d1", group="d4")
fac.ConfigEnergy(0)
fac.OptimizeRadial(["g"])
fac.ConfigEnergy(1)
fac.Structure("ar2_pfac_large.lev.b", ["g", "s", "p", "d", "s5", "p5", "d4"])
fac.MemENTable("ar2_pfac_large.lev.b")
fac.PrintTable("ar2_pfac_large.lev.b", "ar2_pfac_large.lev", 1)
fac.CETable("ar2_pfac_large.ce.b", ["g"], ["s", "p", "d"])
te = [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5]
fac.MaxwellRate("ar2_pfac_large.ce.b", "ar2_pfac_large.cer", -1, -1, te)
print("PFAC_LARGE_OK")
