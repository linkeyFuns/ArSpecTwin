# ruff: noqa: E501, E741, E402
import sys

from pfac import fac

chunk = int(sys.argv[1])
N_RANGES = [(11, 12), (13, 14), (15, 16), (17, 18), (19, 20)]
n_lo, n_hi = N_RANGES[chunk]
work = 'oldce'
fac.SetAtom('Ar')
CONFIGS = {
    'g': '1s2 2s2 2p6 3s2 3p6',
    's': '1s2 2s2 2p6 3s2 3p5 4s1',
    'p': '1s2 2s2 2p6 3s2 3p5 4p1',
    's5': '1s2 2s2 2p6 3s2 3p5 5s1',
    'd4': '1s2 2s2 2p6 3s2 3p5 4d1',
}
for n in range(n_lo, n_hi + 1):
    for l in ('s', 'p', 'd'):
        CONFIGS[f'n{n}{l}'] = f'1s2 2s2 2p6 3s2 3p5 {n}{l}1'
for k, v in CONFIGS.items():
    fac.Config(v, group=k)
fac.ConfigEnergy(0)
fac.OptimizeRadial(['g'])
fac.ConfigEnergy(1)
fac.Structure(work + '.lev.b', list(CONFIGS.keys()))
fac.MemENTable(work + '.lev.b')
fac.PrintTable(work + '.lev.b', work + '.lev', 1)
print('OLD_STRUCT_OK', chunk)
