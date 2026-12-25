# ruff: noqa: E501, E741, E402
import time

from pfac import fac

work = 'spdce'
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
}
LOWER = ['g', 's', 'p', 'd3', 's5', 'p5', 'd4', 'd5', 'd6', 'f4', 'f5']
UPPER = []
for n in range(11, 21):
    for l in ('s', 'p', 'd'):
        name = f'n{n}{l}'
        CONFIGS[name] = f'1s2 2s2 2p6 3s2 3p5 {n}{l}1'
        UPPER.append(name)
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
print('CRV13_SPD_CE_OK', flush=True)
