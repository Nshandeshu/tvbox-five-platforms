"""Gate scheduled syncs on a continuous four-day UTC calendar."""

from datetime import date, datetime, timezone
import os


ANCHOR = date(2027, 1, 1)


def sync_due(event, today):
    # Manual runs and configuration edits must not wait for the next scheduled day.
    return event != "schedule" or (today - ANCHOR).days % 4 == 0


if __name__ == "__main__":
    today = datetime.now(timezone.utc).date()
    due = sync_due(os.environ["EVENT_NAME"], today)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as stream:
        stream.write("sync=" + str(due).lower() + "\n")
    print(f"UTC date: {today}; sync: {due}")
