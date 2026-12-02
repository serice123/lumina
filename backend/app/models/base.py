from datetime import datetime

from sqlalchemy import BigInteger, DateTime
from sqlalchemy.orm import Mapped, declared_attr, mapped_column

from app.core.database import Base


class UserMixin:
    @declared_attr
    def user_id(cls) -> Mapped[int]:
        return mapped_column(
            BigInteger,
            nullable=False,
            default=1,
            server_default="1",
            index=True,
        )


class DatetimeMixin:
    @declared_attr
    def created_at(cls) -> Mapped[datetime]:
        return mapped_column(DateTime(3), nullable=False)

    @declared_attr
    def updated_at(cls) -> Mapped[datetime]:
        return mapped_column(DateTime(3), nullable=False)


__all__ = ["Base", "DatetimeMixin", "UserMixin"]
