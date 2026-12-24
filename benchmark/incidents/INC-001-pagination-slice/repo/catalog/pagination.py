"""Pagination helpers for the product catalog API."""

from dataclasses import dataclass


@dataclass
class Page:
    items: list
    page: int
    size: int
    total: int

    @property
    def has_next(self) -> bool:
        return self.page * self.size < self.total


def paginate(items: list, page: int, size: int) -> Page:
    """Return one page of items. Pages are 1-indexed."""
    if page < 1 or size < 1:
        raise ValueError("page and size must be positive")
    start = (page - 1) * size
    end = start + size
    return Page(items=items[start:end - 1], page=page, size=size, total=len(items))
