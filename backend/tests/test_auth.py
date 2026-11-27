from __future__ import annotations


def test_auth_register_login_me_and_duplicate_rejection(test_client):
    reg = test_client.post(
        "/api/auth/register",
        json={
            "full_name": "Bhargavi Marine",
            "email": "bhargavi@aquavision.ai",
            "password": "OceanPassword123",
            "role": "Marine Researcher",
        },
    )
    assert reg.status_code == 201
    reg_body = reg.json()
    assert reg_body["token_type"] == "bearer"
    assert reg_body["user"]["full_name"] == "Bhargavi Marine"
    assert reg_body["user"]["email"] == "bhargavi@aquavision.ai"
    token = reg_body["access_token"]

    # Duplicate email returns 409
    dup = test_client.post(
        "/api/auth/register",
        json={
            "full_name": "Another User",
            "email": "bhargavi@aquavision.ai",
            "password": "OceanPassword123",
        },
    )
    assert dup.status_code == 409

    # /me validates bearer token
    me = test_client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "bhargavi@aquavision.ai"

    # Bad password returns 401
    bad_login = test_client.post(
        "/api/auth/login",
        json={"email": "bhargavi@aquavision.ai", "password": "wrong-password"},
    )
    assert bad_login.status_code == 401

    # Valid login succeeds
    good_login = test_client.post(
        "/api/auth/login",
        json={"email": "bhargavi@aquavision.ai", "password": "OceanPassword123"},
    )
    assert good_login.status_code == 200
    assert good_login.json()["user"]["full_name"] == "Bhargavi Marine"

    # Invalid token rejected
    bad_me = test_client.get("/api/auth/me", headers={"Authorization": "Bearer invalid.token"})
    assert bad_me.status_code == 401

    # Reset password updates hash and logs in
    reset_res = test_client.post(
        "/api/auth/reset-password",
        json={"email": "bhargavi@aquavision.ai", "new_password": "NewOceanPassword456"},
    )
    assert reset_res.status_code == 200
    relogin = test_client.post(
        "/api/auth/login",
        json={"email": "bhargavi@aquavision.ai", "password": "NewOceanPassword456"},
    )
    assert relogin.status_code == 200
