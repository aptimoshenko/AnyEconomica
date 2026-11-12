"""Scenario editing helpers: immutable assumptions, existing domain calculations."""

from dataclasses import replace

from value_lab.domain.valuation_bridge import compute_wacc_growth_sensitivity
from .services import _extract_scenario_base_and_bridge

DRIVERS = ("sales_growth", "operating_margin", "capex_ratio", "da_ratio", "nwc_ratio", "wacc", "other_investment")


def replace_scenario(state, index, definition):
    """Match horizons for fair comparisons; explicit last-driver carry-forward."""
    if not 1 <= definition.horizon <= 5:
        raise ValueError("Горизонт должен быть от 1 до 5 лет")
    definitions = list(state.scenario_defs)
    definitions[index] = definition
    result = []
    for item in definitions:
        values = {key: (tuple(getattr(item, key)) + (getattr(item, key)[-1],) * definition.horizon)[:definition.horizon] for key in DRIVERS}
        result.append(replace(item, horizon=definition.horizon, base_year=definition.base_year, **values))
    return tuple(result)


def scenario_sensitivity(state, index=0, wacc_center=None, growth_center=None):
    definition = state.scenario_defs[index]
    base, bridge = _extract_scenario_base_and_bridge(state.diagnostics, state.selected_observations, definition.base_year, state.ic_policy)
    center_w = definition.terminal_wacc if wacc_center is None else wacc_center
    center_g = definition.terminal_growth if growth_center is None else growth_center
    return compute_wacc_growth_sensitivity(
        base, definition.to_drivers(), definition.tax_rate,
        wacc_grid=tuple(max(0, center_w + shift) for shift in (-.02, -.01, 0, .01, .02)),
        growth_grid=tuple(center_g + shift for shift in (-.02, -.01, 0, .01, .02)),
        terminal_roic=definition.terminal_roic, bridge_inputs=bridge,
    )
