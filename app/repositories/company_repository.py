from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.company import Company


def get_company_by_slug(
    db: Session,
    slug: str,
) -> Company | None:

    statement = select(Company).where(Company.slug == slug)

    return db.scalar(statement)


def get_company_by_id(
    db: Session,
    company_id: int,
) -> Company | None:

    return db.get(Company, company_id)


def create_company(
    db: Session,
    name: str,
    slug: str,
) -> Company:

    company = Company(
        name=name,
        slug=slug,
    )

    db.add(company)
    db.flush()
    db.refresh(company)

    return company
