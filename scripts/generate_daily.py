"""Unscheduled generation is intentionally unavailable."""
if __name__ == "__main__":
    raise SystemExit("Only the authorized scheduled worker can publish a Daily.")
