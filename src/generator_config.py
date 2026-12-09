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