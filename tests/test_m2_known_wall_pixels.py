import pytest

from workflows.export_m2_known_wall_pixels import KNOWN_MANIFESTS, identify_case


def test_known_fingerprint_and_unknown_rejection():
    digest, expected = next(iter(KNOWN_MANIFESTS.items()))
    assert identify_case({"content_sha256": digest}) == expected
    with pytest.raises(ValueError, match="unknown historical manifest"):
        identify_case({"content_sha256": "sha256:unknown"})
    with pytest.raises(ValueError, match="unknown historical manifest"):
        identify_case({})
