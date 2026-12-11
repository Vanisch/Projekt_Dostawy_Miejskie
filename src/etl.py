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


if __name__ == "__main__":
    load_dim_status()