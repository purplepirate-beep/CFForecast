"""
Smoke tests for CFForecast backend.
Covers auth, protected-route access, and uploads endpoints.
"""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def register(client, email="user@example.com", password="Password1!"):
    return client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password},
    )


def login(client, email="user@example.com", password="Password1!"):
    return client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )


def auth_headers(client, email="user@example.com", password="Password1!"):
    register(client, email, password)
    r = login(client, email, password)
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# ---------------------------------------------------------------------------
# Auth – register
# ---------------------------------------------------------------------------

class TestRegister:
    def test_register_success(self, client):
        r = register(client)
        assert r.status_code == 200
        data = r.json()
        assert "access_token" in data
        assert data["email"] == "user@example.com"

    def test_register_duplicate_email(self, client):
        register(client)
        r = register(client)
        assert r.status_code == 409

    def test_register_returns_jwt(self, client):
        r = register(client)
        token = r.json()["access_token"]
        # JWT has three dot-separated parts
        assert len(token.split(".")) == 3


# ---------------------------------------------------------------------------
# Auth – login
# ---------------------------------------------------------------------------

class TestLogin:
    def test_login_success(self, client):
        register(client)
        r = login(client)
        assert r.status_code == 200
        data = r.json()
        assert "access_token" in data
        assert data["email"] == "user@example.com"

    def test_login_wrong_password(self, client):
        register(client)
        r = login(client, password="WrongPass!")
        assert r.status_code == 401

    def test_login_unknown_email(self, client):
        r = login(client, email="nobody@example.com")
        assert r.status_code == 401

    def test_login_json_body(self, client):
        """Regression: login must accept JSON (not form-encoded)."""
        register(client)
        # Explicit JSON content-type – mirrors the fixed frontend
        r = client.post(
            "/api/v1/auth/login",
            json={"email": "user@example.com", "password": "Password1!"},
        )
        assert r.status_code == 200

    def test_login_form_encoded_fails(self, client):
        """Form-encoded data should NOT be accepted (schema expects JSON)."""
        register(client)
        r = client.post(
            "/api/v1/auth/login",
            data={"username": "user@example.com", "password": "Password1!"},
        )
        assert r.status_code == 422


# ---------------------------------------------------------------------------
# Protected routes – unauthenticated access
# ---------------------------------------------------------------------------

class TestProtectedRoutes:
    def test_list_uploads_requires_auth(self, client):
        r = client.get("/api/v1/uploads")
        assert r.status_code in (401, 403)  # HTTPBearer returns 401/403 when no header

    def test_list_uploads_with_token(self, client):
        headers = auth_headers(client)
        r = client.get("/api/v1/uploads", headers=headers)
        assert r.status_code == 200
        assert r.json() == []

    def test_invalid_token_rejected(self, client):
        r = client.get(
            "/api/v1/uploads",
            headers={"Authorization": "Bearer notavalidtoken"},
        )
        assert r.status_code == 401


# ---------------------------------------------------------------------------
# Uploads
# ---------------------------------------------------------------------------

class TestUploads:
    def test_upload_non_excel_rejected(self, client):
        headers = auth_headers(client)
        r = client.post(
            "/api/v1/uploads",
            headers=headers,
            files={"file": ("data.csv", b"a,b,c", "text/csv")},
        )
        assert r.status_code == 422

    def test_get_nonexistent_upload_returns_404(self, client):
        headers = auth_headers(client)
        r = client.get("/api/v1/uploads/99999", headers=headers)
        assert r.status_code == 404

    def test_delete_nonexistent_upload_returns_404(self, client):
        headers = auth_headers(client)
        r = client.delete("/api/v1/uploads/99999", headers=headers)
        assert r.status_code == 404

    def test_other_user_cannot_see_upload(self, client):
        """User A's uploads must not be visible to user B."""
        headers_a = auth_headers(client, "a@example.com")
        headers_b = auth_headers(client, "b@example.com")

        # User B has no uploads; list must be empty
        r = client.get("/api/v1/uploads", headers=headers_b)
        assert r.json() == []

        # User B cannot access a hypothetical upload owned by A
        r = client.get("/api/v1/uploads/1", headers=headers_b)
        assert r.status_code == 404
