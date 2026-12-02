"""Prepare additive learning evidence from saved arrays; no physical solves or forwards."""
from pathlib import Path
import csv
import hashlib
import json
import math

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run():
    old = json.loads((ROOT / 'docs/assets/project_structure_manual_20261029/inventory.json').read_text(encoding='utf-8'))
    protected = dict(old['existing_file_hashes'])
    for path in (ROOT / 'docs').glob('project_structure_manual_20261029.*.md'):
        protected[path.relative_to(ROOT).as_posix()] = sha(path)
    for path in (ROOT / 'docs/assets/project_structure_manual_20261029').rglob('*'):
        if path.is_file():
            protected[path.relative_to(ROOT).as_posix()] = sha(path)
    changed = [p for p, h in old['existing_file_hashes'].items() if sha(ROOT/p) != h]
    if changed:
        raise ValueError(f'Baseline project files drifted: {changed}')
    root = ROOT / 'reports/m2_joint_condition_20261028_v0.1.1/joint'
    atomic = yaml.safe_load((ROOT/'reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml').read_text(encoding='utf-8'))
    levels = {r['level_id']:r for r in atomic['levels']}
    transitions = {r['transition_id']:r for r in atomic['transitions']}
    with (root/'lines.csv').open(encoding='utf-8',newline='') as stream:
        lines = list(csv.DictReader(stream))
    with (root/'processes.csv').open(encoding='utf-8',newline='') as stream:
        processes = list(csv.DictReader(stream))
    with np.load(root/'spectra.npz',allow_pickle=False) as z:
        pop = dict(zip(z['state_ids'].tolist(),z['population_fraction'].tolist(),strict=True))
        selected = min(lines,key=lambda r:abs(float(r['wavelength_nm'])-751.4652))
        transition = transitions[selected['transition_id']]
        upper,lower = transition['upper_level_id'],transition['lower_level_id']
        gap = levels[upper]['energy_eV']-levels[lower]['energy_eV']
        radiance = 1e21*.01*pop[upper]*transition['einstein_a_s']*gap*1.602176634e-19/(4*math.pi)
        incoming = [dict(process_id=r['process_id'],from_state=r['from_state'],
                         rate_s=float(r['rate_s']),donor_fraction=pop[r['from_state']],
                         fraction_flow_s=float(r['rate_s'])*pop[r['from_state']],group=r['process_group'])
                    for r in processes if r['to_state']==upper]
        incoming.sort(key=lambda r:r['fraction_flow_s'],reverse=True)
        total = math.fsum(r['fraction_flow_s'] for r in incoming)
        for row in incoming:
            row['share']=row['fraction_flow_s']/total
        sample = dict(transition=transition,upper=levels[upper],lower=levels[lower],
                      upper_fraction=pop[upper],photon_energy_eV=gap,
                      reconstructed_radiance_W_m2_sr=radiance,
                      saved_radiance_W_m2_sr=float(selected['radiance_W_m2_sr']),
                      all_incoming=incoming)
    saved_images = [
        'reports/m2_te2p5_forward_20261025_v0.1.1/te2p5.png',
        'reports/m2_te2p5_holdout_20261026_v0.1.0/distances.png',
        'reports/m2_parameter_profiles_20261024_v0.1.0/residual-heldout-10.png',
        'reports/m2_parameter_profiles_20261024_v0.1.0/compensation-heldout-10.png',
        'reports/m2_fixed_beta_control_20261024_v0.1.0/density-control-heldout-10.png',
        'reports/m2_feature_windows_20261028_v0.1.0/ranking-contributions.png']
    for relative in saved_images:
        protected[relative] = sha(ROOT/relative)
    factors = 2*math.sqrt(2*math.log(2))
    result = dict(scope='documentation arithmetic from saved outputs; not new CR or spectrum',
                  source= root.relative_to(ROOT).as_posix(),
                  source_files={p.relative_to(ROOT).as_posix():sha(p) for p in root.iterdir() if p.is_file()},
                  line_example=sample,
                  width_example=dict(gaussian_sigma_nm=.02,intrinsic_fwhm_nm=.02*factors,
                     instrument_fwhm_nm=.1,ideal_continuous_combined_fwhm_nm=math.hypot(.02*factors,.1),
                     pixel_width_nm=450/8192),
                  saved_images=saved_images,
                  new_cross_section_averages=0,new_cr_solves=0,new_spectrum_forwards=0)
    (OUT/'learning_values.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    (OUT/'protected_files.json').write_text(json.dumps(protected,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':
    run()
