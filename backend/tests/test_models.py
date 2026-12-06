"""The ORM models must enforce the schema contract, not just describe it."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.customer import Customer
from app.models.enums import CustomerSegment, OrderStatus
from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.product import Product


async def _build_order(session: AsyncSession) -> Order:
    customer = Customer(
        full_name="Rowan Test",
        email="rowan.test@novamart.example",
        city="Austin",
        registration_date=date(2025, 1, 2),
        customer_segment=CustomerSegment.home_office,
    )
    product = Product(
        name="Test Widget",
        category="Test",
        description="A widget built by a test.",
        unit_price=Decimal("19.99"),
        stock_quantity=10,
    )
    session.add_all([customer, product])
    await session.flush()

    order = Order(
        customer=customer,
        order_date=datetime(2025, 3, 1, 12, tzinfo=UTC),
        status=OrderStatus.paid,
        total_amount=Decimal("39.98"),
    )
    order.items.append(OrderItem(product=product, quantity=2, unit_price=Decimal("19.99")))
    session.add(order)
    await session.commit()
    return order


async def test_relationships_link_order_customer_and_product(
    db_session: AsyncSession,
) -> None:
    order = await _build_order(db_session)

    loaded = await db_session.scalar(
        select(Order)
        .options(
            selectinload(Order.customer),
            selectinload(Order.items).selectinload(OrderItem.product),
        )
        .where(Order.id == order.id)
    )

    assert loaded is not None
    assert loaded.customer.full_name == "Rowan Test"
    assert loaded.customer_id == loaded.customer.id
    assert len(loaded.items) == 1
    assert loaded.items[0].product.name == "Test Widget"
    assert loaded.items[0].order_id == loaded.id

    customer = await db_session.scalar(
        select(Customer)
        .options(selectinload(Customer.orders))
        .where(Customer.id == loaded.customer_id)
    )
    assert customer is not None
    assert [row.id for row in customer.orders] == [order.id]


async def test_deleting_an_order_cascades_to_its_items(db_session: AsyncSession) -> None:
    order = await _build_order(db_session)
    item_count = await db_session.scalar(
        select(func.count()).select_from(OrderItem).where(OrderItem.order_id == order.id)
    )
    assert item_count == 1

    await db_session.execute(delete(Order).where(Order.id == order.id))
    await db_session.commit()

    remaining = await db_session.scalar(
        select(func.count()).select_from(OrderItem).where(OrderItem.order_id == order.id)
    )
    assert remaining == 0


async def test_customer_email_is_unique(db_session: AsyncSession) -> None:
    existing = await db_session.scalar(select(Customer).limit(1))
    assert existing is not None

    db_session.add(
        Customer(
            full_name="Duplicate Email",
            email=existing.email,
            city="Denver",
            registration_date=date(2025, 2, 1),
            customer_segment=CustomerSegment.consumer,
        )
    )
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


async def test_quantity_check_constraint_is_enforced(db_session: AsyncSession) -> None:
    order = await db_session.scalar(select(Order).limit(1))
    product = await db_session.scalar(select(Product).limit(1))
    assert order is not None and product is not None

    db_session.add(
        OrderItem(
            order_id=order.id,
            product_id=product.id,
            quantity=0,
            unit_price=Decimal("10.00"),
        )
    )
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


async def test_monetary_columns_are_exact_decimals(db_session: AsyncSession) -> None:
    product = await db_session.scalar(select(Product).order_by(Product.id))
    assert product is not None
    assert isinstance(product.unit_price, Decimal)
    assert product.unit_price.as_tuple().exponent == -2

    mismatched = await db_session.scalar(
        select(func.count())
        .select_from(Order)
        .join(OrderItem, OrderItem.order_id == Order.id)
        .group_by(Order.id)
        .having(func.sum(OrderItem.quantity * OrderItem.unit_price) != Order.total_amount)
    )
    assert mismatched is None
