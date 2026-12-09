import random

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from src.generator_config import (
    DATA_START,
    DATA_END,
    RANDOM_SEED,
    PROJECT_TIMEZONE,
    ORDER_STATUS_PATHS,
    ORDER_TRANSITION_DELAYS_MINUTES,
)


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