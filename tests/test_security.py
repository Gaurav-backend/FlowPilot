from app.core.security import (
    get_password_hash,
    verify_password,
)


def test_password_hash_is_not_plaintext():

    password = "MyStrongPassword123"

    hashed_password = get_password_hash(password)

    assert hashed_password != password
    assert hashed_password.startswith("$argon2id$")


def test_correct_password_verification():

    password = "MyStrongPassword123"

    hashed_password = get_password_hash(password)

    assert (
        verify_password(
            password,
            hashed_password,
        )
        is True
    )


def test_incorrect_password_verification():

    password = "MyStrongPassword123"

    hashed_password = get_password_hash(password)

    assert (
        verify_password(
            "WrongPassword123",
            hashed_password,
        )
        is False
    )


def test_same_password_generates_different_hashes():

    password = "MyStrongPassword123"

    hash1 = get_password_hash(password)
    hash2 = get_password_hash(password)

    assert hash1 != hash2

    assert verify_password(password, hash1) is True
    assert verify_password(password, hash2) is True
