from datetime import timedelta
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone
from apps.attendance.models import EventAttendance, SessionAttendance
from apps.certificates.models import CertificateTemplate
from apps.certificates.services import issue_certificate
from apps.event_sessions.models import Session, Speaker
from apps.events.models import Event, EventCategory
from apps.feedback.models import Feedback
from apps.notifications.services import dispatch_outbox_item
from apps.permissions.models import EventAssignment, Role, UserRole
from apps.permissions.services import ensure_default_roles_and_org
from apps.registrations.models import Registration
from apps.registrations.services import register_participant
from apps.tickets.models import Ticket
from apps.venues.models import Venue
from apps.volunteers.models import VolunteerProfile, VolunteerShift

User = get_user_model()


class Command(BaseCommand):
    help = "Idempotently seed roles, demo accounts, and rich realistic sample data across all EventSync modules."

    def handle(self, *args, **options):
        org = ensure_default_roles_and_org()

        demo_users = [
            ("superadmin@eventsync.local", "Super Admin", Role.SUPER_ADMIN, "SuperAdmin@123", True),
            ("admin@eventsync.local", "Admin Lead", Role.ADMIN, "Admin@123", True),
            ("organizer@eventsync.local", "Aarav Mehta", Role.ORGANIZER, "Organizer@123", False),
            ("staff@eventsync.local", "Karan Verma", Role.STAFF, "Staff@123", False),
            ("volunteer@eventsync.local", "Sneha Iyer", Role.VOLUNTEER, "Volunteer@123", False),
            ("participant@eventsync.local", "Ananya Sharma", Role.PARTICIPANT, "Participant@123", False),
        ]

        user_map = {}
        for email, full_name, role_name, password, is_staff in demo_users:
            user, created = User.objects.get_or_create(
                email=email,
                defaults={
                    "full_name": full_name,
                    "organisation": org,
                    "is_email_verified": True,
                    "is_staff": is_staff,
                    "is_superuser": role_name == Role.SUPER_ADMIN,
                    "is_demo": True,
                },
            )
            if created:
                user.set_password(password)
                user.save()
            role = Role.objects.get(name=role_name)
            UserRole.objects.get_or_create(user=user, role=role, organisation=org)
            user_map[role_name] = user

        # Seed rich sample data if no events exist yet
        if not Event.objects.exists():
            self._seed_main_dataset(org, user_map)
        self._seed_supplementary_sections(org, user_map)
        self.stdout.write(self.style.SUCCESS("Seeded rich EventSync sample data across all modules."))

    def _seed_main_dataset(self, org, user_map):
        now = timezone.now()
        part_role = Role.objects.get(name=Role.PARTICIPANT)
        vol_role = Role.objects.get(name=Role.VOLUNTEER)

        # Extra participants for realistic trends & capacity bars
        extra_participants = []
        sample_names = [
            "Dev Patel", "Meera Krishnan", "Kabir Malhotra", "Ishita Roy", "Siddharth Rao",
            "Neha Gupta", "Aditya Singh", "Tanvi Deshmukh", "Arjun Menon", "Pooja Bansal",
            "Nikhil Kapoor", "Riya Chatterjee", "Harsh Vardhan", "Zoya Khan", "Vikram Joshi",
        ]
        for idx, name in enumerate(sample_names, start=1):
            email = f"attendee{idx}@eventsync.local"
            u, created = User.objects.get_or_create(
                email=email,
                defaults={
                    "full_name": name,
                    "phone": f"+91-98000-{10000 + idx}",
                    "organisation": org,
                    "is_email_verified": True,
                    "is_demo": True,
                },
            )
            if created:
                u.set_password("Participant@123")
                u.save()
            UserRole.objects.get_or_create(user=u, role=part_role, organisation=org)
            extra_participants.append(u)

        all_participants = [user_map[Role.PARTICIPANT]] + extra_participants

        # Categories
        cat_names = ["Technology", "Engineering", "Community", "Career", "Sustainability"]
        cats = {}
        for cname in cat_names:
            c_obj, _ = EventCategory.objects.get_or_create(name=cname)
            cats[cname] = c_obj

        # Venues
        venues_data = [
            ("Innovation Hall A", "100 Outer Ring Road", "Bengaluru", 12.971599, 77.594566, 120),
            ("Civic Center Auditorium", "24 MG Road", "Bengaluru", 12.975600, 77.606600, 150),
            ("Tech Park Lab 304", "Electronic City Phase 1", "Bengaluru", 12.845200, 77.660200, 60),
            ("Greenbelt Pavilion", "Indiranagar East", "Bengaluru", 12.978400, 77.640800, 200),
        ]
        venues = []
        for vname, addr, city, lat, lon, cap in venues_data:
            v, _ = Venue.objects.get_or_create(
                organisation=org,
                name=vname,
                city=city,
                defaults={"address": addr, "latitude": lat, "longitude": lon, "capacity": cap},
            )
            venues.append(v)

        organizer = user_map[Role.ORGANIZER]
        staff = user_map[Role.STAFF]

        # 6 Realistic Events
        events_spec = [
            ("Digital Skills Workshop", "Hands-on cloud collaboration & data literacy.", "Technology", venues[0], Event.TYPE_WORKSHOP, Event.FORMAT_IN_PERSON, 2, 40, False, Event.STATUS_PUBLISHED),
            ("AI & Cloud Architecture Bootcamp", "Deep dive into distributed APIs and production systems.", "Engineering", venues[2], Event.TYPE_BOOTCAMP, Event.FORMAT_IN_PERSON, 4, 30, True, Event.STATUS_PUBLISHED),
            ("Community Sustainability Drive", "Neighborhood waste segregation and park restoration.", "Sustainability", venues[3], Event.TYPE_COMMUNITY, Event.FORMAT_IN_PERSON, 6, 80, False, Event.STATUS_PUBLISHED),
            ("Career Readiness Summit", "Resume clinics and mock technical interviews.", "Career", venues[1], Event.TYPE_SEMINAR, Event.FORMAT_HYBRID, 9, 60, False, Event.STATUS_PUBLISHED),
            ("Full-Stack Security Lab", "OWASP, RBAC, and cryptographic token workshops.", "Engineering", venues[2], Event.TYPE_WORKSHOP, Event.FORMAT_ONLINE, 1, 50, False, Event.STATUS_ONGOING),
            ("Campus Innovation Expo", "Student product showcase and mentor feedback.", "Technology", venues[1], Event.TYPE_CONFERENCE, Event.FORMAT_IN_PERSON, 12, 100, True, Event.STATUS_PENDING_APPROVAL),
        ]

        created_events = []
        for idx, (title, short_d, cname, ven, etype, efmt, day_off, cap, req_app, status_val) in enumerate(events_spec):
            s_dt = now + timedelta(days=day_off)
            e_dt = s_dt + timedelta(hours=6)
            ev = Event.objects.create(
                title=title,
                short_description=short_d,
                description=f"{short_d} Full structured workshop managed through EventSync.",
                category=cats[cname],
                organisation=org,
                organiser=organizer,
                venue=ven,
                event_type=etype,
                event_format=efmt,
                start_datetime=s_dt,
                end_datetime=e_dt,
                registration_open_at=now - timedelta(days=7),
                registration_close_at=e_dt,
                max_capacity=cap,
                requires_approval=req_app,
                waitlist_enabled=True,
                geolocation_required=False,
                status=status_val,
                created_by=organizer,
            )
            EventAssignment.objects.get_or_create(user=organizer, event_id=ev.id, role_scope=Role.ORGANIZER)
            EventAssignment.objects.get_or_create(user=staff, event_id=ev.id, role_scope=Role.STAFF, defaults={"can_correct_attendance": True})
            created_events.append(ev)

        # Sessions & Speakers
        sessions_list = []
        for idx, ev in enumerate(created_events[:4]):
            spk = Speaker.objects.create(
                event=ev,
                name=["Dr. Priya Nair", "Rohan Kulkarni", "Meera Iyer", "Vikramaditya Rao"][idx],
                designation=["Principal Architect", "AI Lead", "Sustainability Director", "Engineering Manager"][idx],
                organisation_name="EventSync Advisory",
                contact_email=f"speaker{idx+1}@eventsync.local",
            )
            ses1 = Session.objects.create(
                event=ev,
                venue=ev.venue,
                room_name="Main Track",
                title=f"{ev.title} – Track A",
                session_type=Session.TYPE_WORKSHOP,
                start_time=ev.start_datetime + timedelta(minutes=15),
                end_time=ev.start_datetime + timedelta(hours=2, minutes=30),
                capacity=min(ev.max_capacity, 40),
                display_order=1,
            )
            ses1.speakers.add(spk)
            ses2 = Session.objects.create(
                event=ev,
                venue=ev.venue,
                room_name="Lab B",
                title=f"{ev.title} – Hands-On Lab",
                session_type=Session.TYPE_LAB,
                start_time=ev.start_datetime + timedelta(hours=3),
                end_time=ev.start_datetime + timedelta(hours=5),
                capacity=min(ev.max_capacity, 40),
                display_order=2,
            )
            ses2.speakers.add(spk)
            sessions_list.extend([ses1, ses2])

        # Registrations & Attendance across past 5 days for rich charts
        for p_idx, participant in enumerate(all_participants):
            ev = created_events[p_idx % 4]
            try:
                reg = register_participant(participant=participant, event_id=ev.id, source=Registration.SOURCE_PUBLIC, actor=participant)
                # Spread created_at over last 5 days for trend chart visualization
                day_shift = now - timedelta(days=(p_idx % 5))
                Registration.objects.filter(pk=reg.pk).update(created_at=day_shift)

                if reg.status == Registration.STATUS_APPROVED and p_idx < 10:
                    tkt = Ticket.objects.filter(registration=reg).first()
                    att = EventAttendance.objects.create(
                        registration=reg,
                        participant=participant,
                        event=ev,
                        ticket=tkt,
                        status=EventAttendance.STATUS_PRESENT if p_idx % 4 != 0 else EventAttendance.STATUS_LATE,
                        check_in_method=[EventAttendance.METHOD_QR, EventAttendance.METHOD_MANUAL, EventAttendance.METHOD_OTP][p_idx % 3],
                        verification_status=EventAttendance.VER_VERIFIED,
                        checked_in_at=day_shift + timedelta(hours=1),
                        checked_in_by=staff,
                    )
                    if tkt:
                        tkt.status = Ticket.STATUS_USED
                        tkt.save(update_fields=["status", "updated_at"])

                    # Session attendance for first session of that event
                    ev_ses = Session.objects.filter(event=ev).first()
                    if ev_ses:
                        SessionAttendance.objects.get_or_create(
                            event_attendance=att,
                            participant=participant,
                            event=ev,
                            session=ev_ses,
                            defaults={"verification_method": att.check_in_method, "checked_in_by": staff},
                        )
            except Exception:
                pass

        # Volunteers & Shifts
        vol_profile, _ = VolunteerProfile.objects.get_or_create(
            user=user_map[Role.VOLUNTEER],
            defaults={
                "organisation": org,
                "skills": ["qr_checkin", "crowd_management", "registration_desk"],
                "interests": ["Technology", "Community"],
                "availability": VolunteerProfile.AVAIL_FLEXIBLE,
                "preferred_location": "Bengaluru",
            },
        )
        for idx, ev in enumerate(created_events[:3]):
            EventAssignment.objects.get_or_create(user=vol_profile.user, event_id=ev.id, role_scope=Role.VOLUNTEER)
            VolunteerShift.objects.create(
                event=ev,
                volunteer=vol_profile,
                venue=ev.venue,
                title=f"Check-In Desk Shift #{idx+1}",
                assigned_role="QR & Gate Coordinator",
                start_time=ev.start_datetime + timedelta(minutes=10),
                end_time=ev.start_datetime + timedelta(hours=3),
                status=VolunteerShift.STATUS_COMPLETED if idx == 0 else VolunteerShift.STATUS_ACCEPTED,
                attendance_status=VolunteerShift.ATT_PRESENT if idx == 0 else VolunteerShift.ATT_PENDING,
            )

        # Certificate Template + Issued Certificate + Feedback
        tpl = CertificateTemplate.objects.create(
            event=created_events[0],
            name="Digital Skills Completion",
            title="Certificate of Workshop Participation",
            organiser_name="Aarav Mehta",
            signatory_name="Aarav Mehta",
            signatory_designation="Lead Organizer, EventSync",
        )
        for att in EventAttendance.objects.filter(event=created_events[0])[:3]:
            try:
                issue_certificate(tpl, att.participant, actor=organizer)
            except Exception:
                pass

        for p_idx, participant in enumerate(all_participants[:4]):
            Feedback.objects.get_or_create(
                event=created_events[0],
                participant=participant,
                session=None,
                defaults={
                    "rating": 5 if p_idx % 2 == 0 else 4,
                    "comments": "Well-organized check-in and hands-on lab sessions.",
                    "is_anonymous": p_idx == 1,
                },
            )

        # Process outbox items into InAppNotifications for demo users
        from apps.events.models import NotificationOutbox
        for ob in NotificationOutbox.objects.all()[:10]:
            dispatch_outbox_item(ob.id)

    def _seed_supplementary_sections(self, org, user_map):
        from apps.notifications.models import InAppNotification
        from apps.registrations.models import ImportJob, WaitlistEntry
        from apps.reports.models import GeneratedReport
        from apps.reports.services import build_report_file

        organizer = user_map[Role.ORGANIZER]
        first_event = Event.objects.filter(status=Event.STATUS_PUBLISHED).first()
        if not first_event:
            return

        # 1. Sample ImportJobs for Bulk Upload history
        if not ImportJob.objects.exists():
            ImportJob.objects.create(
                event=first_event,
                uploaded_by=organizer,
                file_name="campus_workshop_batch_1.csv",
                status=ImportJob.STATUS_COMPLETED,
                total_rows=25,
                successful_rows=23,
                failed_rows=2,
                duplicate_rows=1,
                invalid_rows=1,
                error_report=[{"row": 14, "email": "invalid-email", "error": "Invalid email format"}],
            )
            ImportJob.objects.create(
                event=first_event,
                uploaded_by=organizer,
                file_name="engineering_cohort_2.xlsx",
                status=ImportJob.STATUS_COMPLETED,
                total_rows=18,
                successful_rows=18,
                failed_rows=0,
                duplicate_rows=0,
                invalid_rows=0,
                error_report=[],
            )

        # 2. Sample Waitlist entries
        if not WaitlistEntry.objects.exists():
            wl_ev = Event.objects.create(
                title="AI Agents Hands-On Lab",
                short_description="Limited-seat practical lab with 12-hour waitlist hold.",
                description="Small-group hands-on workshop.",
                organisation=org,
                organiser=organizer,
                venue=first_event.venue,
                start_datetime=timezone.now() + timedelta(days=3),
                end_datetime=timezone.now() + timedelta(days=3, hours=4),
                max_capacity=1,
                waitlist_enabled=True,
                geolocation_required=False,
                status=Event.STATUS_PUBLISHED,
                created_by=organizer,
            )
            EventAssignment.objects.get_or_create(user=organizer, event_id=wl_ev.id, role_scope=Role.ORGANIZER)
            sample_parts = list(User.objects.filter(is_demo=True)[:3])
            for p in sample_parts:
                try:
                    register_participant(participant=p, event_id=wl_ev.id, source=Registration.SOURCE_PUBLIC, actor=p)
                except Exception:
                    pass

        # 3. Sample GeneratedReports (CSV, XLSX, PDF)
        if not GeneratedReport.objects.exists():
            for rt, fmt in [("attendance", "csv"), ("registrations", "xlsx"), ("event_summary", "pdf")]:
                rpt = GeneratedReport.objects.create(
                    report_type=rt,
                    export_format=fmt,
                    event=first_event,
                    organisation=org,
                    generated_by=organizer,
                )
                build_report_file(rpt)

        # 4. Ensure Organizer & Super Admin have sample In-App Notifications & Certificate
        for target_role in [Role.ORGANIZER, Role.SUPER_ADMIN]:
            u = user_map.get(target_role)
            if u and not InAppNotification.objects.filter(user=u).exists():
                InAppNotification.objects.create(
                    user=u,
                    event=first_event,
                    title="Welcome to EventSync",
                    message=f"'{first_event.title}' is live with active registrations and check-ins.",
                    category="event_published",
                )
                InAppNotification.objects.create(
                    user=u,
                    event=first_event,
                    title="Volunteer Shifts Confirmed",
                    message="Check-in desk volunteers have accepted their assigned shifts.",
                    category="shift_assigned",
                )

        tpl = CertificateTemplate.objects.first()
        if tpl:
            from apps.certificates.models import Certificate
            for target_role in [Role.ORGANIZER, Role.SUPER_ADMIN]:
                u = user_map.get(target_role)
                if u and not Certificate.objects.filter(template=tpl, recipient=u).exists():
                    Certificate.objects.create(
                        template=tpl,
                        event=tpl.event,
                        recipient=u,
                        status=Certificate.STATUS_ISSUED,
                        issued_at=timezone.now(),
                    )
