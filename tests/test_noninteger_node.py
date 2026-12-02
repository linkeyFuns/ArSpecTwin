"""Coordinates retain existing bounds and reach exact-node matrix assembly."""

import pytest

from arspectwin.simulate.noninteger_node import NonintegerNodeConfig, assemble_configured_node

BASE = dict(
    schema_version="1.0.0",
    temperature_eV=2.5,
    electron_density_m3=1e16,
    beta_1s4=0.01,
    beta_1s2=0.1,
    onset_policy="zero_onset",
)


@pytest.mark.parametrize(
    "field,value",
    [
        ("temperature_eV", 2.6),
        ("temperature_eV", True),
        ("electron_density_m3", 1e14),
        ("electron_density_m3", float("nan")),
        ("electron_density_m3", True),
        ("beta_1s4", -1),
        ("beta_1s2", 1.1),
        ("beta_1s2", float("inf")),
        ("onset_policy", "unknown"),
    ],
)
def test_invalid_coordinates_rejected(field, value):
    with pytest.raises(ValueError):
        NonintegerNodeConfig.model_validate(dict(BASE, **{field: value}))


@pytest.mark.parametrize("te", [2.25, 2.5, 2.75])
def test_exact_coordinates_are_forwarded_without_default_substitution(monkeypatch, te):
    from arspectwin.simulate import noninteger_node as module

    selected = object()
    calls = {}

    def select(records, atomic, temperature_eV, *, onset_policy):
        calls.update(te=temperature_eV, policy=onset_policy)
        return selected

    def assemble(atomic, resonance, selection, **kwargs):
        assert selection is selected
        calls.update(kwargs)
        return "network"

    monkeypatch.setattr(module, "select_rate_records", select)
    monkeypatch.setattr(module, "assemble_temperature_node", assemble)
    config = NonintegerNodeConfig.model_validate(
        dict(BASE, temperature_eV=te, electron_density_m3=2e16, beta_1s4=0.02, beta_1s2=0.3)
    )
    assert (
        assemble_configured_node(config, None, None, [], {"1s4": "four", "1s2": "two"}) == "network"
    )
    assert calls == dict(
        te=te,
        policy="zero_onset",
        electron_density_m3=2e16,
        escape_factors={"four": 0.02, "two": 0.3},
    )
