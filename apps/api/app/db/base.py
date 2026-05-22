from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


from app.models.system_setting import SystemSetting  # noqa: E402,F401

