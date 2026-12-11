from src.database import (
    get_connection,
    get_warehouse_connection,
)


def load_dim_status():
    """
    Pobiera statusy z bazy operacyjnej
    i ładuje je do wymiaru dw.dim_status.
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

    # TRANSFORM + LOAD – zapis w hurtowni
    with get_warehouse_connection() as warehouse_connection:
        with warehouse_connection.cursor() as cursor:

            for row in source_rows:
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

            cursor.execute("""
                SELECT COUNT(*)
                FROM dw.dim_status;
            """)

            total = cursor.fetchone()[0]

    if total != len(source_rows):
        raise RuntimeError(
            f"Niezgodność liczby statusów: "
            f"źródło={len(source_rows)}, hurtownia={total}"
        )

    print("=== ŁADOWANIE DIM_STATUS ===")
    print("Statusy w hurtowni:", total)
    print("Kontrola liczby rekordów: OK")

def load_dim_customer():
    """
    Pobiera klientów z bazy operacyjnej
    i ładuje ich do dw.dim_customer.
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

    # LOAD – zapis do hurtowni
    with get_warehouse_connection() as warehouse_connection:
        with warehouse_connection.cursor() as cursor:

            for row in source_rows:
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

            cursor.execute("""
                SELECT COUNT(*)
                FROM dw.dim_customer;
            """)

            total = cursor.fetchone()[0]

    if total != len(source_rows):
        raise RuntimeError(
            f"Niezgodność liczby klientów: "
            f"źródło={len(source_rows)}, hurtownia={total}"
        )
    print("=== ŁADOWANIE DIM_CUSTOMER ===")
    print("Klienci w hurtowni:", total)
    print("Kontrola liczby rekordów: OK")
        
        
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
    
    
if __name__ == "__main__":
    load_dim_status()
    load_dim_customer()
    load_dim_product()
    load_dim_courier()
    load_dim_delivery_point()