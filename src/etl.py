import csv
import json
from datetime import datetime
from pathlib import Path

from src.database import (
    get_connection,
    get_warehouse_connection,
)


# ==================================================
# OBSŁUGA BŁĘDÓW JAKOŚCI DANYCH
# ==================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LOG_DIR = PROJECT_ROOT / "logs"
REJECTED_ROWS_FILE = LOG_DIR / "etl_rejected_rows.csv"


def log_rejected_row(
    source_table,
    source_id,
    error_type,
    error_message,
    record,
    log_file=REJECTED_ROWS_FILE,
):
    """
    Zapisuje informacje o odrzuconym rekordzie do pliku CSV.
    """

    # Utworzenie katalogu logów, jeśli jeszcze nie istnieje
    log_file.parent.mkdir(parents=True, exist_ok=True)

    # Sprawdzenie, czy trzeba utworzyć nagłówek CSV
    write_header = (
        not log_file.exists()
        or log_file.stat().st_size == 0
    )

    with log_file.open(
        "a",
        encoding="utf-8",
        newline=""
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=[
                "timestamp",
                "source_table",
                "source_id",
                "error_type",
                "error_message",
                "record_data",
            ],
        )

        if write_header:
            writer.writeheader()

        writer.writerow({
            "timestamp": datetime.now().astimezone().isoformat(
                timespec="seconds"
            ),
            "source_table": source_table,
            "source_id": source_id,
            "error_type": error_type,
            "error_message": error_message,
            "record_data": json.dumps(
                record,
                ensure_ascii=False,
                default=str,
            ),
        })

# ==================================================
# WALIDACJA STATUSÓW ZAMÓWIEŃ
# ==================================================

VALID_STATUS_CODES = {
    "NEW",
    "ACCEPTED",
    "PREPARING",
    "READY_FOR_DISPATCH",
    "IN_DELIVERY",
    "DELIVERED",
    "CANCELLED",
}


def validate_status_code(status_code):
    """
    Sprawdza poprawność kodu statusu zamówienia.
    Usuwa zbędne spacje i normalizuje wielkość liter.
    """

    if not isinstance(status_code, str):
        raise ValueError(
            f"Status musi być tekstem. Otrzymano: {status_code!r}"
        )

    normalized_code = status_code.strip().upper()

    if normalized_code not in VALID_STATUS_CODES:
        raise ValueError(
            f"Nieobsługiwany kod statusu: {status_code!r}"
        )

    return normalized_code

# ==================================================
# WALIDACJA WYMAGANYCH WARTOŚCI
# ==================================================

def validate_required_fields(record, required_fields):
    """
    Sprawdza, czy wymagane pola rekordu mają wartości.

    Odrzuca None oraz puste ciągi znaków.
    """

    missing_fields = []

    for field in required_fields:
        value = record.get(field)

        if value is None:
            missing_fields.append(field)

        elif isinstance(value, str) and not value.strip():
            missing_fields.append(field)

    if missing_fields:
        raise ValueError(
            "Brak wymaganych wartości w polach: "
            + ", ".join(missing_fields)
        )

    return True

def load_dim_status():
    """
    Pobiera statusy z bazy operacyjnej,
    waliduje je i ładuje poprawne rekordy do hurtowni.
    """

    # EXTRACT – pobieranie danych ze źródła
    with get_connection() as source_connection:
        with source_connection.cursor() as cursor:
            cursor.execute("""
                SELECT
                    status_id,
                    code,
                    name,
                    description,
                    is_final
                FROM order_statuses
                ORDER BY status_id;
            """)

            source_rows = cursor.fetchall()

    print("Pobrane statusy:", len(source_rows))

    # TRANSFORM – walidacja statusów
    valid_rows = []
    rejected_count = 0

    for row in source_rows:
        source_status_id, status_code, name, description, is_final = row

        try:
            normalized_code = validate_status_code(status_code)

        except ValueError as error:
            log_rejected_row(
                source_table="order_statuses",
                source_id=source_status_id,
                error_type="INVALID_STATUS",
                error_message=str(error),
                record={
                    "status_id": source_status_id,
                    "code": status_code,
                    "name": name,
                    "description": description,
                    "is_final": is_final,
                },
            )

            rejected_count += 1
            continue

        valid_rows.append((
            source_status_id,
            normalized_code,
            name,
            description,
            is_final,
        ))

    if not valid_rows:
        raise RuntimeError(
            "Nie znaleziono żadnego poprawnego statusu do załadowania."
        )

    # LOAD – zapis poprawnych statusów do hurtowni
    with get_warehouse_connection() as warehouse_connection:
        with warehouse_connection.cursor() as cursor:

            for row in valid_rows:
                cursor.execute("""
                    INSERT INTO dw.dim_status (
                        source_status_id,
                        status_code,
                        status_name,
                        description,
                        is_final
                    )
                    VALUES (%s, %s, %s, %s, %s)

                    ON CONFLICT (source_status_id)
                    DO UPDATE SET
                        status_code = EXCLUDED.status_code,
                        status_name = EXCLUDED.status_name,
                        description = EXCLUDED.description,
                        is_final = EXCLUDED.is_final,
                        loaded_at = NOW();
                """, row)

            accepted_ids = [
                row[0] for row in valid_rows
            ]

            # Kontrola tylko rekordów zaakceptowanych w tym przebiegu
            cursor.execute("""
                SELECT
                    COUNT(*),
                    COUNT(DISTINCT source_status_id)
                FROM dw.dim_status
                WHERE source_status_id = ANY(%s);
            """, (accepted_ids,))

            total, unique_ids = cursor.fetchone()

            # Walidacja wewnątrz transakcji
            if total != len(valid_rows) or unique_ids != total:
                raise RuntimeError(
                    "Niezgodność liczby poprawnych statusów "
                    "po załadowaniu do hurtowni."
                )

    print("=== ŁADOWANIE DIM_STATUS ===")
    print("Pobrane statusy:", len(source_rows))
    print("Załadowane poprawne statusy:", total)
    print("Odrzucone statusy:", rejected_count)
    print("Unikalne identyfikatory:", unique_ids)
    print("Kontrola statusów: OK")

def load_dim_customer():
    """
    Pobiera klientów z bazy operacyjnej,
    waliduje ich dane i ładuje poprawne rekordy do hurtowni.
    """

    # EXTRACT – pobieranie klientów
    with get_connection() as source_connection:
        with source_connection.cursor() as cursor:
            cursor.execute("""
                SELECT
                    customer_id,
                    first_name,
                    last_name,
                    email,
                    phone,
                    created_at,
                    is_active
                FROM customers
                ORDER BY customer_id;
            """)

            source_rows = cursor.fetchall()

    print("Pobrani klienci:", len(source_rows))

    # TRANSFORM – walidacja rekordów
    valid_rows = []
    rejected_count = 0

    for row in source_rows:

        (
            customer_id,
            first_name,
            last_name,
            email,
            phone,
            created_at,
            is_active,
        ) = row

        record = {
            "customer_id": customer_id,
            "first_name": first_name,
            "last_name": last_name,
            "email": email,
            "phone": phone,
            "created_at": created_at,
            "is_active": is_active,
        }

        try:
            validate_required_fields(
                record,
                (
                    "customer_id",
                    "first_name",
                    "last_name",
                    "email",
                ),
            )

        except ValueError as error:
            log_rejected_row(
                source_table="customers",
                source_id=customer_id,
                error_type="MISSING_REQUIRED_VALUE",
                error_message=str(error),
                record=record,
            )

            rejected_count += 1
            continue

        valid_rows.append(row)

    if not valid_rows:
        raise RuntimeError(
            "Nie znaleziono żadnego poprawnego klienta do załadowania."
        )

    # LOAD – zapis poprawnych klientów do hurtowni
    with get_warehouse_connection() as warehouse_connection:
        with warehouse_connection.cursor() as cursor:

            for row in valid_rows:
                cursor.execute("""
                    INSERT INTO dw.dim_customer (
                        source_customer_id,
                        first_name,
                        last_name,
                        email,
                        phone,
                        customer_created_at,
                        is_active
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s)

                    ON CONFLICT (source_customer_id)
                    DO UPDATE SET
                        first_name = EXCLUDED.first_name,
                        last_name = EXCLUDED.last_name,
                        email = EXCLUDED.email,
                        phone = EXCLUDED.phone,
                        customer_created_at =
                            EXCLUDED.customer_created_at,
                        is_active = EXCLUDED.is_active,
                        loaded_at = NOW();
                """, row)

            accepted_ids = [
                row[0] for row in valid_rows
            ]

            # Kontrola załadowanych rekordów
            cursor.execute("""
                SELECT
                    COUNT(*),
                    COUNT(DISTINCT source_customer_id)
                FROM dw.dim_customer
                WHERE source_customer_id = ANY(%s);
            """, (accepted_ids,))

            total, unique_ids = cursor.fetchone()

            # Walidacja wewnątrz transakcji
            if total != len(valid_rows) or unique_ids != total:
                raise RuntimeError(
                    "Niezgodność liczby poprawnych klientów "
                    "po załadowaniu do hurtowni."
                )

    print("=== ŁADOWANIE DIM_CUSTOMER ===")
    print("Pobrani klienci:", len(source_rows))
    print("Załadowani poprawni klienci:", total)
    print("Odrzuceni klienci:", rejected_count)
    print("Unikalne identyfikatory:", unique_ids)
    print("Kontrola klientów: OK")
        
        
def load_dim_product():
    """Ładuje produkty wraz z informacjami o kategoriach."""

    # EXTRACT – produkty połączone z kategoriami
    with get_connection() as source_connection:
        with source_connection.cursor() as cursor:
            cursor.execute("""
                SELECT
                    p.product_id,
                    p.sku,
                    p.name,
                    p.category_id,
                    c.name,
                    c.description,
                    p.description,
                    p.unit,
                    p.sale_price,
                    p.is_active
                FROM products p
                JOIN categories c
                    ON c.category_id = p.category_id
                ORDER BY p.product_id;
            """)

            source_rows = cursor.fetchall()

    print("Pobrane produkty:", len(source_rows))

    # LOAD – zapis do hurtowni
    with get_warehouse_connection() as warehouse_connection:
        with warehouse_connection.cursor() as cursor:

            for row in source_rows:
                cursor.execute("""
                    INSERT INTO dw.dim_product (
                        source_product_id,
                        sku,
                        product_name,
                        category_source_id,
                        category_name,
                        category_description,
                        product_description,
                        unit,
                        current_sale_price,
                        is_active
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)

                    ON CONFLICT (source_product_id)
                    DO UPDATE SET
                        sku = EXCLUDED.sku,
                        product_name = EXCLUDED.product_name,
                        category_source_id = EXCLUDED.category_source_id,
                        category_name = EXCLUDED.category_name,
                        category_description = EXCLUDED.category_description,
                        product_description = EXCLUDED.product_description,
                        unit = EXCLUDED.unit,
                        current_sale_price = EXCLUDED.current_sale_price,
                        is_active = EXCLUDED.is_active,
                        loaded_at = NOW();
                """, row)

            cursor.execute("""
                SELECT
                    COUNT(*),
                    COUNT(DISTINCT source_product_id),
                    COUNT(*) FILTER (
                        WHERE current_sale_price < 0
                    )
                FROM dw.dim_product;
            """)

            total, unique_ids, invalid_prices = cursor.fetchone()

    if total != len(source_rows) or unique_ids != total:
        raise RuntimeError("Niezgodność liczby produktów!")

    if invalid_prices:
        raise RuntimeError(
            f"Wykryto nieprawidłowe ceny: {invalid_prices}"
        )

    print("=== ŁADOWANIE DIM_PRODUCT ===")
    print("Produkty w hurtowni:", total)
    print("Unikalne identyfikatory:", unique_ids)
    print("Nieprawidłowe ceny:", invalid_prices)
    print("Kontrola produktów: OK")
    
def load_dim_courier():
    """Ładuje kurierów do wymiaru dw.dim_courier."""

    # EXTRACT
    with get_connection() as source_connection:
        with source_connection.cursor() as cursor:
            cursor.execute("""
                SELECT
                    courier_id,
                    first_name,
                    last_name,
                    phone,
                    email,
                    hired_at,
                    is_active
                FROM couriers
                ORDER BY courier_id;
            """)

            source_rows = cursor.fetchall()

    print("Pobrani kurierzy:", len(source_rows))

    # LOAD
    with get_warehouse_connection() as warehouse_connection:
        with warehouse_connection.cursor() as cursor:

            for row in source_rows:
                cursor.execute("""
                    INSERT INTO dw.dim_courier (
                        source_courier_id,
                        first_name,
                        last_name,
                        phone,
                        email,
                        hired_at,
                        is_active
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s)

                    ON CONFLICT (source_courier_id)
                    DO UPDATE SET
                        first_name = EXCLUDED.first_name,
                        last_name = EXCLUDED.last_name,
                        phone = EXCLUDED.phone,
                        email = EXCLUDED.email,
                        hired_at = EXCLUDED.hired_at,
                        is_active = EXCLUDED.is_active,
                        loaded_at = NOW();
                """, row)

            cursor.execute("""
                SELECT
                    COUNT(*),
                    COUNT(DISTINCT source_courier_id)
                FROM dw.dim_courier;
            """)

            total, unique_ids = cursor.fetchone()

    if total != len(source_rows) or unique_ids != total:
        raise RuntimeError("Niezgodność liczby kurierów!")

    print("=== ŁADOWANIE DIM_COURIER ===")
    print("Kurierzy w hurtowni:", total)
    print("Unikalne identyfikatory:", unique_ids)
    print("Kontrola kurierów: OK")

def load_dim_delivery_point():
    """Ładuje adresy klientów i punkty odbioru do hurtowni."""

    # EXTRACT – pobieranie punktów dostaw
    with get_connection() as source_connection:
        with source_connection.cursor() as cursor:
            cursor.execute("""
                SELECT
                    delivery_point_id,
                    customer_id,
                    point_type,
                    point_name,
                    street,
                    building_number,
                    apartment_number,
                    postal_code,
                    city,
                    country_code,
                    latitude,
                    longitude,
                    is_active,
                    created_at
                FROM delivery_points
                ORDER BY delivery_point_id;
            """)

            source_rows = cursor.fetchall()

    print("Pobrane punkty dostaw:", len(source_rows))

    # LOAD – zapis do hurtowni
    with get_warehouse_connection() as warehouse_connection:
        with warehouse_connection.cursor() as cursor:

            for row in source_rows:
                cursor.execute("""
                    INSERT INTO dw.dim_delivery_point (
                        source_delivery_point_id,
                        source_customer_id,
                        point_type,
                        point_name,
                        street,
                        building_number,
                        apartment_number,
                        postal_code,
                        city,
                        country_code,
                        latitude,
                        longitude,
                        is_active,
                        source_created_at
                    )
                    VALUES (
                        %s, %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s, %s, %s
                    )

                    ON CONFLICT (source_delivery_point_id)
                    DO UPDATE SET
                        source_customer_id = EXCLUDED.source_customer_id,
                        point_type = EXCLUDED.point_type,
                        point_name = EXCLUDED.point_name,
                        street = EXCLUDED.street,
                        building_number = EXCLUDED.building_number,
                        apartment_number = EXCLUDED.apartment_number,
                        postal_code = EXCLUDED.postal_code,
                        city = EXCLUDED.city,
                        country_code = EXCLUDED.country_code,
                        latitude = EXCLUDED.latitude,
                        longitude = EXCLUDED.longitude,
                        is_active = EXCLUDED.is_active,
                        source_created_at = EXCLUDED.source_created_at,
                        loaded_at = NOW();
                """, row)

            cursor.execute("""
                SELECT
                    COUNT(*),
                    COUNT(DISTINCT source_delivery_point_id),

                    COUNT(*) FILTER (
                        WHERE point_type = 'CUSTOMER_ADDRESS'
                    ),

                    COUNT(*) FILTER (
                        WHERE point_type = 'PICKUP_POINT'
                    ),

                    COUNT(*) FILTER (
                        WHERE
                            (latitude IS NULL)
                            IS DISTINCT FROM
                            (longitude IS NULL)
                            OR latitude NOT BETWEEN -90 AND 90
                            OR longitude NOT BETWEEN -180 AND 180
                    ),

                    COUNT(*) FILTER (
                        WHERE
                            (point_type = 'CUSTOMER_ADDRESS'
                             AND source_customer_id IS NULL)
                            OR
                            (point_type = 'PICKUP_POINT'
                             AND (
                                 source_customer_id IS NOT NULL
                                 OR point_name IS NULL
                             ))
                    )

                FROM dw.dim_delivery_point;
            """)

            result = cursor.fetchone()

    (
        total,
        unique_ids,
        customer_addresses,
        pickup_points,
        invalid_coordinates,
        invalid_owners,
    ) = result

    # Walidacja wyników
    if total != len(source_rows) or unique_ids != total:
        raise RuntimeError("Niezgodność liczby punktów dostaw!")

    if customer_addresses != 200 or pickup_points != 15:
        raise RuntimeError("Nieprawidłowy podział punktów dostaw!")

    if invalid_coordinates or invalid_owners:
        raise RuntimeError(
            "Wykryto błędy współrzędnych lub przypisania właściciela!"
        )

    print("=== ŁADOWANIE DIM_DELIVERY_POINT ===")
    print("Punkty w hurtowni:", total)
    print("Adresy klientów:", customer_addresses)
    print("Punkty odbioru:", pickup_points)
    print("Nieprawidłowe współrzędne:", invalid_coordinates)
    print("Nieprawidłowe przypisania:", invalid_owners)
    print("Kontrola lokalizacji: OK")

def load_fact_orders():
    """Ładuje zamówienia do tabeli faktów dw.fact_orders."""

    # ==================================================
    # EXTRACT – pobieranie zamówień z bazy operacyjnej
    # ==================================================

    with get_connection() as source_connection:
        with source_connection.cursor() as cursor:

            cursor.execute("""
                WITH order_amounts AS (
                    SELECT
                        order_id,
                        COUNT(*)::SMALLINT AS item_count,
                        SUM(
                            ROUND(
                                quantity * unit_price_at_order,
                                2
                            )
                        )::NUMERIC(14,2) AS products_amount
                    FROM order_items
                    GROUP BY order_id
                )

                SELECT
                    o.order_id,
                    o.order_number,

                    TO_CHAR(
                        o.ordered_at AT TIME ZONE 'Europe/Warsaw',
                        'YYYYMMDD'
                    )::INTEGER AS date_key,

                    o.customer_id,
                    o.delivery_point_id,
                    o.courier_id,
                    o.status_id,
                    o.ordered_at,

                    COALESCE(oa.item_count, 0)::SMALLINT,
                    COALESCE(
                        oa.products_amount,
                        0
                    )::NUMERIC(14,2),

                    o.delivery_fee,

                    (
                        COALESCE(oa.products_amount, 0)
                        + o.delivery_fee
                    )::NUMERIC(14,2) AS order_total

                FROM orders o

                LEFT JOIN order_amounts oa
                    ON oa.order_id = o.order_id

                ORDER BY o.order_id;
            """)

            source_rows = cursor.fetchall()

    print("Pobrane zamówienia:", len(source_rows))

    # ==================================================
    # EXTRACT – pobranie map identyfikatorów wymiarów
    # ==================================================

    with get_warehouse_connection() as warehouse_connection:
        with warehouse_connection.cursor() as cursor:

            cursor.execute("""
                SELECT source_customer_id, customer_key
                FROM dw.dim_customer;
            """)
            customer_map = dict(cursor.fetchall())

            cursor.execute("""
                SELECT source_product_id, product_key
                FROM dw.dim_product;
            """)
            product_map = dict(cursor.fetchall())

            cursor.execute("""
                SELECT
                    source_delivery_point_id,
                    delivery_point_key
                FROM dw.dim_delivery_point;
            """)
            delivery_point_map = dict(cursor.fetchall())

            cursor.execute("""
                SELECT source_courier_id, courier_key
                FROM dw.dim_courier;
            """)
            courier_map = dict(cursor.fetchall())

            cursor.execute("""
                SELECT source_status_id, status_key
                FROM dw.dim_status;
            """)
            status_map = dict(cursor.fetchall())

            cursor.execute("""
                SELECT date_key
                FROM dw.dim_date;
            """)
            date_keys = {
                row[0] for row in cursor.fetchall()
            }

    # ==================================================
    # TRANSFORM – zamiana kluczy źródłowych na DW keys
    # ==================================================

    fact_rows = []

    for row in source_rows:

        (
            source_order_id,
            order_number,
            date_key,
            source_customer_id,
            source_delivery_point_id,
            source_courier_id,
            source_status_id,
            ordered_at,
            item_count,
            products_amount,
            delivery_fee,
            order_total,
        ) = row

        # Sprawdzenie kompletności wymiarów
        if source_customer_id not in customer_map:
            raise RuntimeError(
                f"Brak klienta w hurtowni: {source_customer_id}"
            )

        if source_delivery_point_id not in delivery_point_map:
            raise RuntimeError(
                f"Brak punktu dostaw: {source_delivery_point_id}"
            )

        if source_status_id not in status_map:
            raise RuntimeError(
                f"Brak statusu: {source_status_id}"
            )

        if source_courier_id is not None:
            if source_courier_id not in courier_map:
                raise RuntimeError(
                    f"Brak kuriera: {source_courier_id}"
                )

        if date_key not in date_keys:
            raise RuntimeError(
                f"Brak daty w dim_date: {date_key}"
            )

        if item_count < 1:
            raise RuntimeError(
                f"Zamówienie bez pozycji: {source_order_id}"
            )

        customer_key = customer_map[source_customer_id]
        delivery_point_key = delivery_point_map[
            source_delivery_point_id
        ]
        courier_key = (
            courier_map[source_courier_id]
            if source_courier_id is not None
            else None
        )
        status_key = status_map[source_status_id]

        fact_rows.append((
            source_order_id,
            order_number,
            date_key,
            customer_key,
            delivery_point_key,
            courier_key,
            status_key,
            ordered_at,
            item_count,
            products_amount,
            delivery_fee,
            order_total,
        ))

    print("Przygotowane rekordy faktów:", len(fact_rows))

    # ==================================================
    # LOAD – zapis do hurtowni
    # ==================================================

    with get_warehouse_connection() as warehouse_connection:
        with warehouse_connection.cursor() as cursor:

            for row in fact_rows:

                cursor.execute("""
                    INSERT INTO dw.fact_orders (
                        source_order_id,
                        order_number,
                        date_key,
                        customer_key,
                        delivery_point_key,
                        courier_key,
                        status_key,
                        ordered_at,
                        item_count,
                        products_amount,
                        delivery_fee,
                        order_total
                    )
                    VALUES (
                        %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s, %s
                    )

                    ON CONFLICT (source_order_id)
                    DO UPDATE SET
                        order_number = EXCLUDED.order_number,
                        date_key = EXCLUDED.date_key,
                        customer_key = EXCLUDED.customer_key,
                        delivery_point_key = EXCLUDED.delivery_point_key,
                        courier_key = EXCLUDED.courier_key,
                        status_key = EXCLUDED.status_key,
                        ordered_at = EXCLUDED.ordered_at,
                        item_count = EXCLUDED.item_count,
                        products_amount = EXCLUDED.products_amount,
                        delivery_fee = EXCLUDED.delivery_fee,
                        order_total = EXCLUDED.order_total,
                        loaded_at = NOW();
                """, row)

            # Kontrola załadowanych rekordów
            cursor.execute("""
                SELECT
                    COUNT(*),
                    COUNT(DISTINCT source_order_id),

                    COUNT(*) FILTER (
                        WHERE item_count < 1
                    ),

                    COUNT(*) FILTER (
                        WHERE order_total <>
                            products_amount + delivery_fee
                    )

                FROM dw.fact_orders;
            """)

            total, unique_ids, empty_orders, invalid_totals = (
                cursor.fetchone()
            )

    # ==================================================
    # WALIDACJA
    # ==================================================

    if total != len(source_rows):
        raise RuntimeError(
            f"Niezgodność liczby zamówień: "
            f"źródło={len(source_rows)}, hurtownia={total}"
        )

    if unique_ids != total:
        raise RuntimeError(
            "Wykryto powtarzające się identyfikatory źródłowe."
        )

    if empty_orders or invalid_totals:
        raise RuntimeError(
            "Wykryto błędy wartości lub pozycji zamówień."
        )

    print("=== ŁADOWANIE FACT_ORDERS ===")
    print("Zamówienia w hurtowni:", total)
    print("Unikalne identyfikatory:", unique_ids)
    print("Zamówienia bez pozycji:", empty_orders)
    print("Nieprawidłowe sumy:", invalid_totals)
    print("Kontrola fact_orders: OK")
    
def load_fact_sales():
    """Ładuje pozycje zamówień do dw.fact_sales."""

    # EXTRACT – pobieranie pozycji z bazy operacyjnej
    with get_connection() as source_connection:
        with source_connection.cursor() as cursor:
            cursor.execute("""
                SELECT
                    order_item_id,
                    order_id,
                    product_id,
                    quantity,
                    unit_price_at_order
                FROM order_items
                ORDER BY order_item_id;
            """)

            source_rows = cursor.fetchall()

    print("Pobrane pozycje zamówień:", len(source_rows))

    # TRANSFORM + LOAD
    with get_warehouse_connection() as warehouse_connection:
        with warehouse_connection.cursor() as cursor:

            # Mapowanie identyfikatorów zamówień
            cursor.execute("""
                SELECT source_order_id, order_fact_key
                FROM dw.fact_orders;
            """)

            order_map = dict(cursor.fetchall())

            # Mapowanie identyfikatorów produktów
            cursor.execute("""
                SELECT source_product_id, product_key
                FROM dw.dim_product;
            """)

            product_map = dict(cursor.fetchall())

            prepared_rows = []

            # Przygotowanie rekordów
            for row in source_rows:

                (
                    source_item_id,
                    source_order_id,
                    source_product_id,
                    quantity,
                    unit_price,
                ) = row

                if source_order_id not in order_map:
                    raise RuntimeError(
                        f"Brak zamówienia w hurtowni: {source_order_id}"
                    )

                if source_product_id not in product_map:
                    raise RuntimeError(
                        f"Brak produktu w hurtowni: {source_product_id}"
                    )

                order_fact_key = order_map[source_order_id]
                product_key = product_map[source_product_id]

                prepared_rows.append((
                    source_item_id,
                    order_fact_key,
                    product_key,
                    quantity,
                    unit_price,
                    quantity,
                    unit_price,
                ))

            print("Przygotowane pozycje:", len(prepared_rows))

            # LOAD – zapis pozycji
            for row in prepared_rows:
                cursor.execute("""
                    INSERT INTO dw.fact_sales (
                        source_order_item_id,
                        order_fact_key,
                        product_key,
                        quantity,
                        unit_price_at_order,
                        line_total
                    )
                    VALUES (
                        %s, %s, %s, %s, %s,
                        ROUND(%s * %s, 2)
                    )

                    ON CONFLICT (source_order_item_id)
                    DO UPDATE SET
                        order_fact_key = EXCLUDED.order_fact_key,
                        product_key = EXCLUDED.product_key,
                        quantity = EXCLUDED.quantity,
                        unit_price_at_order =
                            EXCLUDED.unit_price_at_order,
                        line_total = EXCLUDED.line_total,
                        loaded_at = NOW();
                """, row)

            # Kontrola zapisanych rekordów
            cursor.execute("""
                SELECT
                    COUNT(*),
                    COUNT(DISTINCT source_order_item_id),

                    COUNT(*) FILTER (
                        WHERE line_total <>
                            ROUND(quantity * unit_price_at_order, 2)
                    )

                FROM dw.fact_sales;
            """)

            total, unique_ids, invalid_totals = cursor.fetchone()

            # Kontrola zgodności wartości z fact_orders
            cursor.execute("""
                SELECT COUNT(*)
                FROM (
                    SELECT
                        fo.order_fact_key,
                        fo.products_amount,
                        COALESCE(SUM(fs.line_total), 0) AS sales_amount
                    FROM dw.fact_orders fo
                    LEFT JOIN dw.fact_sales fs
                        ON fs.order_fact_key = fo.order_fact_key
                    GROUP BY
                        fo.order_fact_key,
                        fo.products_amount
                    HAVING
                        fo.products_amount <>
                        COALESCE(SUM(fs.line_total), 0)
                ) AS discrepancies;
            """)

            amount_discrepancies = cursor.fetchone()[0]

    # Walidacja
    if total != len(source_rows):
        raise RuntimeError("Niezgodność liczby pozycji sprzedaży!")

    if unique_ids != total:
        raise RuntimeError("Wykryto zduplikowane pozycje sprzedaży!")

    if invalid_totals or amount_discrepancies:
        raise RuntimeError(
            "Wykryto niezgodność wartości pozycji lub zamówień."
        )

    print("=== ŁADOWANIE FACT_SALES ===")
    print("Pozycje w hurtowni:", total)
    print("Unikalne identyfikatory:", unique_ids)
    print("Nieprawidłowe wartości pozycji:", invalid_totals)
    print("Niezgodności z fact_orders:", amount_discrepancies)
    print("Kontrola fact_sales: OK")

def load_fact_order_status_events():
    """Ładuje historię zmian statusów do hurtowni."""

    # ==================================================
    # EXTRACT – pobieranie historii i obliczanie czasu
    # ==================================================

    with get_connection() as source_connection:
        with source_connection.cursor() as cursor:

            cursor.execute("""
                WITH event_timeline AS (
                    SELECT
                        osh.status_history_id,
                        osh.order_id,
                        osh.status_id,
                        osh.changed_at,
                        osh.comment,

                        ROW_NUMBER() OVER (
                            PARTITION BY osh.order_id
                            ORDER BY
                                osh.changed_at,
                                osh.status_history_id
                        ) AS event_sequence,

                        LEAD(osh.changed_at) OVER (
                            PARTITION BY osh.order_id
                            ORDER BY
                                osh.changed_at,
                                osh.status_history_id
                        ) AS next_changed_at

                    FROM order_status_history osh
                )

                SELECT
                    e.status_history_id,
                    e.order_id,
                    e.status_id,
                    s.code AS status_code,
                    e.event_sequence,
                    e.changed_at,

                    CASE
                        WHEN e.next_changed_at IS NOT NULL
                        THEN ROUND(
                            EXTRACT(
                                EPOCH FROM (
                                    e.next_changed_at - e.changed_at
                                )
                            )::NUMERIC / 60,
                            2
                        )
                        ELSE NULL
                    END AS duration_minutes,

                    e.comment,
                    o.courier_id,

                    TO_CHAR(
                        e.changed_at AT TIME ZONE 'Europe/Warsaw',
                        'YYYYMMDD'
                    )::INTEGER AS date_key

                FROM event_timeline e

                JOIN orders o
                    ON o.order_id = e.order_id

                JOIN order_statuses s
                    ON s.status_id = e.status_id

                ORDER BY
                    e.order_id,
                    e.event_sequence;
            """)

            source_rows = cursor.fetchall()

    print("Pobrane zdarzenia statusów:", len(source_rows))

    # ==================================================
    # TRANSFORM – pobieranie map identyfikatorów DW
    # ==================================================

    with get_warehouse_connection() as warehouse_connection:
        with warehouse_connection.cursor() as cursor:

            cursor.execute("""
                SELECT source_order_id, order_fact_key
                FROM dw.fact_orders;
            """)
            order_map = dict(cursor.fetchall())

            cursor.execute("""
                SELECT source_status_id, status_key
                FROM dw.dim_status;
            """)
            status_map = dict(cursor.fetchall())

            cursor.execute("""
                SELECT source_courier_id, courier_key
                FROM dw.dim_courier;
            """)
            courier_map = dict(cursor.fetchall())

            cursor.execute("""
                SELECT date_key
                FROM dw.dim_date;
            """)
            date_keys = {
                row[0] for row in cursor.fetchall()
            }

    # Przygotowanie rekordów do załadowania
    prepared_rows = []

    for row in source_rows:

        (
            source_history_id,
            source_order_id,
            source_status_id,
            status_code,
            event_sequence,
            changed_at,
            duration_minutes,
            event_comment,
            source_courier_id,
            date_key,
        ) = row

        # Kontrola powiązania zamówienia
        if source_order_id not in order_map:
            raise RuntimeError(
                f"Brak zamówienia w hurtowni: {source_order_id}"
            )

        # Kontrola powiązania statusu
        if source_status_id not in status_map:
            raise RuntimeError(
                f"Brak statusu w hurtowni: {source_status_id}"
            )

        # Kontrola daty
        if date_key not in date_keys:
            raise RuntimeError(
                f"Brak daty w dim_date: {date_key}"
            )

        # Kurier jest przypisywany do zdarzeń dostawy
        courier_key = None

        if status_code in ("IN_DELIVERY", "DELIVERED"):

            if source_courier_id is None:
                raise RuntimeError(
                    f"Brak kuriera dla zdarzenia {source_history_id}"
                )

            if source_courier_id not in courier_map:
                raise RuntimeError(
                    f"Nie znaleziono kuriera: {source_courier_id}"
                )

            courier_key = courier_map[source_courier_id]

        # Kontrola czasu
        if duration_minutes is not None and duration_minutes < 0:
            raise RuntimeError(
                f"Ujemny czas zdarzenia: {source_history_id}"
            )

        prepared_rows.append((
            source_history_id,
            order_map[source_order_id],
            status_map[source_status_id],
            date_key,
            courier_key,
            event_sequence,
            changed_at,
            duration_minutes,
            event_comment,
        ))

    print("Przygotowane zdarzenia:", len(prepared_rows))

    # ==================================================
    # LOAD – zapis do fact_order_status_events
    # ==================================================

    with get_warehouse_connection() as warehouse_connection:
        with warehouse_connection.cursor() as cursor:

            for row in prepared_rows:

                cursor.execute("""
                    INSERT INTO dw.fact_order_status_events (
                        source_status_history_id,
                        order_fact_key,
                        status_key,
                        date_key,
                        courier_key,
                        event_sequence,
                        changed_at,
                        duration_in_status_minutes,
                        event_comment
                    )
                    VALUES (
                        %s, %s, %s, %s, %s,
                        %s, %s, %s, %s
                    )

                    ON CONFLICT (source_status_history_id)
                    DO UPDATE SET
                        order_fact_key = EXCLUDED.order_fact_key,
                        status_key = EXCLUDED.status_key,
                        date_key = EXCLUDED.date_key,
                        courier_key = EXCLUDED.courier_key,
                        event_sequence = EXCLUDED.event_sequence,
                        changed_at = EXCLUDED.changed_at,
                        duration_in_status_minutes =
                            EXCLUDED.duration_in_status_minutes,
                        event_comment = EXCLUDED.event_comment,
                        loaded_at = NOW();
                """, row)

            # Kontrola załadowanych rekordów
            cursor.execute("""
                SELECT
                    COUNT(*),
                    COUNT(DISTINCT source_status_history_id),

                    COUNT(*) FILTER (
                        WHERE duration_in_status_minutes < 0
                    ),

                    COUNT(*) FILTER (
                        WHERE duration_in_status_minutes IS NULL
                    ),

                    COUNT(*) FILTER (
                        WHERE courier_key IS NULL
                          AND status_key IN (
                              SELECT status_key
                              FROM dw.dim_status
                              WHERE status_code IN (
                                  'IN_DELIVERY',
                                  'DELIVERED'
                              )
                          )
                    )

                FROM dw.fact_order_status_events;
            """)

            (
                total,
                unique_ids,
                invalid_durations,
                final_events,
                missing_couriers,
            ) = cursor.fetchone()

            cursor.execute("""
                SELECT COUNT(*)
                FROM dw.fact_orders;
            """)

            expected_final_events = cursor.fetchone()[0]

    # ==================================================
    # WALIDACJA
    # ==================================================

    if total != len(source_rows):
        raise RuntimeError(
            f"Niezgodność liczby zdarzeń: "
            f"źródło={len(source_rows)}, hurtownia={total}"
        )

    if unique_ids != total:
        raise RuntimeError(
            "Wykryto powtarzające się identyfikatory zdarzeń."
        )

    if invalid_durations:
        raise RuntimeError(
            f"Wykryto ujemne czasy: {invalid_durations}"
        )

    if final_events != expected_final_events:
        raise RuntimeError(
            "Nieprawidłowa liczba ostatnich zdarzeń historii."
        )

    if missing_couriers:
        raise RuntimeError(
            f"Brakuje kurierów przy zdarzeniach dostawy: "
            f"{missing_couriers}"
        )

    print("=== ŁADOWANIE FACT_ORDER_STATUS_EVENTS ===")
    print("Zdarzenia w hurtowni:", total)
    print("Unikalne identyfikatory:", unique_ids)
    print("Ostatnie zdarzenia:", final_events)
    print("Ujemne czasy:", invalid_durations)
    print("Brakujący kurierzy:", missing_couriers)
    print("Kontrola historii: OK")

if __name__ == "__main__":
    load_dim_status()
    load_dim_customer()
    load_dim_product()
    load_dim_courier()
    load_dim_delivery_point()
    
    
    load_fact_orders()
    load_fact_sales()
    load_fact_order_status_events()