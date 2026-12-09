import random

from src.database import get_connection
from src.generator_config import RANDOM_SEED

from src.order_generator import (
    load_order_reference_data,
    build_order_data,
    insert_order,
)


TEST_ORDER_NUMBER = "TEST-ROLLBACK-000001"


# Przygotowanie przykładowego zamówienia
reference_data = load_order_reference_data()

rng = random.Random(RANDOM_SEED)

order_data = build_order_data(
    "DELIVERED",
    reference_data,
    rng,
)

statuses = reference_data["statuses"]


with get_connection() as connection:

    try:
        with connection.cursor() as cursor:

            # Kontrola, czy numer testowy nie istnieje
            cursor.execute(
                """
                SELECT EXISTS (
                    SELECT 1
                    FROM orders
                    WHERE order_number = %s
                );
                """,
                (TEST_ORDER_NUMBER,),
            )

            if cursor.fetchone()[0]:
                raise RuntimeError(
                    "Testowy numer zamówienia już istnieje."
                )

            # Wstawienie zamówienia
            order_id = insert_order(
                cursor,
                TEST_ORDER_NUMBER,
                order_data,
                statuses,
            )

            # Kontrola utworzonych danych
            cursor.execute(
                """
                SELECT
                    o.order_number,
                    os.code,
                    (
                        SELECT COUNT(*)
                        FROM order_items oi
                        WHERE oi.order_id = o.order_id
                    ),
                    (
                        SELECT COUNT(*)
                        FROM order_status_history osh
                        WHERE osh.order_id = o.order_id
                    )
                FROM orders o
                JOIN order_statuses os
                    ON os.status_id = o.status_id
                WHERE o.order_id = %s;
                """,
                (order_id,),
            )

            result = cursor.fetchone()

        print("=== TEST ZAPISU ZAMÓWIENIA ===")
        print("Numer:", result[0])
        print("Status końcowy:", result[1])
        print("Liczba pozycji:", result[2])
        print("Liczba wpisów historii:", result[3])

        # Wycofanie wszystkich zmian testowych
        connection.rollback()

        print("\n=== TEST ROLLBACK ===")

        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT EXISTS (
                    SELECT 1
                    FROM orders
                    WHERE order_number = %s
                );
                """,
                (TEST_ORDER_NUMBER,),
            )

            exists = cursor.fetchone()[0]

        print("Zamówienie istnieje po ROLLBACK:", exists)

        if exists:
            raise RuntimeError(
                "BŁĄD: zamówienie pozostało w bazie."
            )

        print("Test zakończony poprawnie.")

    except Exception:
        connection.rollback()
        raise