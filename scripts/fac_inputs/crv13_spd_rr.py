# ruff: noqa: E501, E741, E402
from pfac import fac

work = 'crv13_spd_rr'
fac.SetAtom('Ar')
CONFIGS = {
    'g': '1s2 2s2 2p6 3s2 3p6',
    's': '1s2 2s2 2p6 3s2 3p5 4s1',
    'p': '1s2 2s2 2p6 3s2 3p5 4p1',
    'd3': '1s2 2s2 2p6 3s2 3p5 3d1',
    's5': '1s2 2s2 2p6 3s2 3p5 5s1',
    'p5': '1s2 2s2 2p6 3s2 3p5 5p1',
    'd4': '1s2 2s2 2p6 3s2 3p5 4d1',
    'd5': '1s2 2s2 2p6 3s2 3p5 5d1',
    'd6': '1s2 2s2 2p6 3s2 3p5 6d1',
    'f4': '1s2 2s2 2p6 3s2 3p5 4f1',
    'f5': '1s2 2s2 2p6 3s2 3p5 5f1',
    'f6': '1s2 2s2 2p6 3s2 3p5 6f1',
    'f7': '1s2 2s2 2p6 3s2 3p5 7f1',
    'f8': '1s2 2s2 2p6 3s2 3p5 8f1',
    'f9': '1s2 2s2 2p6 3s2 3p5 9f1',
    'g5': '1s2 2s2 2p6 3s2 3p5 5g1',
    'g6': '1s2 2s2 2p6 3s2 3p5 6g1',
    'g7': '1s2 2s2 2p6 3s2 3p5 7g1',
    'g8': '1s2 2s2 2p6 3s2 3p5 8g1',
    'g9': '1s2 2s2 2p6 3s2 3p5 9g1',
    'h6': '1s2 2s2 2p6 3s2 3p5 6h1',
    'h7': '1s2 2s2 2p6 3s2 3p5 7h1',
    'i7': '1s2 2s2 2p6 3s2 3p5 7i1',
}
LOWER = ['g', 's', 'p', 'd3', 's5', 'p5', 'd4', 'd5', 'd6', 'f4', 'f5', 'f6', 'f7', 'f8', 'f9', 'g5', 'g6', 'g7', 'g8', 'g9', 'h6', 'h7', 'i7']
for n in range(11, 21):
    for l in ('s', 'p', 'd'):
        name = f'n{n}{l}'
        CONFIGS[name] = f'1s2 2s2 2p6 3s2 3p5 {n}{l}1'
        LOWER.append(name)
CONFIGS['ar2_ground'] = '1s2 2s2 2p6 3s2 3p5'
for name, value in CONFIGS.items():
    fac.Config(value, group=name)
fac.ConfigEnergy(0)
fac.OptimizeRadial(['g'])
fac.ConfigEnergy(1)
fac.Structure(work + '.lev.b', list(CONFIGS.keys()))
fac.MemENTable(work + '.lev.b')
fac.PrintTable(work + '.lev.b', work + '.lev', 1)
import numpy as np

grid = list(np.geomspace(1.0e-4, 1.0, 32)) + list(np.geomspace(1.0, 200.0, 32)[1:])
fac.SetPEGrid(grid)
fac.RRTable(work + '.rr.b', LOWER, ['ar2_ground'])
fac.PrintTable(work + '.rr.b', work + '.rr', 1)
print('CRV13_SPD_RR_OK', flush=True)
