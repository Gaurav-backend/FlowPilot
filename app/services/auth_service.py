from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import (
    create_access_token,
    get_password_hash,
    verify_password,
)
from app.repositories import user_repository
from app.schemas.token import TokenResponse

DUMMY_PASSWORD_HASH = get_password_hash("flowpilot-dummy-password-never-used")


def login_user(
    db: Session,
    email: str,
    password: str,
) -> TokenResponse:
    """
    Authenticate a user and generate a JWT access token.

    Steps:
        1. Find user by email.
        2. Verify password using Argon2.
        3. Check whether the account is active.
        4. Generate JWT access token.
        5. Return the token response.
    """

    user = user_repository.get_user_by_email(
        db=db,
        email=email,
    )

    stored_password_hash = (
        user.password_hash if user is not None else DUMMY_PASSWORD_HASH
    )

    password_is_valid = verify_password(
        plain_password=password,
        hashed_password=stored_password_hash,
    )

    if user is None or not password_is_valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={
                "WWW-Authenticate": "Bearer",
            },
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={
                "WWW-Authenticate": "Bearer",
            },
        )

    access_token = create_access_token(
        data={
            "sub": str(user.id),
        },
    )

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
    )
