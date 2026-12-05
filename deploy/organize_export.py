"""Export confirmed, synced signups for authorized organizing staff only."""
import csv
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import sys


def spreadsheet_safe(value):
    if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@')):
        return "'" + value
    return value


if __name__ == '__main__':
    path = Path('/var/lib/eag-organize/contacts.sqlite3')
    with sqlite3.connect(path.as_uri() + '?mode=ro', uri=True) as conn:
        writer = csv.writer(sys.stdout)
        writer.writerow(('email', 'zip', 'consent_version', 'confirmed_utc'))
        for row in conn.execute("SELECT email,zip,consent,confirmed FROM contacts "
                                "WHERE sync_result='subscribed' ORDER BY confirmed"):
            date = datetime.fromtimestamp(row[3], tz=timezone.utc).isoformat()
            writer.writerow([*(spreadsheet_safe(v) for v in row[:3]), date])
