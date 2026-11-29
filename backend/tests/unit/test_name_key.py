from app.models import name_key


def test_name_key_trims_and_casefolds():
    """Names compare after trimming and full Unicode casefolding."""
    assert name_key(" Ä ") == "ä"
    assert name_key("ß") == "SS".casefold()


def test_name_key_is_not_ascii_only():
    """Non-ASCII letters fold too, unlike SQLite's lower()."""
    assert name_key("ÄPFEL") == "äpfel"
