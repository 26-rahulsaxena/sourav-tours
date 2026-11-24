import pytest

from core.fare import base_fare, extra_km_charge, format_rupees, indicative_estimate


def test_T1_innova_crysta_600_agreed_650_travelled(conn):
    # (600 x 22) + (50 x 23) = 13,200 + 1,150 = 14,350
    est = indicative_estimate(conn, "Innova Crysta", agreed_km=600, travelled_km=650)
    assert est["base_fare"] == 13200
    assert est["extra_km_charge"] == 1150
    assert est["total_base"] == 14350


def test_T2_ertiga_300_agreed_300_travelled(conn):
    est = indicative_estimate(conn, "Ertiga", agreed_km=300, travelled_km=300)
    assert est["extra_km_charge"] == 0
    assert est["total_base"] == 4800


def test_T3_fortuner_400_agreed(conn):
    est = indicative_estimate(conn, "Fortuner", agreed_km=400)
    assert est["total_base"] == 18000


def test_extra_km_uses_standard_plus_one():
    assert extra_km_charge(100, 110, 16) == 10 * 17
    assert extra_km_charge(100, 90, 16) == 0  # fewer km: no extra, base still on agreed km


def test_additional_charges_are_shown_not_added(conn):
    est = indicative_estimate(conn, "Ertiga", agreed_km=300)
    assert est["total_base"] == 4800  # nothing added for tolls / GST / allowance
    assert "GST" in est["additional_note"]
    assert "indicative" in est["indicative_note"]


def test_rate_change_in_settings_changes_estimate(conn):
    conn.execute("UPDATE vehicles SET standard_rate = 20 WHERE name = 'Ertiga'")
    est = indicative_estimate(conn, "ertiga", agreed_km=300)  # name match ignores case
    assert est["total_base"] == 6000
    assert est["beyond_rate"] == 21


def test_bad_input_rejected(conn):
    with pytest.raises(ValueError):
        indicative_estimate(conn, "Swift", agreed_km=100)  # not in fleet
    with pytest.raises(ValueError):
        base_fare(0, 22)
    with pytest.raises(ValueError):
        base_fare(-50, 22)


def test_format_rupees():
    assert format_rupees(14350) == "Rs 14,350"
    assert format_rupees(4800) == "Rs 4,800"
    assert format_rupees(125000) == "Rs 1,25,000"
