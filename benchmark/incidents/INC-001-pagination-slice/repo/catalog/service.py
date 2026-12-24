"""Product listing service used by GET /products."""

from catalog.pagination import Page, paginate

PRODUCTS = [{"sku": f"SKU-{i:04d}", "price_cents": 100 + i} for i in range(1, 96)]


def list_products(page: int = 1, size: int = 20, min_price: int | None = None) -> Page:
    products = PRODUCTS
    if min_price is not None:
        products = [p for p in products if p["price_cents"] >= min_price]
    return paginate(products, page, size)
