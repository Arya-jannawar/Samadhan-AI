"""Import only the three fingerprint-approved sources into the marked local lab."""

import sys
from pathlib import Path

from officer_lab import lab_path

from app.db.session import SessionLocal
from app.services.dataset_importer import OfficialDatasetImporter

if __name__ == "__main__":
    lab_path()
    directory = Path(sys.argv[1])
    files = {
        "department_directory": directory / "department_directory (2).csv",
        "grievance_category_master": directory / "grievance_category_master.csv",
        "mock_grievance_history": directory / "mock_grievance_history (3).csv",
    }
    with SessionLocal() as db:
        report, results = OfficialDatasetImporter(db, files).import_hackfusion(
            review_dataset="official_historical"
        )
    if not results or report.outcome == "blocked":
        raise SystemExit("Organizer batch failed strict validation")
    print(report.outcome, report.counts)
    for finding in report.findings:
        print(finding.dataset, finding.code, finding.occurrences)
