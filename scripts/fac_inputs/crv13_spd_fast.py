# ruff: noqa: E501, E741, E402
import time

from pfac import fac

work = 'spd'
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
    'ion': '1s2 2s2 2p6 3s2 3p5',
}
SPD_HIGH = []
for n in range(11, 21):
    for l in ('s', 'p', 'd'):
        name = f'n{n}{l}'
        CONFIGS[name] = f'1s2 2s2 2p6 3s2 3p5 {n}{l}1'
        SPD_HIGH.append(name)
LOW = ['g', 's', 'p', 'd3', 's5', 'p5', 'd4', 'd5', 'd6', 'f4', 'f5']
FG = ['f6', 'f7', 'f8', 'f9', 'g5', 'g6', 'g7', 'g8', 'g9', 'h6', 'h7', 'i7']
BOUND = LOW + FG + SPD_HIGH
for k, v in CONFIGS.items():
    fac.Config(v, group=k)
fac.ConfigEnergy(0)
fac.OptimizeRadial(['g'])
fac.ConfigEnergy(1)
t = time.time()
fac.Structure(work + '.lev.b', BOUND + ['ion'])
print('STRUCT_S', time.time() - t, flush=True)
fac.MemENTable(work + '.lev.b')
fac.PrintTable(work + '.lev.b', work + '.lev', 1)
t = time.time()
fac.TransitionTable(work + '.tr', BOUND, SPD_HIGH)
fac.PrintTable(work + '.tr', work + '.tr.txt', 1)
print('TR_S', time.time() - t, flush=True)
t = time.time()
fac.CITable(work + '.ci', BOUND, ['ion'])
fac.PrintTable(work + '.ci', work + '.ci.txt', 1)
fac.MaxwellRate(work + '.ci', work + '.cir', -1, -1, [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5])
print('CI_S', time.time() - t, flush=True)
print('CRV13_SPD_FAST_OK', flush=True)
