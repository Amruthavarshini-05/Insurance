from app.security import hash_password, verify_password


def test_hash_is_salted_and_verifies():
    a, b = hash_password("Secret12345"), hash_password("Secret12345")
    assert a != b
    assert verify_password("Secret12345", a)
    assert not verify_password("Secret12346", a)


def test_malformed_hash_is_rejected():
    assert not verify_password("x", "not-a-hash")
