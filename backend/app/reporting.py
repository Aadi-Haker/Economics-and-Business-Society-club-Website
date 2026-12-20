import csv
import io
from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from io import BytesIO
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle
from sqlalchemy import select
from sqlalchemy.orm import Session

from .member_ordering import member_ordering
from .models import ContactMessage, Event, EventRegistration, Member, MembershipApplication


def _date_range_filters(date_column, from_date: date | None, to_date: date | None):
    filters = []
    if from_date:
        filters.append(date_column >= datetime.combine(from_date, time.min, tzinfo=timezone.utc))
    if to_date:
        end_date = to_date + timedelta(days=1)
        filters.append(date_column < datetime.combine(end_date, time.min, tzinfo=timezone.utc))
    return filters


def _date_values(db: Session, date_column, from_date: date | None, to_date: date | None):
    filters = _date_range_filters(date_column, from_date, to_date)
    query = select(date_column).where(*filters) if filters else select(date_column)
    return db.scalars(query).all()


def build_report(
    db: Session,
    report_type: str,
    *,
    public_directory: bool = False,
    from_date: date | None = None,
    to_date: date | None = None,
) -> tuple[str, list[str], list[list[object]]]:
    if report_type == "members":
        query = select(Member).where(*_date_range_filters(Member.created_at, from_date, to_date)).order_by(*member_ordering(include_year=True))
        if public_directory:
            query = query.where(Member.is_active.is_(True), Member.deleted_at.is_(None))
        records = db.scalars(query).all()
        if public_directory:
            return "Member directory report", ["Name", "Position", "Program", "Semester", "Active"], [
                [item.full_name, item.position, item.academic_program or "", item.semester or "", item.is_active]
                for item in records
            ]
        return "Member report", ["Name", "Position", "Program", "Semester", "Email", "Phone", "Active", "Created"], [
            [item.full_name, item.position, item.academic_program or "", item.semester or "", item.email or "", item.phone or "", item.is_active, item.created_at.isoformat()]
            for item in records
        ]

    if report_type == "applications":
        query = select(MembershipApplication).where(
            *_date_range_filters(MembershipApplication.created_at, from_date, to_date)
        ).order_by(MembershipApplication.created_at.desc())
        records = db.scalars(query).all()
        return "Membership applications report", ["Application ID", "Name", "Email", "Phone", "Program", "Semester", "Interest", "Status", "Submitted"], [
            [item.application_id, item.full_name, item.email, item.phone or "", item.academic_program or "", item.semester or "", item.interest or "", item.status, item.created_at.isoformat()]
            for item in records
        ]

    if report_type == "events":
        query = select(Event).where(*_date_range_filters(Event.starts_at, from_date, to_date)).order_by(Event.starts_at.desc())
        records = db.scalars(query).all()
        return "Event report", ["Event", "Starts", "Ends", "Location", "Capacity", "Registration open", "Status"], [
            [item.title, item.starts_at.isoformat(), item.ends_at.isoformat() if item.ends_at else "", item.location, item.capacity if item.capacity is not None else "", item.registration_open, item.status]
            for item in records
        ]

    if report_type == "registrations":
        records = db.execute(
            select(EventRegistration, Event.title)
            .join(Event, Event.id == EventRegistration.event_id)
            .where(*_date_range_filters(EventRegistration.created_at, from_date, to_date))
            .order_by(EventRegistration.created_at.desc())
        ).all()
        return "Event registrations report", ["Reference", "Event", "Name", "Email", "Phone", "Status", "Registered"], [
            [registration.reference_id, event_title, registration.full_name, registration.email, registration.phone or "", registration.status, registration.created_at.isoformat()]
            for registration, event_title in records
        ]

    if report_type == "messages":
        query = select(ContactMessage).where(
            *_date_range_filters(ContactMessage.created_at, from_date, to_date)
        ).order_by(ContactMessage.created_at.desc())
        records = db.scalars(query).all()
        return "Contact messages report", ["Reference", "Name", "Email", "Subject", "Status", "Received"], [
            [item.reference_id, item.full_name, item.email, item.subject, item.status, item.created_at.isoformat()]
            for item in records
        ]

    if report_type in {"monthly_summary", "yearly_summary"}:
        dated_records = {
            "Applications": _date_values(db, MembershipApplication.created_at, from_date, to_date),
            "Members": _date_values(db, Member.created_at, from_date, to_date),
            "Events": _date_values(db, Event.starts_at, from_date, to_date),
            "Registrations": _date_values(db, EventRegistration.created_at, from_date, to_date),
            "Contact messages": _date_values(db, ContactMessage.created_at, from_date, to_date),
        }
        counts: Counter[tuple[str, str]] = Counter()
        for entity, dates in dated_records.items():
            for value in dates:
                period = value.strftime("%Y-%m" if report_type == "monthly_summary" else "%Y")
                counts[(period, entity)] += 1
        title = "Monthly activity summary" if report_type == "monthly_summary" else "Yearly activity summary"
        rows = [[period, entity, count] for (period, entity), count in sorted(counts.items())]
        return title, ["Period", "Record type", "Count"], rows

    raise ValueError("Unsupported report type")


def render_csv(headers: list[str], rows: list[list[object]]) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\r\n")
    writer.writerow(headers)
    for row in rows:
        safe_row = [
            f"'{value}" if isinstance(value, str) and value.lstrip(" \t\r\n").startswith(("=", "+", "-", "@")) else value
            for value in row
        ]
        writer.writerow(safe_row)
    return output.getvalue().encode("utf-8-sig")


def render_xlsx(title: str, headers: list[str], rows: list[list[object]]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = title[:31]
    sheet.freeze_panes = "A2"
    sheet.append(headers)
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="0B1F4D")
        cell.alignment = Alignment(wrap_text=True)
        cell.data_type = "s"
    for row in rows:
        sheet.append(row)
        for cell in sheet[sheet.max_row]:
            if isinstance(cell.value, str):
                cell.data_type = "s"
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    sheet.auto_filter.ref = sheet.dimensions
    for column in sheet.columns:
        width = min(max(max((len(str(cell.value or "")) for cell in column), default=10) + 2, 12), 45)
        sheet.column_dimensions[column[0].column_letter].width = width
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def render_pdf(title: str, headers: list[str], rows: list[list[object]]) -> bytes:
    output = BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=landscape(A4),
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
        title=title,
    )
    styles = getSampleStyleSheet()
    heading = ParagraphStyle("ReportHeading", parent=styles["Title"], textColor=colors.HexColor("#0b1f4d"), alignment=TA_CENTER)
    cell_style = ParagraphStyle("ReportCell", parent=styles["BodyText"], fontName="Helvetica", fontSize=7, leading=9, wordWrap="CJK")
    table_data = [[Paragraph(f"<b>{escape(str(value))}</b>", cell_style) for value in headers]]
    for row in rows:
        table_data.append([Paragraph(escape(str(value if value is not None else "")), cell_style) for value in row])
    column_width = document.width / max(len(headers), 1)
    table = LongTable(table_data, colWidths=[column_width] * len(headers), repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0b1f4d")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f6fa")]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    document.build([Paragraph(escape(title), heading), Spacer(1, 6 * mm), table])
    return output.getvalue()