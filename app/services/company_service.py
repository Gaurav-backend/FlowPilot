from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.repositories import company_repository
from app.schemas.company import CompanyCreate


def create_company(
    db: Session,
    company_data: CompanyCreate,
):

    existing_company = company_repository.get_company_by_slug(
        db,
        company_data.slug,
    )

    if existing_company:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Company slug already exists",
        )

    try:
        company = company_repository.create_company(
            db=db,
            name=company_data.name,
            slug=company_data.slug,
        )

        db.commit()
        db.refresh(company)

        return company

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Company could not be created due to a database constraint",
        )


def get_company(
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

    return company
