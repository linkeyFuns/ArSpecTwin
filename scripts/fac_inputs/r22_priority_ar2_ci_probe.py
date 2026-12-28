"""Offline FAC probe for Ar II 3p4 3d priority levels; no model admission."""

import math

from pfac import fac

fac.SetAtom("Ar")
fac.Config("1s2 2s2 2p6 3s2 3p5", group="g")
fac.Config("1s2 2s2 2p6 3s2 3p4 3d1", group="d")
fac.Config("1s2 2s2 2p6 3s2 3p4 4p1", group="p")
fac.Config("1s2 2s2 2p6 3s2 3p4", group="ion")
fac.ConfigEnergy(0)
fac.OptimizeRadial(["g"])
fac.ConfigEnergy(1)
fac.Structure("priority.lev.b", ["g", "d", "p", "ion"])
fac.MemENTable("priority.lev.b")
fac.PrintTable("priority.lev.b", "priority.lev", 1)
grid = [math.exp(math.log(0.05) + math.log(200 / 0.05) * i / 31) for i in range(32)]
fac.SetCIEGrid(grid)
fac.CITable("priority.ci.b", ["d", "p"], ["ion"])
fac.MaxwellRate("priority.ci.b", "priority.cir", -1, -1, [1, 1.5, 2, 2.5, 3, 3.5, 4, 4.5])
print("R22_PRIORITY_CI_PROBE_OK", flush=True)
