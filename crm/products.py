from typing import Any

MOCK_PRODUCTS: list[dict[str, Any]] = [
    {
        "sku": "EARBUDS-WL-01",
        "name": "Wireless earbuds",
        "summary": "Bluetooth 5.3, up to 24h with charging case, IPX4 sweat resistance.",
        "price_usd": 49.99,
        "in_stock": True,
        "warranty_months": 12,
    },
    {
        "sku": "CABLE-USBC-2M",
        "name": "USB-C cable",
        "summary": "2m braided USB-C to USB-C, supports up to 60W charging.",
        "price_usd": 12.99,
        "in_stock": True,
        "warranty_months": 6,
    },
    {
        "sku": "LAMP-DESK-LED",
        "name": "Desk lamp",
        "summary": "LED dimmable desk lamp, warm/cool modes, touch control.",
        "price_usd": 34.5,
        "in_stock": False,
        "warranty_months": 24,
    },
]
