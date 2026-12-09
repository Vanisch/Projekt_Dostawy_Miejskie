import random

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from src.database import get_connection
from src.generator_config import ORDER_STATUS_TARGETS

from decimal import Decimal

from src.generator_config import (
    MIN_ITEMS_PER_ORDER,
    MAX_ITEMS_PER_ORDER,
)

from src.generator_config import (
    DATA_START,
    DATA_END,
    RANDOM_SEED,
    PROJECT_TIMEZONE,
    ORDER_STATUS_PATHS,
    ORDER_TRANSITION_DELAYS_MINUTES,
    ORDER_STATUS_TARGETS,
    TARGET_COUNTS,
)

def get_generation_plan():
    """
    Odczytuje aktualną liczbę zamówień
    i oblicza brakujące rekordy dla każdego statusu.
    """

    with get_connection() as connection:
        with connection.cursor() as cursor:

            # Pobranie identyfikatorów statusów
            cursor.execute("""
                SELECT status_id, code
                FROM order_statuses;
            """)

            status_ids = {
                code: status_id
                for status_id, code in cursor.fetchall()
            }

            # Pobranie aktualnej liczby zamówień
            cursor.execute("""
                SELECT status_id, COUNT(*)
                FROM orders
                GROUP BY status_id;
            """)

            current_counts = {
                status_id: count
                for status_id, count in cursor.fetchall()
            }

    plan = {}

    for status, target in ORDER_STATUS_TARGETS.items():

        if status not in status_ids:
            raise RuntimeError(
                f"Brak statusu w bazie danych: {status}"
            )

        current = current_counts.get(status_ids[status], 0)

        if current > target:
            raise ValueError(
                f"Status {status}: obecnie {current}, "
                f"a docelowo {target}."
            )

        plan[status] = target - current

    return status_ids, plan

def build_status_timeline(final_status, rng):
    """
    Oblicza odstępy czasowe pomiędzy kolejnymi statusami.

    Zwraca listę par:
    (kod_statusu, czas_od_złożenia_zamówienia).
    """

    timeline = []
    elapsed = timedelta()

    status_path = ORDER_STATUS_PATHS[final_status]

    for status in status_path:
        minimum, maximum = ORDER_TRANSITION_DELAYS_MINUTES[status]

        delay = rng.randint(minimum, maximum)
        elapsed += timedelta(minutes=delay)

        timeline.append((status, elapsed))

    return timeline


def generate_ordered_at(rng, total_duration):
    """
    Losuje datę zamówienia w określonym zakresie.

    Ostatnia zmiana statusu nie może przypadać
    w przyszłości względem momentu uruchomienia generatora.
    """

    timezone = ZoneInfo(PROJECT_TIMEZONE)

    start = datetime.combine(
        DATA_START,
        time.min,
        tzinfo=timezone,
    )

    end = datetime.combine(
        DATA_END,
        time.max.replace(microsecond=0),
        tzinfo=timezone,
    )

    now = datetime.now(timezone)

    latest_ordered_at = min(
        end,
        now - total_duration,
    )

    if latest_ordered_at < start:
        raise ValueError(
            "Zakres dat jest zbyt krótki dla wybranej ścieżki statusów."
        )

    start_timestamp = int(start.timestamp())
    end_timestamp = int(latest_ordered_at.timestamp())

    random_timestamp = rng.randint(
        start_timestamp,
        end_timestamp,
    )

    return datetime.fromtimestamp(
        random_timestamp,
        tz=timezone,
    )
    
def load_order_reference_data():
    """
    Pobiera dane potrzebne do generowania zamówień:
    klientów z adresami, produkty, kurierów i statusy.
    """

    with get_connection() as connection:
        with connection.cursor() as cursor:

            # Klienci i przypisane do nich adresy
            cursor.execute("""
                SELECT
                    c.customer_id,
                    dp.delivery_point_id
                FROM customers c
                JOIN delivery_points dp
                    ON dp.customer_id = c.customer_id
                WHERE c.is_active = TRUE
                  AND dp.is_active = TRUE
                  AND dp.point_type = 'CUSTOMER_ADDRESS'
                ORDER BY c.customer_id;
            """)

            customer_rows = cursor.fetchall()

            customer_points = {}

            for customer_id, delivery_point_id in customer_rows:
                customer_points.setdefault(
                    customer_id, []
                ).append(delivery_point_id)

            # Liczba aktywnych klientów
            cursor.execute("""
                SELECT COUNT(*)
                FROM customers
                WHERE is_active = TRUE;
            """)

            active_customers = cursor.fetchone()[0]

            # Produkty i ich ceny sprzedaży
            cursor.execute("""
                SELECT product_id, sale_price
                FROM products
                WHERE is_active = TRUE
                ORDER BY product_id;
            """)

            products = cursor.fetchall()

            # Aktywni kurierzy
            cursor.execute("""
                SELECT courier_id
                FROM couriers
                WHERE is_active = TRUE
                ORDER BY courier_id;
            """)

            couriers = [
                row[0] for row in cursor.fetchall()
            ]

            # Identyfikatory statusów
            cursor.execute("""
                SELECT status_id, code
                FROM order_statuses;
            """)

            statuses = {
                code: status_id
                for status_id, code in cursor.fetchall()
            }

    # Kontrola kompletności danych
    if len(customer_points) != active_customers:
        raise RuntimeError(
            "Nie każdy aktywny klient ma adres dostawy."
        )

    if len(products) < 4:
        raise RuntimeError(
            "Za mało aktywnych produktów do generowania zamówień."
        )

    if not couriers:
        raise RuntimeError("Brak aktywnych kurierów.")

    missing_statuses = (
        set(ORDER_STATUS_TARGETS) - set(statuses)
    )

    if missing_statuses:
        raise RuntimeError(
            f"Brak statusów: {missing_statuses}"
        )

    return {
        "customer_points": customer_points,
        "products": products,
        "couriers": couriers,
        "statuses": statuses,
    }

def build_final_status_queue(plan, rng):
    """
    Tworzy wymieszaną listę statusów końcowych
    zgodnie z planem generowania.
    """

    status_queue = []

    for status, count in plan.items():
        status_queue.extend([status] * count)

    rng.shuffle(status_queue)

    return status_queue

def build_order_data(final_status, reference_data, rng):
    """
    Przygotowuje komplet danych jednego zamówienia.
    Nie zapisuje niczego w bazie danych.
    """

    # Losowanie klienta i jego adresu
    customer_id = rng.choice(
        list(reference_data["customer_points"].keys())
    )

    delivery_point_id = rng.choice(
        reference_data["customer_points"][customer_id]
    )

    # Losowanie produktów bez powtórzeń
    item_count = rng.randint(
        MIN_ITEMS_PER_ORDER,
        MAX_ITEMS_PER_ORDER,
    )

    selected_products = rng.sample(
        reference_data["products"],
        item_count,
    )

    items = []

    for product_id, sale_price in selected_products:
        quantity = Decimal(rng.randint(1, 3))

        items.append({
            "product_id": product_id,
            "quantity": quantity,
            "unit_price": sale_price,
        })

    # Przygotowanie historii statusów
    timeline = build_status_timeline(
        final_status,
        rng,
    )

    total_duration = (
        timeline[-1][1]
        if timeline
        else timedelta()
    )

    ordered_at = generate_ordered_at(
        rng,
        total_duration,
    )

    # Kurier jest przypisywany po rozpoczęciu dostawy
    courier_id = None

    if final_status in ("IN_DELIVERY", "DELIVERED"):
        courier_id = rng.choice(
            reference_data["couriers"]
        )

    delivery_fee = Decimal(
        rng.choice(["8.99", "12.50", "14.99", "19.99"])
    )

    return {
        "customer_id": customer_id,
        "delivery_point_id": delivery_point_id,
        "courier_id": courier_id,
        "final_status": final_status,
        "ordered_at": ordered_at,
        "delivery_fee": delivery_fee,
        "timeline": timeline,
        "items": items,
    }

if __name__ == "__main__":
    rng = random.Random(RANDOM_SEED)

    for final_status in ("NEW", "DELIVERED", "CANCELLED"):
        timeline = build_status_timeline(final_status, rng)

        total_duration = (
            timeline[-1][1]
            if timeline
            else timedelta()
        )

        ordered_at = generate_ordered_at(
            rng,
            total_duration,
        )

        completion_time = ordered_at + total_duration

        print(f"\nStatus końcowy: {final_status}")
        print("Złożenie zamówienia:", ordered_at)
        print("Zakończenie ścieżki:", completion_time)
        print("Czas realizacji:", total_duration)