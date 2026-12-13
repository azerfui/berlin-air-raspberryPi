import pytest

from zurich_air import i18n
from zurich_air.config import LANGUAGES


def test_every_string_has_both_languages_and_swiss_spelling():
    for key, by_language in i18n.STRINGS.items():
        assert set(by_language) == set(LANGUAGES), key
        assert "ß" not in by_language["de"], key


def test_strings():
    assert i18n.text("no_data_since", "en", time="15:31") == "NO DATA SINCE 15:31"
    assert i18n.text("no_data_since", "de", time="15:31") == "KEINE DATEN SEIT 15:31"
    assert i18n.text("within", "de", distance="60 km") == "im Umkreis von 60 km"


def test_unknown_key_raises():
    with pytest.raises(KeyError):
        i18n.text("no_such_string", "en")
