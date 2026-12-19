from app.integrations.cache import (
    delete_cache,
    get_cache,
    set_cache,
)


def main():

    key = "flowpilot:cache:test"

    sample_data = {
        "tracking_number": "FLOW1001",
        "origin": "Delhi",
        "destination": "Mumbai",
        "status": "in_transit",
    }

    # Store data.
    stored = set_cache(
        key,
        sample_data,
        ttl=60,
    )
    print("Stored:", stored)

    # Retrieve data.
    retrieved = get_cache(key)
    print("Retrieved:", retrieved)

    # Compare original and retrieved data.
    print("Data matches:", retrieved == sample_data)

    # Delete cached data.
    deleted = delete_cache(key)
    print("Deleted:", deleted)

    # Verify deletion.
    print("After deletion:", get_cache(key))


if __name__ == "__main__":
    main()
