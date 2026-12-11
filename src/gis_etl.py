from src.database import (
    get_connection,
    get_spatial_connection,
)


def load_spatial_delivery_points():
    """
    Przenosi lokalizacje z bazy operacyjnej
    do przestrzennej bazy PostGIS.
    """

    # ==================================================
    # EXTRACT – pobieranie danych źródłowych
    # ==================================================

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

    print("Pobrane lokalizacje:", len(source_rows))

    if not source_rows:
        raise RuntimeError("Brak lokalizacji do załadowania.")

    source_ids = [row[0] for row in source_rows]

    expected_geometry = sum(
        1 for row in source_rows
        if row[10] is not None and row[11] is not None
    )

    expected_null_geometry = len(source_rows) - expected_geometry

    # ==================================================
    # TRANSFORM + LOAD – tworzenie geometrii i zapis
    # ==================================================

    with get_spatial_connection() as spatial_connection:
        with spatial_connection.cursor() as cursor:

            for row in source_rows:
                cursor.execute("""
                    INSERT INTO gis.delivery_points (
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
                        source_created_at,
                        geom
                    )
                    VALUES (
                        %s, %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s, %s, %s,
                    CASE
                        WHEN %s::numeric IS NULL
                            AND %s::numeric IS NULL
                            THEN NULL
                        ELSE ST_SetSRID(
                            ST_MakePoint(
                                %s::double precision,
                                %s::double precision
                            ),
                            4326
                        )
                    END
                    )

                    ON CONFLICT (source_delivery_point_id)
                    DO UPDATE SET
                        source_customer_id =
                            EXCLUDED.source_customer_id,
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
                        geom = EXCLUDED.geom,
                        loaded_at = NOW();
                """, (
                    *row,
                    row[10],
                    row[11],
                    row[11],
                    row[10],
                ))

            # ==================================================
            # WALIDACJA – kontrola załadowanych lokalizacji
            # ==================================================

            cursor.execute("""
                SELECT
                    COUNT(*),
                    COUNT(DISTINCT source_delivery_point_id),

                    COUNT(*) FILTER (
                        WHERE geom IS NOT NULL
                    ),

                    COUNT(*) FILTER (
                        WHERE geom IS NULL
                    ),

                    COUNT(*) FILTER (
                        WHERE geom IS NOT NULL
                          AND ST_SRID(geom) <> 4326
                    ),

                    COUNT(*) FILTER (
                        WHERE geom IS NOT NULL
                          AND (
                              ABS(ST_X(geom) - longitude::DOUBLE PRECISION)
                                  > 0.000000001
                              OR
                              ABS(ST_Y(geom) - latitude::DOUBLE PRECISION)
                                  > 0.000000001
                          )
                    )

                FROM gis.delivery_points
                WHERE source_delivery_point_id = ANY(%s);
            """, (source_ids,))

            (
                total,
                unique_ids,
                geometry_count,
                null_geometry,
                invalid_srid,
                coordinate_errors,
            ) = cursor.fetchone()

            # Kontrola wyniku wewnątrz transakcji
            if total != len(source_rows):
                raise RuntimeError("Niezgodna liczba lokalizacji.")

            if unique_ids != total:
                raise RuntimeError("Zduplikowane identyfikatory lokalizacji.")

            if geometry_count != expected_geometry:
                raise RuntimeError("Niezgodna liczba geometrii.")

            if null_geometry != expected_null_geometry:
                raise RuntimeError("Niezgodna liczba pustych geometrii.")

            if invalid_srid or coordinate_errors:
                raise RuntimeError(
                    "Wykryto błędny układ współrzędnych "
                    "lub niezgodność geometrii."
                )

    print("=== ŁADOWANIE GIS DELIVERY POINTS ===")
    print("Lokalizacje w PostGIS:", total)
    print("Unikalne identyfikatory:", unique_ids)
    print("Utworzone geometrie:", geometry_count)
    print("Lokalizacje bez geometrii:", null_geometry)
    print("Nieprawidłowy SRID:", invalid_srid)
    print("Niezgodne współrzędne:", coordinate_errors)
    print("Kontrola PostGIS: OK")


if __name__ == "__main__":
    load_spatial_delivery_points()