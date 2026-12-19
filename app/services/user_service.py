from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import get_password_hash
from app.repositories import (
    company_repository,
    user_repository,
)
from app.schemas.user import UserCreate


def create_company_user(
    db: Session,
    company_id: int,
    user_data: UserCreate,
):

    company = company_repository.get_company_by_id(
        db,
        company_id,
    )

    if company is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Company not found",
        )

    existing_user = user_repository.get_user_by_email(
        db,
        str(user_data.email),
    )

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )

    hashed_password = get_password_hash(user_data.password)

    try:
        user = user_repository.create_user(
            db=db,
            company_id=company_id,
            email=str(user_data.email),
            password_hash=hashed_password,
        )

        db.commit()
        db.refresh(user)

        return user

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User could not be created due to a database constraint",
        )


def get_company_users(
    db: Session,
    company_id: int,
):

    company = company_repository.get_company_by_id(
        db,
        company_id,
    )

    if company is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Company not found",
        )

    return user_repository.get_users_by_company(
        db,
        company_id,
    )


def get_user(
    db: Session,
    user_id: int,
):

    user = user_repository.get_user_by_id(
        db,
        user_id,
    )

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    return user
