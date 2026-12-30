"""Import HackFusion CSVs from data/official into the marked officer lab."""

from pathlib import Path

from officer_lab import lab_path
from sqlalchemy import func, select

from app.db.session import SessionLocal
from app.models import Category
from app.services.dataset_importer import OfficialDatasetImporter

ROOT = Path(__file__).resolve().parents[3] / "data" / "official"


def import_if_empty() -> None:
    lab_path()
    official = ROOT
    paths = {
        "department_directory": official / "department_directory.csv",
        "grievance_category_master": official / "grievance_category_master.csv",
        "mock_grievance_history": official / "mock_grievance_history.csv",
    }
    for path in paths.values():
        if not path.is_file():
            raise FileNotFoundError(f"Missing dataset file: {path}")
    with SessionLocal() as db:
        categories = db.scalar(select(func.count()).select_from(Category))
        if categories and int(categories) >= 30:
            print("datasets already imported;", int(categories), "categories")
            return
        report, results = OfficialDatasetImporter(db, paths).import_all()
        if not results:
            raise RuntimeError(f"import failed: {report.outcome}")
        print("imported datasets", report.outcome, getattr(report, "counts", results))


if __name__ == "__main__":
    import_if_empty()