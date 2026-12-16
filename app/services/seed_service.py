from datetime import date, time, timedelta
from app.extensions import db
from app.models.attendance import AttendanceRecord
from app.models.audit import AuditLog
from app.models.event import Event
from app.models.notification import Notification
from app.models.registration import Registration
from app.models.session import WorkshopSession
from app.models.setting import SystemSetting
from app.models.token import CheckInToken
from app.models.user import Role, User, utcnow


def ensure_roles_and_settings() -> None:
    roles_data = [
        (Role.ORGANIZER, "Full event, session, attendance, report, and audit management."),
        (Role.VOLUNTEER, "Assigned session check-in and token validation."),
        (Role.PARTICIPANT, "Browse events, register for sessions, and view personal tokens/attendance."),
    ]
    for name, desc in roles_data:
        if not Role.query.filter_by(name=name).first():
            db.session.add(Role(name=name, description=desc))

    defaults = [
        ("app_name", "EventSync", "Application display name"),
        ("timezone", "Asia/Kolkata", "Display timezone for events and check-ins"),
        ("default_session_capacity", "40", "Default maximum capacity for new sessions"),
        ("allow_public_registration", "true", "Allow participants to register publicly"),
        ("enforce_checkin_window", "false", "Restrict check-ins strictly to session open/close timestamps"),
    ]
    for key, val, desc in defaults:
        if not SystemSetting.query.filter_by(key=key).first():
            db.session.add(SystemSetting(key=key, value=val, description=desc))

    db.session.commit()


def seed_demo_data() -> dict:
    """Idempotent seed function for local development and demonstration."""
    ensure_roles_and_settings()

    if User.query.filter_by(email="organizer1@eventsync.local").first():
        return {"seeded": False, "message": "Demonstration data already exists."}

    org_role = Role.query.filter_by(name=Role.ORGANIZER).first()
    vol_role = Role.query.filter_by(name=Role.VOLUNTEER).first()
    part_role = Role.query.filter_by(name=Role.PARTICIPANT).first()

    organizers = []
    for i, (name, email) in enumerate([
        ("Aarav Mehta", "organizer1@eventsync.local"),
        ("Priya Nair", "organizer2@eventsync.local"),
        ("Rohan Kulkarni", "organizer3@eventsync.local"),
    ], start=1):
        u = User(
            public_id=f"ORG-10{i}",
            full_name=name,
            email=email,
            phone=f"+91-90000-0100{i}",
            role_id=org_role.id,
            avatar_color="#E53935",
            is_demo=True,
        )
        u.set_password("Organizer@123")
        db.session.add(u)
        organizers.append(u)

    volunteers = []
    for i, (name, email) in enumerate([
        ("Karan Verma", "volunteer1@eventsync.local"),
        ("Sneha Iyer", "volunteer2@eventsync.local"),
        ("Vikram Joshi", "volunteer3@eventsync.local"),
    ], start=1):
        u = User(
            public_id=f"VOL-20{i}",
            full_name=name,
            email=email,
            phone=f"+91-90000-0200{i}",
            role_id=vol_role.id,
            avatar_color="#FF7A18",
            is_demo=True,
        )
        u.set_password("Volunteer@123")
        db.session.add(u)
        volunteers.append(u)

    participant_names = [
        "Ananya Sharma", "Dev Patel", "Meera Krishnan", "Kabir Malhotra", "Ishita Roy",
        "Siddharth Rao", "Neha Gupta", "Aditya Singh", "Tanvi Deshmukh", "Arjun Menon",
        "Pooja Bansal", "Nikhil Kapoor", "Riya Chatterjee", "Harsh Vardhan", "Zoya Khan",
    ]
    participants = []
    for i, name in enumerate(participant_names, start=1):
        u = User(
            public_id=f"PRT-{3000 + i}",
            full_name=name,
            email=f"participant{i}@eventsync.local",
            phone=f"+91-90000-{30000 + i}",
            role_id=part_role.id,
            avatar_color="#22C55E",
            is_demo=True,
        )
        u.set_password("Participant@123")
        db.session.add(u)
        participants.append(u)

    db.session.flush()

    today = date.today()
    events_spec = [
        (
            "Digital Skills Workshop",
            "Hands-on training covering modern productivity tools, cloud collaboration, and data literacy for students and community members.",
            "Technology",
            "Innovation Hall A",
            "Bengaluru Campus",
            today + timedelta(days=2),
            today + timedelta(days=2),
            120,
            Event.STATUS_REG_OPEN,
            organizers[0].id,
        ),
        (
            "Community Cleanup Workshop",
            "Coordinated neighborhood sustainability briefing, waste segregation training, and local park restoration drive.",
            "Community",
            "Civic Center Grounds",
            "Indiranagar Sector 2",
            today + timedelta(days=5),
            today + timedelta(days=5),
            100,
            Event.STATUS_REG_OPEN,
            organizers[0].id,
        ),
        (
            "Technology Innovation Workshop",
            "Interactive prototyping lab on AI workflows, rapid web engineering, and product architecture.",
            "Engineering",
            "Tech Auditorium",
            "Main Block",
            today + timedelta(days=8),
            today + timedelta(days=9),
            90,
            Event.STATUS_REG_OPEN,
            organizers[1].id,
        ),
        (
            "Career Readiness Bootcamp",
            "Resume clinics, mock technical interviews, and portfolio reviews led by industry mentors.",
            "Career",
            "Seminar Complex B",
            "Academic Wing",
            today + timedelta(days=12),
            today + timedelta(days=12),
            80,
            Event.STATUS_PUBLISHED,
            organizers[1].id,
        ),
        (
            "Tree Plantation Drive",
            "Ecological awareness orientation followed by sapling allocation and zone-wise plantation check-in.",
            "Sustainability",
            "Greenbelt Park",
            "East Zone",
            today + timedelta(days=15),
            today + timedelta(days=15),
            150,
            Event.STATUS_REG_OPEN,
            organizers[2].id,
        ),
        (
            "Food Distribution Workshop",
            "Logistics coordination, hygiene standards briefing, and community meal distribution shift management.",
            "Social Impact",
            "Community Hub",
            "Central Square",
            today - timedelta(days=1),
            today + timedelta(days=1),
            80,
            Event.STATUS_REG_OPEN,
            organizers[2].id,
        ),
    ]

    events = []
    for idx, (title, desc, cat, venue, loc, sdate, edate, cap, status, org_id) in enumerate(events_spec, start=1):
        ev = Event(
            event_code=f"EVT-{1000 + idx}",
            title=title,
            description=desc,
            category=cat,
            venue=venue,
            location=loc,
            start_date=sdate,
            end_date=edate,
            reg_open_date=today - timedelta(days=10),
            reg_close_date=edate,
            capacity=cap,
            status=status,
            organizer_id=org_id,
            is_demo=True,
        )
        db.session.add(ev)
        events.append(ev)

    db.session.flush()

    sessions = []
    session_specs = [
        (events[0], "Cloud & Productivity Essentials", "Morning track on collaborative docs & workflows.", events[0].start_date, time(9, 30), time(11, 30), "Hall A - Room 101", 40, WorkshopSession.STATUS_CHECKIN_OPEN, volunteers[0].id),
        (events[0], "Data Literacy & Spreadsheets Lab", "Afternoon practical analytics session.", events[0].start_date, time(13, 30), time(15, 30), "Hall A - Room 102", 40, WorkshopSession.STATUS_SCHEDULED, volunteers[1].id),
        (events[1], "Waste Segregation Briefing", "Safety and sorting orientation for volunteers.", events[1].start_date, time(8, 30), time(10, 0), "Civic Plaza Tent 1", 50, WorkshopSession.STATUS_CHECKIN_OPEN, volunteers[0].id),
        (events[1], "Zone B Park Restoration", "Field cleanup and recycling collection.", events[1].start_date, time(10, 30), time(13, 0), "Civic Park Zone B", 50, WorkshopSession.STATUS_SCHEDULED, volunteers[2].id),
        (events[2], "AI Workflow Prototyping", "Building reliable agentic and API-driven tools.", events[2].start_date, time(10, 0), time(12, 30), "Tech Auditorium", 45, WorkshopSession.STATUS_CHECKIN_OPEN, volunteers[1].id),
        (events[2], "Full-Stack Architecture Clinic", "Database concurrency and clean API design.", events[2].end_date, time(14, 0), time(16, 30), "Lab 304", 45, WorkshopSession.STATUS_SCHEDULED, volunteers[2].id),
        (events[3], "Technical Resume Workshop", "ATS-ready resume structuring and project storytelling.", events[3].start_date, time(9, 30), time(11, 30), "Seminar Hall B1", 40, WorkshopSession.STATUS_SCHEDULED, volunteers[0].id),
        (events[3], "Mock Interview Rounds", "1-on-1 structured technical & behavioral feedback.", events[3].start_date, time(13, 0), time(16, 0), "Seminar Hall B2", 40, WorkshopSession.STATUS_SCHEDULED, volunteers[1].id),
        (events[4], "Native Sapling Orientation", "Soil preparation and watering schedule guide.", events[4].start_date, time(7, 30), time(9, 0), "Greenbelt Gate 1", 60, WorkshopSession.STATUS_SCHEDULED, volunteers[2].id),
        (events[4], "East Zone Plantation Shift", "Guided planting across marked grid sectors.", events[4].start_date, time(9, 30), time(12, 0), "Greenbelt East", 60, WorkshopSession.STATUS_SCHEDULED, volunteers[0].id),
        (events[5], "Food Safety & Packing Shift", "Hygiene check and meal kit assembly.", today, time(9, 0), time(11, 30), "Community Hub Kitchen", 35, WorkshopSession.STATUS_IN_PROGRESS, volunteers[0].id),
        (events[5], "Community Distribution Dispatch", "Coordinated distribution at Central Square.", today, time(12, 0), time(15, 0), "Central Square Bay", 35, WorkshopSession.STATUS_CHECKIN_OPEN, volunteers[1].id),
    ]

    for idx, (ev, title, desc, sdate, stime, etime, venue, cap, status, vol_id) in enumerate(session_specs, start=1):
        ses = WorkshopSession(
            session_code=f"SES-{2000 + idx}",
            event_id=ev.id,
            title=title,
            description=desc,
            session_date=sdate,
            start_time=stime,
            end_time=etime,
            venue=venue,
            max_capacity=cap,
            registration_open=True,
            status=status,
            assigned_volunteer_id=vol_id,
            is_demo=True,
        )
        db.session.add(ses)
        sessions.append(ses)

    db.session.flush()

    # Create 36 realistic registrations across sessions
    now = utcnow()
    registrations = []
    reg_counter = 1
    for p_idx, participant in enumerate(participants):
        # Each participant registers for 2-3 sessions
        target_sessions = [
            sessions[p_idx % len(sessions)],
            sessions[(p_idx + 3) % len(sessions)],
            sessions[(p_idx + 6) % len(sessions)],
        ]
        # Avoid duplicates in target_sessions
        seen_s = set()
        for s_idx, ses in enumerate(target_sessions):
            if ses.id in seen_s:
                continue
            seen_s.add(ses.id)
            reg_time = now - timedelta(days=(p_idx % 6), hours=(s_idx * 2))
            reg = Registration(
                registration_code=f"REG-{3000 + reg_counter}",
                participant_id=participant.id,
                event_id=ses.event_id,
                session_id=ses.id,
                status=Registration.STATUS_CONFIRMED,
                confirmed_terms=True,
                registered_at=reg_time,
            )
            db.session.add(reg)
            db.session.flush()

            tok = CheckInToken(
                registration_id=reg.id,
                participant_id=participant.id,
                session_id=ses.id,
                status=CheckInToken.STATUS_ACTIVE,
                issued_at=reg_time,
                expires_at=now + timedelta(days=30),
            )
            db.session.add(tok)
            db.session.flush()
            registrations.append((reg, tok, ses))
            reg_counter += 1

    # Mark first 14 registrations as checked-in for realistic live analytics
    for idx, (reg, tok, ses) in enumerate(registrations[:14]):
        chk_time = now - timedelta(hours=(14 - idx))
        att = AttendanceRecord(
            attendance_code=f"ATT-{4000 + idx + 1}",
            registration_id=reg.id,
            participant_id=reg.participant_id,
            session_id=ses.id,
            token_id=tok.id,
            volunteer_id=ses.assigned_volunteer_id or volunteers[0].id,
            status=AttendanceRecord.STATUS_CHECKED_IN,
            checked_in_at=chk_time,
        )
        tok.status = CheckInToken.STATUS_USED
        tok.used_at = chk_time
        db.session.add(att)

        db.session.add(
            AuditLog(
                user_id=ses.assigned_volunteer_id or volunteers[0].id,
                actor_role=Role.VOLUNTEER,
                action="checkin_accepted",
                entity_type="attendance",
                entity_id=att.attendance_code,
                result=AuditLog.RESULT_SUCCESS,
                details=f'{{"session_id": {ses.id}, "demo": true}}',
                created_at=chk_time,
            )
        )

    # Sample notifications
    for p in participants[:5]:
        db.session.add(
            Notification(
                user_id=p.id,
                title="Welcome to EventSync",
                message="Your demonstration participant account is active. View your check-in tokens under My Check-In Tokens.",
                category=Notification.CAT_SYSTEM,
            )
        )
    for org in organizers:
        db.session.add(
            Notification(
                user_id=org.id,
                title="Live Check-In Active",
                message="Food Distribution Workshop & Digital Skills Workshop have sessions ready for check-in.",
                category=Notification.CAT_EVENT,
            )
        )

    db.session.add(
        AuditLog(
            user_id=organizers[0].id,
            actor_role=Role.ORGANIZER,
            action="demo_seed_initialized",
            entity_type="system",
            entity_id="seed",
            result=AuditLog.RESULT_SUCCESS,
            details='{"events": 6, "sessions": 12, "note": "Local demonstration dataset"}',
        )
    )

    db.session.commit()
    return {
        "seeded": True,
        "organizers": len(organizers),
        "volunteers": len(volunteers),
        "participants": len(participants),
        "events": len(events),
        "sessions": len(sessions),
        "registrations": len(registrations),
    }
