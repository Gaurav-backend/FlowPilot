from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import User


def get_user_by_email(
    db: Session,
    email: str,
) -> User | None:

    statement = select(User).where(User.email == email)

    return db.scalar(statement)


def get_user_by_id(
    db: Session,
    user_id: int,
) -> User | None:

    return db.get(User, user_id)


def get_users_by_company(
    db: Session,
    company_id: int,
) -> list[User]:

    statement = select(User).where(User.company_id == company_id).order_by(User.id)

    return list(db.scalars(statement).all())


def create_user(
    db: Session,
    company_id: int,
    email: str,
    password_hash: str,
) -> User:

    user = User(
        company_id=company_id,
        email=email,
        password_hash=password_hash,
        role="staff",
        is_active=True,
    )

    db.add(user)
    db.flush()
    db.refresh(user)

    return user
