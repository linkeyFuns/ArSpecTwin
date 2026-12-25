# ruff: noqa: E501, E741, E402
import sys
import time

from pfac import fac

chunk = int(sys.argv[1])
N_RANGES = [(11, 12), (13, 14), (15, 16), (17, 18), (19, 20)]
n_lo, n_hi = N_RANGES[chunk]
work = f'spdc{chunk}'
fac.SetAtom('Ar')
LOW11 = {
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
}
FG = {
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
CONFIGS = dict(LOW11)
CONFIGS.update(FG)
ALL_SPD = {}
for n in range(11, 21):
    for l in ('s', 'p', 'd'):
        name = f'n{n}{l}'
        ALL_SPD[name] = f'1s2 2s2 2p6 3s2 3p5 {n}{l}1'
CONFIGS.update(ALL_SPD)
CONFIGS['ion'] = '1s2 2s2 2p6 3s2 3p5'
LOWER = ['g', 's', 'p', 's5', 'd4']
UPPER = [f'n{n}{l}' for n in range(n_lo, n_hi + 1) for l in ('s', 'p', 'd')]
for k, v in CONFIGS.items():
    fac.Config(v, group=k)
fac.ConfigEnergy(0)
fac.OptimizeRadial(['g'])
fac.ConfigEnergy(1)
t = time.time()
fac.Structure(work + '.lev.b', list(CONFIGS.keys()))
print('STRUCT_S', time.time() - t, flush=True)
fac.MemENTable(work + '.lev.b')
fac.PrintTable(work + '.lev.b', work + '.lev', 1)
t = time.time()
fac.CETable(work + '.ce', LOWER, UPPER)
fac.MaxwellRate(work + '.ce', work + '.cer', -1, -1, [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5])
print('CE_S', time.time() - t, flush=True)
print(f'CRV13_SPD_CE_CHUNK_{chunk}_OK', flush=True)
