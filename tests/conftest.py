import os
import sys
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app
from app.extensions import db
from app.models.user import Role, User
from app.services.seed_service import ensure_roles_and_settings


@pytest.fixture()
def app(tmp_path):
    db_file = tmp_path / "test_eventsync.db"
    os.environ["TEST_DATABASE_URL"] = f"sqlite:///{db_file}"
    from app.config import TestingConfig
    TestingConfig.SQLALCHEMY_DATABASE_URI = f"sqlite:///{db_file}"
    application = create_app("testing")

    with application.app_context():
        db.create_all()
        ensure_roles_and_settings()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def users(app):
    org_role = Role.query.filter_by(name=Role.ORGANIZER).first()
    vol_role = Role.query.filter_by(name=Role.VOLUNTEER).first()
    part_role = Role.query.filter_by(name=Role.PARTICIPANT).first()

    org = User(full_name="Test Organizer", email="org@test.local", role_id=org_role.id)
    org.set_password("StrongPass123!")

    vol = User(full_name="Test Volunteer", email="vol@test.local", role_id=vol_role.id)
    vol.set_password("StrongPass123!")

    vol2 = User(full_name="Other Volunteer", email="vol2@test.local", role_id=vol_role.id)
    vol2.set_password("StrongPass123!")

    p1 = User(full_name="Participant One", email="p1@test.local", role_id=part_role.id)
    p1.set_password("StrongPass123!")

    p2 = User(full_name="Participant Two", email="p2@test.local", role_id=part_role.id)
    p2.set_password("StrongPass123!")

    p3 = User(full_name="Participant Three", email="p3@test.local", role_id=part_role.id)
    p3.set_password("StrongPass123!")

    db.session.add_all([org, vol, vol2, p1, p2, p3])
    db.session.commit()
    return {"org": org, "vol": vol, "vol2": vol2, "p1": p1, "p2": p2, "p3": p3}
