from __future__ import annotations

from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .AbstractBaseResource import AbstractBaseResource
from ..services.MySQLDataService import MySQLDataService


_ORDERDETAILS_COLUMNS = [
    "orderNumber",
    "productCode",
    "quantityOrdered",
    "priceEach",
    "orderLineNumber",
]


def _composite_key(orderNumber: int | str, productCode: str) -> str:
    return f"{orderNumber},{productCode}"


class OrderDetail(BaseModel):
    model_config = ConfigDict(extra="ignore")

    orderNumber: int | None = None
    productCode: str | None = None
    quantityOrdered: int | None = None
    priceEach: Decimal | None = None
    orderLineNumber: int | None = None


class OrderDetailCollection(BaseModel):
    items: list[OrderDetail] = Field(default_factory=list)


class OrderDetailsResource(AbstractBaseResource):
    def __init__(self, config: dict | None = None) -> None:
        cfg = dict(config or {})
        super().__init__(cfg)
        service_config: dict[str, Any] = {
            "table": "orderdetails",
            "primary_key_fields": ["orderNumber", "productCode"],
            "allowed_columns": _ORDERDETAILS_COLUMNS,
            **cfg,
        }
        self._service = MySQLDataService(service_config)

    def get(self, template: dict) -> OrderDetailCollection:
        rows = self._service.retrieveByTemplate(template or {})
        return OrderDetailCollection(
            items=[OrderDetail.model_validate(r) for r in rows]
        )

    def get_by_id(self, id: str) -> OrderDetail:  # noqa: A002
        row = self._service.retrieveByPrimaryKey(str(id))
        if not row:
            raise ValueError(f"No orderdetail with key {id!r}")
        return OrderDetail.model_validate(row)

    def get_by_composite_key(self, orderNumber: int | str, productCode: str) -> OrderDetail:
        return self.get_by_id(_composite_key(orderNumber, productCode))

    def post(self, new_data: OrderDetail) -> str:
        data = new_data.model_dump(exclude_none=True)
        return self._service.create(data)

    def put(self, character_id: str, new_data: OrderDetail) -> int:
        data = new_data.model_dump(exclude_none=True)
        data.pop("orderNumber", None)
        data.pop("productCode", None)
        return self._service.updateByPrimaryKey(str(character_id), data)

    def put_by_composite_key(
        self, orderNumber: int | str, productCode: str, new_data: OrderDetail
    ) -> int:
        return self.put(_composite_key(orderNumber, productCode), new_data)

    def delete(self, id: str) -> int:  # noqa: A002
        return self._service.deleteByPrimaryKey(str(id))

    def delete_by_composite_key(self, orderNumber: int | str, productCode: str) -> int:
        return self.delete(_composite_key(orderNumber, productCode))
