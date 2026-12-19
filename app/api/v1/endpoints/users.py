from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import (
    CurrentUser,
    require_company_admin,
    require_roles,
)
from app.db.session import get_db
from app.models.user import User
from app.schemas.user import UserCreate, UserResponse
from app.services import user_service

router = APIRouter(tags=["Users"])


@router.post(
    "/companies/{company_id}/users",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_company_user(
    company_id: int,
    user_data: UserCreate,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[
        User,
        Depends(require_company_admin),
    ],
):
    return user_service.create_company_user(
        db=db,
        company_id=company_id,
        user_data=user_data,
    )


@router.get(
    "/companies/{company_id}/users",
    response_model=list[UserResponse],
)
def get_company_users(
    company_id: int,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[
        User,
        Depends(require_company_admin),
    ],
):
    return user_service.get_company_users(
        db=db,
        company_id=company_id,
    )


@router.get(
    "/users/me",
    response_model=UserResponse,
)
def get_current_user_profile(
    current_user: CurrentUser,
):
    return current_user


@router.get(
    "/users/{user_id}",
    response_model=UserResponse,
)
def get_user(
    user_id: int,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[
        User,
        Depends(require_roles("admin")),
    ],
):
    user = user_service.get_user(
        db=db,
        user_id=user_id,
    )

    if user.company_id != current_user.company_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You cannot access another company's data",
        )

    return user
