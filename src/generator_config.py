from datetime import date


# Ziarno losowości – umożliwia powtarzalne generowanie danych
RANDOM_SEED = 20261209

# Zakres dat generowanych zamówień
DATA_START = date(2026, 1, 1)
DATA_END = date(2026, 12, 8)

# Docelowa liczba rekordów w tabelach
TARGET_COUNTS = {
    "customers": 200,
    "suppliers": 10,
    "categories": 8,
    "products": 50,
    "couriers": 10,
    "delivery_points": 215,
    "orders": 1500,
}

# Liczba produktów przypadających na jedno zamówienie
MIN_ITEMS_PER_ORDER = 2
MAX_ITEMS_PER_ORDER = 4

# Docelowy rozkład statusów zamówień
ORDER_STATUS_TARGETS = {
    "NEW": 30,
    "ACCEPTED": 45,
    "PREPARING": 60,
    "READY_FOR_DISPATCH": 75,
    "IN_DELIVERY": 90,
    "DELIVERED": 1125,
    "CANCELLED": 75,
}


# Kolejność zmian statusów dla poszczególnych typów zamówień.
# Każde nowe zamówienie początkowo otrzymuje status NEW.

ORDER_STATUS_PATHS = {
    "NEW": [],
    "ACCEPTED": [
        "ACCEPTED",
    ],
    "PREPARING": [
        "ACCEPTED",
        "PREPARING",
    ],
    "READY_FOR_DISPATCH": [
        "ACCEPTED",
        "PREPARING",
        "READY_FOR_DISPATCH",
    ],
    "IN_DELIVERY": [
        "ACCEPTED",
        "PREPARING",
        "READY_FOR_DISPATCH",
        "IN_DELIVERY",
    ],
    "DELIVERED": [
        "ACCEPTED",
        "PREPARING",
        "READY_FOR_DISPATCH",
        "IN_DELIVERY",
        "DELIVERED",
    ],
    "CANCELLED": [
        "ACCEPTED",
        "CANCELLED",
    ],
}

ORDER_TRANSITION_DELAYS_MINUTES = {
    "ACCEPTED": (5, 60),
    "PREPARING": (15, 180),
    "READY_FOR_DISPATCH": (60, 480),
    "IN_DELIVERY": (30, 240),
    "DELIVERED": (60, 480),
    "CANCELLED": (15, 1440),
}

# Strefa czasowa wykorzystywana przy generowaniu dat
PROJECT_TIMEZONE = "Europe/Warsaw"