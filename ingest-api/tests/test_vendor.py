from vendor import is_locally_administered, lookup_vendor


def test_is_locally_administered_true_for_randomized_mac():
    # 0x02 has the U/L bit set -> locally administered / randomized.
    assert is_locally_administered("02:11:22:33:44:55") is True


def test_is_locally_administered_false_for_vendor_assigned_mac():
    # 0x00 does not have the U/L bit set.
    assert is_locally_administered("00:11:22:33:44:55") is False


def test_is_locally_administered_handles_malformed_mac():
    assert is_locally_administered("not-a-mac") is False
    assert is_locally_administered("") is False


def test_lookup_vendor_returns_placeholder_for_randomized_mac():
    assert lookup_vendor("02:11:22:33:44:55") == "(randomized/private address)"


def test_lookup_vendor_returns_none_for_unknown_oui():
    # 04:00:00 is not a locally-administered address and not a registered OUI.
    assert lookup_vendor("04:00:00:00:00:00") is None
