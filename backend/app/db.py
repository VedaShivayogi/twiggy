import os
from sqlalchemy import JSON, ForeignKey, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

engine = create_engine(os.getenv("DATABASE_URL", "sqlite:///genie.db"))
Session = sessionmaker(engine, expire_on_commit=False)

class Base(DeclarativeBase):
    pass

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(unique=True)
    diet: Mapped[str]
    allergens: Mapped[list] = mapped_column(JSON)
    city: Mapped[str]
    budget: Mapped[float]
    cart: Mapped[dict] = mapped_column(JSON, default=dict)  # {dish_id: qty}

class Restaurant(Base):
    __tablename__ = "restaurants"
    id: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    city: Mapped[str]
    cuisine: Mapped[str]
    rating: Mapped[float]
    is_open: Mapped[bool]
    prep_minutes: Mapped[int]
    distance_km: Mapped[float]

class Dish(Base):
    __tablename__ = "dishes"
    id: Mapped[str] = mapped_column(primary_key=True)
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"))
    name: Mapped[str]
    price: Mapped[float]
    is_veg: Mapped[bool | None]
    is_jain: Mapped[bool | None]
    allergens: Mapped[list | None] = mapped_column(JSON(none_as_null=True))  # None = unknown

class Confirmation(Base):
    __tablename__ = "confirmations"
    id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    cart: Mapped[dict] = mapped_column(JSON)
    total: Mapped[float]
    expires: Mapped[float]
    used: Mapped[bool] = mapped_column(default=False)

class Order(Base):
    __tablename__ = "orders"
    id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    items: Mapped[dict] = mapped_column(JSON)
    total: Mapped[float]
    created: Mapped[float]
    cancelled: Mapped[bool] = mapped_column(default=False)
