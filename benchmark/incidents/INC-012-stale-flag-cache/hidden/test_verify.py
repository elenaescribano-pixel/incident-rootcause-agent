from flags.store import is_enabled, set_feature_flag


def test_toggle_on_and_off():
    assert not is_enabled("t1", "beta")
    set_feature_flag("t1", "beta", True)
    assert is_enabled("t1", "beta")
    set_feature_flag("t1", "beta", False)
    assert not is_enabled("t1", "beta")


def test_other_tenants_unaffected():
    set_feature_flag("t2", "beta", True)
    assert not is_enabled("t3", "beta")
