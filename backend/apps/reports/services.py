import csv
import io
import os
from django.conf import settings
from openpyxl import Workbook
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from apps.attendance.models import EventAttendance, SessionAttendance
from apps.core.timezone_utils import format_ist, now_utc
from apps.events.models import Event, NotificationOutbox
from apps.registrations.models import Registration, WaitlistEntry
from apps.reports.models import GeneratedReport
from apps.tickets.models import Ticket
from apps.volunteers.models import VolunteerProfile, VolunteerShift


def _fetch_report_rows(report: GeneratedReport) -> tuple[list[str], list[list[str]]]:
    ev_id = report.event_id
    rt = report.report_type

    if rt == GeneratedReport.TYPE_REGISTRATIONS:
        qs = Registration.objects.filter(organisation=report.organisation).select_related("participant", "event")
        if ev_id:
            qs = qs.filter(event_id=ev_id)
        return (
            ["Reg Code", "Participant", "Event", "Status", "Source", "Created (IST)"],
            [[r.registration_code, r.participant.full_name, r.event.title, r.status, r.source, format_ist(r.created_at)] for r in qs[:2000]],
        )

    if rt == GeneratedReport.TYPE_ATTENDANCE:
        qs = EventAttendance.objects.filter(event__organisation=report.organisation).select_related("participant", "event")
        if ev_id:
            qs = qs.filter(event_id=ev_id)
        return (
            ["Attendance Code", "Participant", "Event", "Method", "Status", "Checked In (IST)"],
            [[a.attendance_code, a.participant.full_name, a.event.title, a.check_in_method, a.status, format_ist(a.checked_in_at)] for a in qs[:2000]],
        )

    if rt == GeneratedReport.TYPE_SESSION_ATTENDANCE:
        qs = SessionAttendance.objects.filter(event__organisation=report.organisation).select_related("participant", "session", "event")
        if ev_id:
            qs = qs.filter(event_id=ev_id)
        return (
            ["Participant", "Event", "Session", "Method", "Check-In (IST)"],
            [[s.participant.full_name, s.event.title, s.session.title, s.verification_method, format_ist(s.session_check_in)] for s in qs[:2000]],
        )

    if rt == GeneratedReport.TYPE_VOLUNTEERS:
        qs = VolunteerProfile.objects.filter(organisation=report.organisation).select_related("user")
        return (
            ["Public ID", "Name", "Availability", "Location", "Active"],
            [[v.user.public_id, v.user.full_name, v.availability, v.preferred_location, str(v.is_active)] for v in qs[:2000]],
        )

    if rt == GeneratedReport.TYPE_SHIFTS:
        qs = VolunteerShift.objects.filter(event__organisation=report.organisation).select_related("event", "volunteer__user")
        if ev_id:
            qs = qs.filter(event_id=ev_id)
        return (
            ["Shift Code", "Title", "Event", "Volunteer", "Status", "Attendance"],
            [[s.shift_code, s.title, s.event.title, s.volunteer.user.full_name, s.status, s.attendance_status] for s in qs[:2000]],
        )

    if rt == GeneratedReport.TYPE_WAITLIST:
        qs = WaitlistEntry.objects.filter(event__organisation=report.organisation).select_related("event", "participant")
        if ev_id:
            qs = qs.filter(event_id=ev_id)
        return (
            ["Position", "Participant", "Event", "Status", "Offer Expires (IST)"],
            [[str(w.position), w.participant.full_name, w.event.title, w.status, format_ist(w.offer_expires_at)] for w in qs[:2000]],
        )

    if rt == GeneratedReport.TYPE_TICKETS:
        qs = Ticket.objects.filter(organisation=report.organisation).select_related("event", "participant")
        if ev_id:
            qs = qs.filter(event_id=ev_id)
        return (
            ["Ticket Code", "Participant", "Event", "Type", "Version", "Status"],
            [[t.ticket_code, t.participant.full_name, t.event.title, t.ticket_type, str(t.version), t.status] for t in qs[:2000]],
        )

    if rt == GeneratedReport.TYPE_NOTIFICATIONS:
        qs = NotificationOutbox.objects.select_related("recipient", "event")
        if ev_id:
            qs = qs.filter(event_id=ev_id)
        return (
            ["Type", "Channel", "Recipient", "Status", "Created (IST)"],
            [[n.notification_type, n.channel, n.recipient.email, n.delivery_status, format_ist(n.created_at)] for n in qs[:2000]],
        )

    # Default: event_summary / event_performance
    qs = Event.objects.filter(organisation=report.organisation)
    if ev_id:
        qs = qs.filter(id=ev_id)
    return (
        ["Event Code", "Title", "Format", "Status", "Capacity", "Start (IST)"],
        [[e.event_code, e.title, e.event_format, e.status, str(e.max_capacity), format_ist(e.start_datetime)] for e in qs[:2000]],
    )


def build_report_file(report: GeneratedReport) -> GeneratedReport:
    try:
        headers, rows = _fetch_report_rows(report)
        reports_dir = os.path.join(settings.MEDIA_ROOT, "reports")
        os.makedirs(reports_dir, exist_ok=True)
        ext = report.export_format
        file_path = os.path.join(reports_dir, f"{report.report_code}.{ext}")

        if ext == GeneratedReport.FMT_CSV:
            with open(file_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow([f"EventSync Report: {report.get_report_type_display()}", f"Generated: {format_ist(now_utc())}", f"Total: {len(rows)}"])
                writer.writerow(headers)
                writer.writerows(rows)
        elif ext == GeneratedReport.FMT_XLSX:
            wb = Workbook()
            ws = wb.active
            ws.title = "Report"
            ws.append([f"EventSync Report: {report.get_report_type_display()}", f"Generated: {format_ist(now_utc())}", f"Total: {len(rows)}"])
            ws.append(headers)
            for r in rows:
                ws.append(r)
            wb.save(file_path)
        else:
            c = canvas.Canvas(file_path, pagesize=A4)
            width, height = A4
            c.setFont("Helvetica-Bold", 14)
            c.drawString(18 * mm, height - 20 * mm, f"EventSync Report: {report.get_report_type_display()}")
            c.setFont("Helvetica", 9)
            c.drawString(18 * mm, height - 27 * mm, f"Code: {report.report_code} | Generated: {format_ist(now_utc())} | Total Records: {len(rows)}")
            y = height - 38 * mm
            c.setFont("Helvetica-Bold", 8)
            c.drawString(18 * mm, y, " | ".join(headers))
            y -= 6 * mm
            c.setFont("Helvetica", 8)
            for row in rows[:45]:
                if y < 20 * mm:
                    c.showPage()
                    y = height - 20 * mm
                c.drawString(18 * mm, y, " | ".join(row)[:110])
                y -= 5 * mm
            c.showPage()
            c.save()

        report.total_records = len(rows)
        report.file_path = file_path
        report.status = GeneratedReport.STATUS_COMPLETED
        report.save(update_fields=["total_records", "file_path", "status", "updated_at"])
    except Exception as exc:
        report.status = GeneratedReport.STATUS_FAILED
        report.error_message = str(exc)
        report.save(update_fields=["status", "error_message", "updated_at"])
    return report
