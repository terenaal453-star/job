from pathlib import Path
from django.conf import settings
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .models import Application, ApplicationLog


HEADER_FILL = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
HEADER_FONT = Font(color="FFFFFF", bold=True, size=10)
SUBHEADER_FILL = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")
STATUS_COLORS = {
    "submitted": "DCFCE7",
    "interview_scheduled": "DBEAFE",
    "offer_received": "BBF7D0",
    "waiting_for_info": "FEF3C7",
    "application_failed": "FEE2E2",
    "submission_uncertain": "FFEDD5",
    "rejected": "FECACA",
}


def _style_header(ws, headers: list[str]):
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
    ws.row_dimensions[1].height = 24
    ws.freeze_panes = "A2"


def _autofit_columns(ws, max_width: int = 44):
    for col_idx in range(1, ws.max_column + 1):
        col_letter = get_column_letter(col_idx)
        best = 12
        for row in ws.iter_rows(min_col=col_idx, max_col=col_idx, values_only=True):
            val = str(row[0]) if row[0] is not None else ""
            best = max(best, min(len(val) + 3, max_width))
        ws.column_dimensions[col_letter].width = best


def get_user_workbook_path(user) -> Path:
    export_dir = Path(settings.EXPORT_ROOT) / str(user.id)
    export_dir.mkdir(parents=True, exist_ok=True)
    return export_dir / "jobpilot_application_tracker.xlsx"


def generate_application_workbook(user) -> Path:
    """
    Generate or refresh the 5-sheet Excel tracker workbook for the user:
    1. Applications
    2. Dashboard
    3. Activity Log
    4. Failed Applications
    5. Interview Tracker
    """
    apps_qs = list(
        Application.objects.filter(user=user)
        .select_related("job", "job__company", "resume", "resume_version")
        .order_by("-updated_at")
    )
    wb = Workbook()

    # 1. Applications
    ws_apps = wb.active
    ws_apps.title = "Applications"
    _style_header(
        ws_apps,
        [
            "Company",
            "Position",
            "Location",
            "Salary",
            "Job URL",
            "Source",
            "ATS",
            "Match Score (%)",
            "Resume Used",
            "Date Discovered",
            "Application Start Date",
            "Application Completion Date",
            "Status",
            "Confirmation Reference",
            "Errors / Pause Reason",
        ],
    )
    for app in apps_qs:
        resume_used = (
            app.resume_version.version_name
            if app.resume_version
            else (app.resume.title if app.resume else "N/A")
        )
        ws_apps.append([
            app.job.company.name,
            app.job.title,
            app.job.location or "Unspecified",
            app.job.salary_text or "Not disclosed",
            app.job.apply_url,
            app.job.source_code,
            app.job.ats_platform,
            round(float(app.match_score or 0.0), 1),
            resume_used,
            app.job.discovered_at.strftime("%Y-%m-%d %H:%M") if app.job.discovered_at else "",
            app.started_at.strftime("%Y-%m-%d %H:%M") if app.started_at else "",
            app.completed_at.strftime("%Y-%m-%d %H:%M") if app.completed_at else "",
            app.status,
            app.confirmation_reference,
            app.error_message or app.pause_reason,
        ])
        row_idx = ws_apps.max_row
        fill_hex = STATUS_COLORS.get(app.status)
        if fill_hex:
            ws_apps.cell(row=row_idx, column=13).fill = PatternFill(
                start_color=fill_hex, end_color=fill_hex, fill_type="solid"
            )
    _autofit_columns(ws_apps)

    # 2. Dashboard
    ws_dash = wb.create_sheet("Dashboard")
    _style_header(ws_dash, ["Metric", "Value", "Notes"])
    total = len(apps_qs)
    status_counts: dict[str, int] = {}
    for a in apps_qs:
        status_counts[a.status] = status_counts.get(a.status, 0) + 1

    from apps.jobs.models import Job, SavedJob
    from apps.matching.models import JobMatch

    metrics = [
        ("Workbook Updated At", timezone.now().strftime("%Y-%m-%d %H:%M:%S UTC"), "Auto-maintained by JobPilot"),
        ("Jobs Discovered", Job.objects.filter(is_active=True).count(), "Active records in database"),
        ("Relevant Matches (>=65%)", JobMatch.objects.filter(user=user, overall_score__gte=65.0).count(), "Weighted match score"),
        ("Shortlisted Jobs", SavedJob.objects.filter(user=user, state="shortlisted").count(), ""),
        ("Total Applications Tracked", total, ""),
        ("Applications Submitted", status_counts.get("submitted", 0), "Verified submission evidence"),
        ("Waiting for Information", status_counts.get("waiting_for_info", 0), "Paused awaiting candidate answer"),
        ("Submission Uncertain", status_counts.get("submission_uncertain", 0), "Needs manual check"),
        ("Failed Applications", status_counts.get("application_failed", 0), "See Failed Applications sheet"),
        ("Interviews Scheduled", status_counts.get("interview_scheduled", 0), "See Interview Tracker sheet"),
        ("Offers Received", status_counts.get("offer_received", 0), ""),
        ("Rejected", status_counts.get("rejected", 0), ""),
    ]
    for label, value, notes in metrics:
        ws_dash.append([label, value, notes])
    _autofit_columns(ws_dash)

    # 3. Activity Log
    ws_logs = wb.create_sheet("Activity Log")
    _style_header(ws_logs, ["Timestamp", "Company", "Position", "Step", "Level", "Message"])
    logs_qs = (
        ApplicationLog.objects.filter(application__user=user)
        .select_related("application", "application__job", "application__job__company")
        .order_by("-created_at")[:500]
    )
    for log in logs_qs:
        ws_logs.append([
            log.created_at.strftime("%Y-%m-%d %H:%M:%S"),
            log.application.job.company.name,
            log.application.job.title,
            log.step,
            log.level.upper(),
            log.message,
        ])
    _autofit_columns(ws_logs, max_width=64)

    # 4. Failed Applications
    ws_failed = wb.create_sheet("Failed Applications")
    _style_header(
        ws_failed,
        ["Company", "Position", "Job URL", "Status", "Adapter Used", "Error / Pause Reason", "Last Updated"],
    )
    for app in apps_qs:
        if app.status in {"application_failed", "submission_uncertain"} or app.error_message:
            ws_failed.append([
                app.job.company.name,
                app.job.title,
                app.job.apply_url,
                app.status,
                app.adapter_used,
                app.error_message or app.pause_reason,
                app.updated_at.strftime("%Y-%m-%d %H:%M"),
            ])
    _autofit_columns(ws_failed, max_width=56)

    # 5. Interview Tracker
    ws_int = wb.create_sheet("Interview Tracker")
    _style_header(
        ws_int,
        ["Company", "Position", "Status", "Interview Date", "Match Score (%)", "Interview Notes", "Job URL"],
    )
    for app in apps_qs:
        if app.status in {"assessment_received", "interview_scheduled", "offer_received"} or app.interview_date:
            ws_int.append([
                app.job.company.name,
                app.job.title,
                app.status,
                app.interview_date.strftime("%Y-%m-%d %H:%M") if app.interview_date else "",
                round(float(app.match_score or 0.0), 1),
                app.interview_notes or app.notes,
                app.job.apply_url,
            ])
    _autofit_columns(ws_int, max_width=56)

    out_path = get_user_workbook_path(user)
    wb.save(str(out_path))
    return out_path
