from skald.settings import load, save


def test_talk_mode_stays_off_until_it_is_turned_on():
    assert load()["talk"] is False
    assert save({"talk": True})["talk"] is True
    assert load()["talk"] is True
