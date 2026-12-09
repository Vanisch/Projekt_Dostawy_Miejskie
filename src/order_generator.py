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
    
def get_next_order_number():
    """Wyznacza kolejny wolny numer zamówienia."""

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT COALESCE(
                    MAX(
                        SUBSTRING(
                            order_number
                            FROM '^ORD-2026-([0-9]+)$'
                        )::BIGINT
                    ),
                    0
                )
                FROM orders
                WHERE order_number ~ '^ORD-2026-[0-9]+$';
            """)

            last_number = cursor.fetchone()[0]

    return last_number + 1

def insert_order(cursor, order_number, order_data, statuses):
    """
    Zapisuje zamówienie, jego pozycje i historię statusów.

    Funkcja działa wewnątrz transakcji zarządzanej przez wywołującego.
    """

    # 1. Utworzenie zamówienia ze statusem NEW
    cursor.execute(
        """
        INSERT INTO orders (
            order_number,
            customer_id,
            delivery_point_id,
            courier_id,
            status_id,
            ordered_at,
            delivery_fee
        )
        VALUES (%s, %s, %s, NULL, %s, %s, %s)
        RETURNING order_id;
        """,
        (
            order_number,
            order_data["customer_id"],
            order_data["delivery_point_id"],
            statuses["NEW"],
            order_data["ordered_at"],
            order_data["delivery_fee"],
        ),
    )

    order_id = cursor.fetchone()[0]

    # 2. Dodanie pozycji zamówienia
    cursor.executemany(
        """
        INSERT INTO order_items (
            order_id,
            product_id,
            quantity,
            unit_price_at_order
        )
        VALUES (%s, %s, %s, %s);
        """,
        [
            (
                order_id,
                item["product_id"],
                item["quantity"],
                item["unit_price"],
            )
            for item in order_data["items"]
        ],
    )

    # 3. Ustawienie prawidłowej daty pierwszego wpisu historii
    cursor.execute(
        """
        UPDATE order_status_history
        SET changed_at = %s
        WHERE status_history_id = (
            SELECT MAX(status_history_id)
            FROM order_status_history
            WHERE order_id = %s
        );
        """,
        (order_data["ordered_at"], order_id),
    )

    # 4. Przechodzenie przez kolejne statusy
    for status_code, elapsed in order_data["timeline"]:

        changed_at = order_data["ordered_at"] + elapsed

        if status_code == "IN_DELIVERY":
            cursor.execute(
                """
                UPDATE orders
                SET status_id = %s,
                    courier_id = %s
                WHERE order_id = %s;
                """,
                (
                    statuses[status_code],
                    order_data["courier_id"],
                    order_id,
                ),
            )

        else:
            cursor.execute(
                """
                UPDATE orders
                SET status_id = %s
                WHERE order_id = %s;
                """,
                (statuses[status_code], order_id),
            )

        # Trigger tworzy nowy wpis historii z bieżącym czasem.
        # Zastępujemy go wyliczonym czasem symulacji.
        cursor.execute(
            """
            UPDATE order_status_history
            SET changed_at = %s
            WHERE status_history_id = (
                SELECT MAX(status_history_id)
                FROM order_status_history
                WHERE order_id = %s
            );
            """,
            (changed_at, order_id),
        )

    return order_id

def generate_orders(dry_run=True):
    """
    Generuje brakujące zamówienia.

    dry_run=True oznacza test bez trwałego zapisu.
    dry_run=False oznacza właściwe generowanie danych.
    """

    _, plan = get_generation_plan()

    total_to_generate = sum(plan.values())

    if total_to_generate == 0:
        print("Wszystkie zamówienia zostały już wygenerowane.")
        return

    print("=== PLAN GENEROWANIA ZAMÓWIEŃ ===")
    print("Liczba nowych zamówień:", total_to_generate)
    print("Rozkład statusów:", plan)

    reference_data = load_order_reference_data()

    rng = random.Random(RANDOM_SEED + 6000)

    status_queue = build_final_status_queue(plan, rng)

    next_number = get_next_order_number()

    first_order_number = f"ORD-2026-{next_number:06d}"
    last_order_number = (
        f"ORD-2026-{next_number + total_to_generate - 1:06d}"
    )

    generated = 0

    with get_connection() as connection:
        try:
            with connection.cursor() as cursor:

                # Generowanie zamówień
                for index, final_status in enumerate(status_queue):

                    order_data = build_order_data(
                        final_status,
                        reference_data,
                        rng,
                    )

                    order_number = (
                        f"ORD-2026-{next_number + index:06d}"
                    )

                    insert_order(
                        cursor,
                        order_number,
                        order_data,
                        reference_data["statuses"],
                    )

                    generated += 1

                    if generated % 250 == 0:
                        print(
                            f"Wygenerowano {generated} "
                            f"z {total_to_generate} zamówień."
                        )

                print("\n=== KONTROLA WYGENEROWANYCH DANYCH ===")

                # 1. Kontrola rozkładu statusów
                cursor.execute("""
                    SELECT os.code, COUNT(*)
                    FROM orders o
                    JOIN order_statuses os
                        ON os.status_id = o.status_id
                    WHERE o.order_number BETWEEN %s AND %s
                    GROUP BY os.code;
                """, (first_order_number, last_order_number))

                actual_statuses = dict(cursor.fetchall())

                expected_statuses = {
                    status: count
                    for status, count in plan.items()
                    if count > 0
                }

                if actual_statuses != expected_statuses:
                    raise RuntimeError(
                        f"Nieprawidłowy rozkład statusów: "
                        f"{actual_statuses}"
                    )

                print("Rozkład statusów: OK")

                # 2. Kontrola liczby pozycji zamówień
                cursor.execute("""
                    SELECT
                        COUNT(*),
                        MIN(item_count),
                        MAX(item_count),
                        COUNT(*) FILTER (
                            WHERE item_count < %s
                               OR item_count > %s
                        )
                    FROM (
                        SELECT
                            o.order_id,
                            COUNT(oi.order_item_id) AS item_count
                        FROM orders o
                        LEFT JOIN order_items oi
                            ON oi.order_id = o.order_id
                        WHERE o.order_number BETWEEN %s AND %s
                        GROUP BY o.order_id
                    ) AS item_summary;
                """, (
                    MIN_ITEMS_PER_ORDER,
                    MAX_ITEMS_PER_ORDER,
                    first_order_number,
                    last_order_number,
                ))

                item_result = cursor.fetchone()

                if item_result[0] != total_to_generate or item_result[3] != 0:
                    raise RuntimeError(
                        f"Błędna liczba pozycji: {item_result}"
                    )

                print(
                    "Pozycje zamówień: OK",
                    f"(od {item_result[1]} do {item_result[2]} na zamówienie)"
                )

                # 3. Kontrola historii statusów
                cursor.execute("""
                    SELECT
                        os.code,
                        COUNT(osh.status_history_id)
                    FROM orders o
                    JOIN order_statuses os
                        ON os.status_id = o.status_id
                    LEFT JOIN order_status_history osh
                        ON osh.order_id = o.order_id
                    WHERE o.order_number BETWEEN %s AND %s
                    GROUP BY o.order_id, os.code;
                """, (first_order_number, last_order_number))

                history_results = cursor.fetchall()

                invalid_histories = [
                    (status, count)
                    for status, count in history_results
                    if count != len(ORDER_STATUS_PATHS[status]) + 1
                ]

                if invalid_histories:
                    raise RuntimeError(
                        f"Nieprawidłowa historia statusów: "
                        f"{invalid_histories[:5]}"
                    )

                print("Kompletność historii statusów: OK")

                # 4. Kontrola chronologii historii
                cursor.execute("""
                    SELECT COUNT(*)
                    FROM (
                        SELECT
                            osh.changed_at,
                            LAG(osh.changed_at) OVER (
                                PARTITION BY osh.order_id
                                ORDER BY osh.status_history_id
                            ) AS previous_time,
                            o.ordered_at
                        FROM order_status_history osh
                        JOIN orders o
                            ON o.order_id = osh.order_id
                        WHERE o.order_number BETWEEN %s AND %s
                    ) AS history_check
                    WHERE changed_at < ordered_at
                       OR previous_time > changed_at;
                """, (first_order_number, last_order_number))

                chronology_errors = cursor.fetchone()[0]

                if chronology_errors != 0:
                    raise RuntimeError(
                        f"Wykryto błędy chronologii: "
                        f"{chronology_errors}"
                    )

                print("Chronologia historii: OK")

                # 5. Kontrola zgodności klienta i adresu
                cursor.execute("""
                    SELECT COUNT(*)
                    FROM orders o
                    JOIN delivery_points dp
                        ON dp.delivery_point_id = o.delivery_point_id
                    WHERE o.order_number BETWEEN %s AND %s
                      AND (
                          dp.customer_id IS DISTINCT FROM o.customer_id
                          OR dp.point_type <> 'CUSTOMER_ADDRESS'
                      );
                """, (first_order_number, last_order_number))

                address_errors = cursor.fetchone()[0]

                if address_errors != 0:
                    raise RuntimeError(
                        f"Błędne przypisania adresów: {address_errors}"
                    )

                print("Przypisanie klientów do adresów: OK")

                # 6. Kontrola przypisania kurierów
                cursor.execute("""
                    SELECT COUNT(*)
                    FROM orders o
                    JOIN order_statuses os
                        ON os.status_id = o.status_id
                    WHERE o.order_number BETWEEN %s AND %s
                      AND (
                          (
                              os.code IN ('IN_DELIVERY', 'DELIVERED')
                              AND o.courier_id IS NULL
                          )
                          OR
                          (
                              os.code NOT IN ('IN_DELIVERY', 'DELIVERED')
                              AND o.courier_id IS NOT NULL
                          )
                      );
                """, (first_order_number, last_order_number))

                courier_errors = cursor.fetchone()[0]

                if courier_errors != 0:
                    raise RuntimeError(
                        f"Błędne przypisania kurierów: {courier_errors}"
                    )

                print("Przypisanie kurierów: OK")

            # Test nie zapisuje danych na stałe
            if dry_run:
                connection.rollback()
                print("\nTRYB TESTOWY: ROLLBACK")
            else:
                print("\nDane zostaną zatwierdzone po zakończeniu transakcji.")

        except Exception:
            connection.rollback()
            raise

    print("\n=== GENEROWANIE ZAKOŃCZONE ===")
    print("Utworzone zamówienia:", generated)

    if dry_run:
        print("Dane testowe nie zostały zapisane w bazie.")
    else:
        print("Dane zostały zapisane w bazie.")

if __name__ == "__main__":
    generate_orders(dry_run=False)