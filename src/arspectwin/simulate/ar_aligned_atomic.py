"""Embedded public NIST ASD 5.12 Ar I state/transition topology for model alignment.

Values are transcribed from the existing local M2 public snapshot bindings
(data/manifests/ar_i_* manifests and NIST ASD public export); they align the
23-state theoretical preset with the 15-state neutral Ar I state space and
29 radiative branches. NIST A coefficients are retained as reference atomic
parameters; all collision/recombination kinetics remain explicit hypotheses.
"""

from __future__ import annotations

import json
from datetime import date
from hashlib import sha256

from arspectwin.schemas import LicenseStatus, SourceRecord

ALIGNED_NIST_SOURCE_ID = "nist-asd-5.12-Ar-I-2026-09-11"
ALIGNED_NIST_SOURCE_VERSION = "5.12"
ALIGNED_NIST_ACCESS_DATE = date(2026, 9, 11)

ALIGNED_NEUTRAL_LEVELS: tuple[tuple[str, float, int, str, str], ...] = (
    ('ArI:4s1', 11.54835442, 5, '3s2.3p5.(2P*<3/2>).4s 2[3/2]* J=2', 'ar-i-level-6d4b0125ffa8'),
    ('ArI:4s2', 11.62359272, 3, '3s2.3p5.(2P*<3/2>).4s 2[3/2]* J=1', 'ar-i-level-f4ac4537279e'),
    ('ArI:4s3', 11.72316039, 1, '3s2.3p5.(2P*<1/2>).4s 2[1/2]* J=0', 'ar-i-level-a52e1ac2be18'),
    ('ArI:4s4', 11.82807116, 3, '3s2.3p5.(2P*<1/2>).4s 2[1/2]* J=1', 'ar-i-level-47becb4d3762'),
    ('ArI:4p1', 12.9070153, 3, '3s2.3p5.(2P*<3/2>).4p 2[1/2] J=1', 'ar-i-level-bf86116793fc'),
    ('ArI:4p2', 13.07571571, 7, '3s2.3p5.(2P*<3/2>).4p 2[5/2] J=3', 'ar-i-level-3f8779a39e95'),
    ('ArI:4p3', 13.09487256, 5, '3s2.3p5.(2P*<3/2>).4p 2[5/2] J=2', 'ar-i-level-076e21fa927a'),
    ('ArI:4p4', 13.15314387, 3, '3s2.3p5.(2P*<3/2>).4p 2[3/2] J=1', 'ar-i-level-0329e06ec2ac'),
    ('ArI:4p5', 13.1717777, 5, '3s2.3p5.(2P*<3/2>).4p 2[3/2] J=2', 'ar-i-level-295e2b16bff3'),
    ('ArI:4p6', 13.2730381, 1, '3s2.3p5.(2P*<3/2>).4p 2[1/2] J=0', 'ar-i-level-cb6d4c21a2b3'),
    ('ArI:4p7', 13.28263902, 3, '3s2.3p5.(2P*<1/2>).4p 2[3/2] J=1', 'ar-i-level-425fa95d1c20'),
    ('ArI:4p8', 13.30222747, 5, '3s2.3p5.(2P*<1/2>).4p 2[3/2] J=2', 'ar-i-level-0ee8362ce001'),
    ('ArI:4p9', 13.32785705, 3, '3s2.3p5.(2P*<1/2>).4p 2[1/2] J=1', 'ar-i-level-8e406d43dd31'),
    ('ArI:4p10', 13.47988682, 1, '3s2.3p5.(2P*<1/2>).4p 2[1/2] J=0', 'ar-i-level-e598463391b3'),
)

ALIGNED_NEUTRAL_TRANSITIONS: tuple[tuple[str, str, str, float, float, str], ...] = (
    ('ArI:4p10->4s2', 'ArI:4p10', 'ArI:4s2', 667.7282, 236000.0, 'ar-i-transition-3eb53c613b7e'),
    ('ArI:4p9->4s1', 'ArI:4p9', 'ArI:4s1', 696.5431, 6400000.0, 'ar-i-transition-29845849f948'),
    ('ArI:4p8->4s1', 'ArI:4p8', 'ArI:4s1', 706.7218, 3800000.0, 'ar-i-transition-353521912b64'),
    ('ArI:4p7->4s1', 'ArI:4p7', 'ArI:4s1', 714.7042, 630000.0, 'ar-i-transition-3458dcdd0b90'),
    ('ArI:4p9->4s2', 'ArI:4p9', 'ArI:4s2', 727.2936, 1830000.0, 'ar-i-transition-49aa47d7185c'),
    ('ArI:4p8->4s2', 'ArI:4p8', 'ArI:4s2', 738.398, 8500000.0, 'ar-i-transition-d62d4690c3b7'),
    ('ArI:4p7->4s2', 'ArI:4p7', 'ArI:4s2', 747.11636, 22000.0, 'ar-i-transition-a9cecc41b74c'),
    ('ArI:4p10->4s4', 'ArI:4p10', 'ArI:4s4', 750.3869, 45000000.0, 'ar-i-transition-1efdc8c36008'),
    ('ArI:4p6->4s2', 'ArI:4p6', 'ArI:4s2', 751.4652, 40000000.0, 'ar-i-transition-0c28293ac979'),
    ('ArI:4p5->4s1', 'ArI:4p5', 'ArI:4s1', 763.5106, 24500000.0, 'ar-i-transition-96217933e139'),
    ('ArI:4p4->4s1', 'ArI:4p4', 'ArI:4s1', 772.3761, 5200000.0, 'ar-i-transition-5e34294c7a84'),
    ('ArI:4p9->4s3', 'ArI:4p9', 'ArI:4s3', 772.4207, 11700000.0, 'ar-i-transition-60753f4bc20c'),
    ('ArI:4p7->4s3', 'ArI:4p7', 'ArI:4s3', 794.8176, 18600000.0, 'ar-i-transition-710d6a7b11c0'),
    ('ArI:4p5->4s2', 'ArI:4p5', 'ArI:4s2', 800.6157, 4900000.0, 'ar-i-transition-fa960e93c882'),
    ('ArI:4p3->4s1', 'ArI:4p3', 'ArI:4s1', 801.4786, 9300000.0, 'ar-i-transition-3d94d1746c22'),
    ('ArI:4p4->4s2', 'ArI:4p4', 'ArI:4s2', 810.3693, 25000000.0, 'ar-i-transition-da3bfdc060d6'),
    ('ArI:4p2->4s1', 'ArI:4p2', 'ArI:4s1', 811.5311, 33000000.0, 'ar-i-transition-773e8aa93598'),
    ('ArI:4p9->4s4', 'ArI:4p9', 'ArI:4s4', 826.4522, 15300000.0, 'ar-i-transition-fd53e0070b75'),
    ('ArI:4p8->4s4', 'ArI:4p8', 'ArI:4s4', 840.821, 22300000.0, 'ar-i-transition-f9ab226d6a01'),
    ('ArI:4p3->4s2', 'ArI:4p3', 'ArI:4s2', 842.4648, 21500000.0, 'ar-i-transition-cbe2d643eb81'),
    ('ArI:4p7->4s4', 'ArI:4p7', 'ArI:4s4', 852.1442, 13900000.0, 'ar-i-transition-0917494c27b2'),
    ('ArI:4p4->4s3', 'ArI:4p4', 'ArI:4s3', 866.7944, 2430000.0, 'ar-i-transition-fd09c21a9e64'),
    ('ArI:4p1->4s1', 'ArI:4p1', 'ArI:4s1', 912.2967, 18900000.0, 'ar-i-transition-22051fa5e4e8'),
    ('ArI:4p5->4s4', 'ArI:4p5', 'ArI:4s4', 922.4499, 5000000.0, 'ar-i-transition-c9efa97a3706'),
    ('ArI:4p4->4s4', 'ArI:4p4', 'ArI:4s4', 935.422, 1060000.0, 'ar-i-transition-4effecff6035'),
    ('ArI:4p1->4s2', 'ArI:4p1', 'ArI:4s2', 965.7786, 5400000.0, 'ar-i-transition-d54116f31ab1'),
    ('ArI:4p3->4s4', 'ArI:4p3', 'ArI:4s4', 978.4503, 1470000.0, 'ar-i-transition-28909f09e8d1'),
    ('ArI:4p1->4s3', 'ArI:4p1', 'ArI:4s3', 1047.0054, 980000.0, 'ar-i-transition-1eac29689643'),
    ('ArI:4p1->4s4', 'ArI:4p1', 'ArI:4s4', 1148.8109, 190000.0, 'ar-i-transition-6decfce1e97a'),
)

ALIGNED_STEPWISE_PAIRS: tuple[tuple[str, str], ...] = (
    ('ArI:4s1', 'ArI:4p1'),
    ('ArI:4s1', 'ArI:4p10'),
    ('ArI:4s1', 'ArI:4p2'),
    ('ArI:4s1', 'ArI:4p3'),
    ('ArI:4s1', 'ArI:4p4'),
    ('ArI:4s1', 'ArI:4p5'),
    ('ArI:4s1', 'ArI:4p6'),
    ('ArI:4s1', 'ArI:4p7'),
    ('ArI:4s1', 'ArI:4p8'),
    ('ArI:4s1', 'ArI:4p9'),
    ('ArI:4s2', 'ArI:4p1'),
    ('ArI:4s2', 'ArI:4p10'),
    ('ArI:4s2', 'ArI:4p2'),
    ('ArI:4s2', 'ArI:4p3'),
    ('ArI:4s2', 'ArI:4p4'),
    ('ArI:4s2', 'ArI:4p5'),
    ('ArI:4s2', 'ArI:4p8'),
    ('ArI:4s2', 'ArI:4p9'),
    ('ArI:4s3', 'ArI:4p1'),
    ('ArI:4s3', 'ArI:4p10'),
    ('ArI:4s3', 'ArI:4p3'),
    ('ArI:4s3', 'ArI:4p4'),
    ('ArI:4s3', 'ArI:4p6'),
    ('ArI:4s3', 'ArI:4p8'),
    ('ArI:4s3', 'ArI:4p9'),
    ('ArI:4s4', 'ArI:4p10'),
    ('ArI:4s4', 'ArI:4p2'),
    ('ArI:4s4', 'ArI:4p3'),
    ('ArI:4s4', 'ArI:4p4'),
    ('ArI:4s4', 'ArI:4p5'),
    ('ArI:4s4', 'ArI:4p6'),
    ('ArI:4s4', 'ArI:4p7'),
    ('ArI:4s4', 'ArI:4p8'),
    ('ArI:4s4', 'ArI:4p9'),
)

ALIGNED_MIXING_PAIRS: tuple[tuple[str, str], ...] = (
    ('ArI:4s1', 'ArI:4s2'),
    ('ArI:4s1', 'ArI:4s3'),
    ('ArI:4s1', 'ArI:4s4'),
    ('ArI:4s2', 'ArI:4s3'),
    ('ArI:4s2', 'ArI:4s4'),
    ('ArI:4s3', 'ArI:4s4'),
)

ALIGNED_RESONANCE_DECAYS: tuple[tuple[str, float, str], ...] = (
    ('ArI:4s2', 132000000.0, 'resonance-ar-i-level-f4ac4537279e'),
    ('ArI:4s4', 532000000.0, 'resonance-ar-i-level-47becb4d3762'),
)

def aligned_nist_source_hash() -> str:
    payload = json.dumps({
        "levels": ALIGNED_NEUTRAL_LEVELS,
        "transitions": ALIGNED_NEUTRAL_TRANSITIONS,
        "stepwise": ALIGNED_STEPWISE_PAIRS,
        "mixing": ALIGNED_MIXING_PAIRS,
        "resonance": ALIGNED_RESONANCE_DECAYS,
    }, sort_keys=True, separators=(",", ":")).encode()
    return "sha256:" + sha256(payload).hexdigest()


def aligned_nist_source_record() -> SourceRecord:
    return SourceRecord(
        source_id=ALIGNED_NIST_SOURCE_ID,
        source_version=ALIGNED_NIST_SOURCE_VERSION,
        access_date=ALIGNED_NIST_ACCESS_DATE,
        source_hash=aligned_nist_source_hash(),
        license_status=LicenseStatus.UNKNOWN,
    )

