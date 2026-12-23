from datetime import date
from pathlib import Path

from openpyxl import Workbook, load_workbook


HEADERS = [
    "Date Applied",
    "Company",
    "Job Title",
    "Status",
    "Source",
    "Follow-up Date",
    "Notes",
]

VALID_STATUSES = [
    "Applied",
    "Interviewing",
    "Offer",
    "Rejected",
    "Withdrawn",
]


class JobTracker:
    """
    Manages a local Excel file that tracks data analyst job applications.

    Creates the file with headers if it doesn't exist yet.
    Every write re-saves the workbook, so it's always safe to
    open the file in Excel between JARVIS sessions.
    """

    def __init__(self, file_path=None):

        if file_path is None:

            base_dir = Path(__file__).resolve().parent.parent

            file_path = (
                base_dir
                / "data"
                / "job_tracker.xlsx"
            )

        self.file_path = Path(file_path)
        self.file_path.parent.mkdir(parents=True, exist_ok=True)

        if not self.file_path.exists():
            self._create_new_workbook()

    # ---------------------------------------------------------
    # SETUP
    # ---------------------------------------------------------

    def _create_new_workbook(self):
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Applications"

        sheet.append(HEADERS)

        for col_index, header in enumerate(HEADERS, start=1):
            cell = sheet.cell(row=1, column=col_index)
            cell.font = cell.font.copy(bold=True)

        # Reasonable default column widths
        widths = [14, 22, 28, 14, 14, 16, 40]
        for col_index, width in enumerate(widths, start=1):
            sheet.column_dimensions[sheet.cell(row=1, column=col_index).column_letter].width = width

        workbook.save(self.file_path)

    # ---------------------------------------------------------
    # ADD APPLICATION
    # ---------------------------------------------------------

    def add_application(
        self,
        company: str,
        job_title: str,
        status: str = "Applied",
        source: str = "LinkedIn",
        follow_up_date: str = "",
        notes: str = "",
    ) -> str:

        if status not in VALID_STATUSES:
            status = "Applied"

        workbook = load_workbook(self.file_path)
        sheet = workbook["Applications"]

        sheet.append([
            date.today().isoformat(),
            company,
            job_title,
            status,
            source,
            follow_up_date,
            notes,
        ])

        workbook.save(self.file_path)

        return f"Logged application: {job_title} at {company} ({status})"

    # ---------------------------------------------------------
    # UPDATE STATUS (finds most recent matching row for a company)
    # ---------------------------------------------------------

    def update_status(self, company: str, new_status: str) -> str:

        if new_status not in VALID_STATUSES:
            return f"'{new_status}' is not a recognized status."

        workbook = load_workbook(self.file_path)
        sheet = workbook["Applications"]

        matched_row = None

        for row in range(sheet.max_row, 1, -1):
            company_cell = sheet.cell(row=row, column=2).value
            if company_cell and company_cell.strip().lower() == company.strip().lower():
                matched_row = row
                break

        if matched_row is None:
            return f"No application found for '{company}'."

        sheet.cell(row=matched_row, column=4, value=new_status)
        workbook.save(self.file_path)

        job_title = sheet.cell(row=matched_row, column=3).value
        return f"Updated {job_title} at {company} to '{new_status}'"

    # ---------------------------------------------------------
    # LIST / SUMMARY
    # ---------------------------------------------------------

    def get_summary(self) -> str:

        workbook = load_workbook(self.file_path)
        sheet = workbook["Applications"]

        total = sheet.max_row - 1

        if total <= 0:
            return "No applications logged yet."

        counts = {status: 0 for status in VALID_STATUSES}

        for row in range(2, sheet.max_row + 1):
            status = sheet.cell(row=row, column=4).value
            if status in counts:
                counts[status] += 1

        summary_parts = [f"{total} total applications."]
        for status, count in counts.items():
            if count:
                summary_parts.append(f"{count} {status}")

        return " ".join(summary_parts)

    def list_recent(self, limit: int = 5) -> list:

        workbook = load_workbook(self.file_path)
        sheet = workbook["Applications"]

        rows = []
        for row in range(sheet.max_row, 1, -1):
            values = [sheet.cell(row=row, column=col).value for col in range(1, len(HEADERS) + 1)]
            rows.append(dict(zip(HEADERS, values)))
            if len(rows) >= limit:
                break

        return rows