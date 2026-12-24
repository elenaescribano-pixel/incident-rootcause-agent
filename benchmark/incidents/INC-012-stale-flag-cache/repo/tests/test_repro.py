from flags.store import is_enabled, set_feature_flag


def test_toggle_takes_effect_immediately():
    assert is_enabled("acme", "new_checkout") is False
    set_feature_flag("acme", "new_checkout", True)
    assert is_enabled("acme", "new_checkout") is True
