from app.models.user import Role, User


def login(client, email, password="StrongPass123!"):
    return client.post(
        "/auth/login",
        data={"email": email, "password": password},
        follow_redirects=False,
    )


def test_public_registration_assigns_participant_only(client, app):
    res = client.post(
        "/auth/register",
        data={
            "full_name": "Public Signup",
            "email": "signup@test.local",
            "password": "Password123!",
            "confirm_password": "Password123!",
            "role": "organizer",  # Attempted privilege escalation must be ignored
        },
        follow_redirects=False,
    )
    assert res.status_code == 302
    with app.app_context():
        u = User.query.filter_by(email="signup@test.local").first()
        assert u is not None
        assert u.role_name == Role.PARTICIPANT
        assert u.password_hash != "Password123!"
        assert u.check_password("Password123!")


def test_login_valid_invalid_and_logout(client, users):
    # Account not found
    r1 = login(client, "nonexistent@test.local", "AnyPass123!")
    assert r1.status_code == 401
    assert b"No account was found" in r1.data

    # Wrong password
    r2 = login(client, "p1@test.local", "WrongPassword!")
    assert r2.status_code == 401
    assert b"Incorrect password" in r2.data

    # Valid login
    r3 = login(client, "p1@test.local")
    assert r3.status_code == 302
    assert "/participant/dashboard" in r3.headers["Location"]

    # Logout
    r4 = client.post("/auth/logout", follow_redirects=False)
    assert r4.status_code == 302

    # Protected route redirects after logout
    r5 = client.get("/participant/dashboard", follow_redirects=False)
    assert r5.status_code == 302


def test_rbac_cross_role_rejection(client, users):
    # Unauthenticated API access
    assert client.get("/api/attendance/live").status_code == 401

    # Participant cannot access organizer or volunteer routes
    login(client, "p1@test.local")
    assert client.get("/organizer/dashboard").status_code == 403
    assert client.get("/volunteer/checkin").status_code == 403
    assert client.get("/api/attendance/live").status_code == 403
    client.post("/auth/logout")

    # Volunteer cannot access organizer dashboard or settings
    login(client, "vol@test.local")
    assert client.get("/organizer/dashboard").status_code == 403
    assert client.get("/organizer/settings").status_code == 403
    assert client.get("/volunteer/checkin").status_code == 200
    client.post("/auth/logout")

    # Organizer can access organizer dashboard
    login(client, "org@test.local")
    assert client.get("/organizer/dashboard").status_code == 200
