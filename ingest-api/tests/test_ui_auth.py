import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

os.environ.setdefault("DATABASE_URL", "postgresql://u:p@localhost:5432/db")
os.environ.setdefault("INGEST_API_KEY", "admin-test-key")
os.environ.setdefault("INGEST_COLLECTOR_KEY", "collector-test-key")
os.environ.setdefault("UI_PASSWORD", "ui-test-password")
os.environ.setdefault("UI_SESSION_SECRET", "ui-test-session-secret")
os.environ.setdefault("UI_COOKIE_SECURE", "false")

import main
import ui_auth
from fastapi import Depends


# No real session-gated route exists yet (a later ticket adds one) -- wire a
# throwaway one onto the app here so require_ui_session has something to
# exercise.
@main.app.get("/__test_ui_protected")
def _ui_protected(_: None = Depends(ui_auth.require_ui_session)):
    return {"status": "ok"}


def test_login_with_correct_password_succeeds(client):
    response = client.post("/ui/login", json={"password": "ui-test-password"})
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_login_with_incorrect_password_is_rejected(client):
    response = client.post("/ui/login", json={"password": "wrong-password"})
    assert response.status_code == 401


def test_session_cookie_is_set_and_persists_across_requests(client):
    login_response = client.post("/ui/login", json={"password": "ui-test-password"})
    assert login_response.status_code == 200
    assert "beacond_ui_session" in login_response.cookies

    protected_response = client.get("/__test_ui_protected")
    assert protected_response.status_code == 200
    assert protected_response.json() == {"status": "ok"}


def test_logout_clears_session(client):
    client.post("/ui/login", json={"password": "ui-test-password"})
    logout_response = client.post("/ui/logout")
    assert logout_response.status_code == 200
    assert logout_response.json() == {"status": "ok"}

    protected_response = client.get("/__test_ui_protected")
    assert protected_response.status_code == 401


def test_require_ui_session_rejects_unauthenticated_request(client):
    response = client.get("/__test_ui_protected")
    assert response.status_code == 401


def test_ui_session_does_not_grant_access_to_api_key_routes(client):
    client.post("/ui/login", json={"password": "ui-test-password"})
    response = client.get("/sightings")
    assert response.status_code == 401


def test_api_key_does_not_grant_access_to_ui_session_route(client):
    response = client.get(
        "/__test_ui_protected", headers={"x-api-key": "admin-test-key"}
    )
    assert response.status_code == 401


def test_ui_session_endpoint_reports_authenticated_state(client):
    response = client.get("/ui/session")
    assert response.status_code == 401

    client.post("/ui/login", json={"password": "ui-test-password"})
    response = client.get("/ui/session")
    assert response.status_code == 200
    assert response.json() == {"authenticated": True}
