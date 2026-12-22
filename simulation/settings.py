from types import SimpleNamespace

import simulation.config as default_config


def build_settings(config=default_config, mode=None) -> SimpleNamespace:
    """
    Combine the general settings with the calm or wild group into one new object.

    config.py itself is never changed, so two markets with different modes
    can run in the same program. A custom config may leave settings out,
    the missing ones come from config.py.
    """
    mode = mode if mode is not None else getattr(config, "MARKET_MODE", default_config.MARKET_MODE)
    modes = getattr(config, "MODE_SETTINGS", default_config.MODE_SETTINGS)
    if mode not in modes:
        raise ValueError(f"Unknown market mode '{mode}'. Choose from: {', '.join(modes)}.")

    values = {}
    for source in (default_config, config):
        values.update({name: getattr(source, name) for name in dir(source) if name.isupper()})
    values.update(modes[mode])
    values["MARKET_MODE"] = mode
    return SimpleNamespace(**values)
