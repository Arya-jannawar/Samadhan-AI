"""Local fictional-lab SLA monitor, run by a trusted operator for one staff scope."""

import argparse
from time import sleep
from uuid import UUID, uuid4

from catalog_sla import CatalogSla
from officer_lab import lab_path

from app.core.errors import DomainError
from app.db.session import SessionLocal


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--actor", required=True, type=UUID, help="Existing authorized staff ID")
    parser.add_argument("--department", required=True, type=UUID, help="Department to monitor")
    parser.add_argument("--interval", type=int, help="Seconds between sweeps. Default: one sweep.")
    args = parser.parse_args()
    if args.interval is not None and args.interval < 60:
        parser.error("--interval must be at least 60 seconds")
    lab_path()
    service = CatalogSla(SessionLocal)
    try:
        while True:
            correlation, cursor, refreshed = uuid4(), None, 0
            while True:
                report, cursor = service.monitor_page(
                    str(args.actor), str(args.department), correlation, after=cursor
                )
                refreshed += len(report.items)
                if cursor is None:
                    break
            print(f"Refreshed {refreshed} visible active cases. Run {correlation}.", flush=True)
            if args.interval is None:
                return
            sleep(args.interval)
    except KeyboardInterrupt:
        return
    except DomainError as exc:
        parser.exit(1, f"SLA sweep stopped ({exc.code}).\n")


if __name__ == "__main__":
    main()
