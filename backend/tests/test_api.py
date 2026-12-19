from fastapi.testclient import TestClient


def _register_and_headers(client: TestClient, email: str = "engineer@barbarik.ai") -> dict:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Arya Engineer",
            "password": "StrongPassword123!",
            "organization": "Barbarik Labs",
        },
    )
    assert resp.status_code == 201, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_health_endpoint(test_client: TestClient) -> None:
    resp = test_client.get("/api/v1/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "healthy"
    assert data["app_name"] == "BARBARIK AI"
    assert data["database_connected"] is True
    assert data["ai_configured"] is False


def test_protected_routes_require_auth(test_client: TestClient) -> None:
    assert test_client.get("/api/v1/projects").status_code == 401
    assert test_client.get("/api/v1/modules").status_code == 401
    assert test_client.get("/api/v1/ai/status").status_code == 401


def test_auth_register_login_me(test_client: TestClient) -> None:
    headers = _register_and_headers(test_client, "alpha@barbarik.ai")

    me_resp = test_client.get("/api/v1/auth/me", headers=headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "alpha@barbarik.ai"

    login_resp = test_client.post(
        "/api/v1/auth/login",
        json={"email": "alpha@barbarik.ai", "password": "StrongPassword123!"},
    )
    assert login_resp.status_code == 200
    assert "access_token" in login_resp.json()

    bad_login = test_client.post(
        "/api/v1/auth/login",
        json={"email": "alpha@barbarik.ai", "password": "WrongPassword"},
    )
    assert bad_login.status_code == 401


def test_project_crud_components_history_and_isolation(test_client: TestClient) -> None:
    headers_a = _register_and_headers(test_client, "usera@barbarik.ai")
    headers_b = _register_and_headers(test_client, "userb@barbarik.ai")

    create_resp = test_client.post(
        "/api/v1/projects",
        headers=headers_a,
        json={
            "name": "AeroPulse Smart Ring",
            "description": "Titanium biometric ring with PPG, SpO2, BLE 5.4, and wireless charging coil.",
            "category": "wearables",
            "status": "concept",
            "specifications_json": {"target_battery_days": 7, "water_resistance": "IP68"},
        },
    )
    assert create_resp.status_code == 201, create_resp.text
    project = create_resp.json()
    project_id = project["id"]
    assert project["name"] == "AeroPulse Smart Ring"
    assert len(project["history"]) == 1

    # User B cannot access User A's project
    assert test_client.get(f"/api/v1/projects/{project_id}", headers=headers_b).status_code == 403

    # Update status
    patch_resp = test_client.patch(
        f"/api/v1/projects/{project_id}",
        headers=headers_a,
        json={"status": "architecture"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["status"] == "architecture"
    assert len(patch_resp.json()["history"]) == 2

    # Add & remove component
    comp_resp = test_client.post(
        f"/api/v1/projects/{project_id}/components",
        headers=headers_a,
        json={
            "name": "nRF54L15 Ultra-Low Power SoC",
            "part_number": "NRF54L15-QFAA",
            "subsystem": "compute_wireless",
            "quantity": 1,
            "notes": "Main BLE 5.4 MCU",
        },
    )
    assert comp_resp.status_code == 201
    comp_id = comp_resp.json()["id"]

    list_resp = test_client.get("/api/v1/projects?category=wearables", headers=headers_a)
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1
    assert list_resp.json()["items"][0]["component_count"] == 1

    del_comp = test_client.delete(
        f"/api/v1/projects/{project_id}/components/{comp_id}",
        headers=headers_a,
    )
    assert del_comp.status_code == 200

    # Delete project
    del_proj = test_client.delete(f"/api/v1/projects/{project_id}", headers=headers_a)
    assert del_proj.status_code == 200
    assert test_client.get(f"/api/v1/projects/{project_id}", headers=headers_a).status_code == 404


def test_file_upload_download_and_validation(test_client: TestClient) -> None:
    headers = _register_and_headers(test_client, "files@barbarik.ai")
    proj = test_client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "Voxel Drone", "category": "drones", "description": "Modular micro-drone."},
    ).json()
    pid = proj["id"]

    # Reject disallowed extension (.exe)
    bad_upload = test_client.post(
        f"/api/v1/projects/{pid}/files",
        headers=headers,
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
    )
    assert bad_upload.status_code == 422

    # Accept CAD STEP file
    good_upload = test_client.post(
        f"/api/v1/projects/{pid}/files",
        headers=headers,
        files={"file": ("frame_v1.step", b"ISO-10303-21;\nHEADER;\nENDSEC;", "application/step")},
    )
    assert good_upload.status_code == 201, good_upload.text
    file_data = good_upload.json()
    assert file_data["category"] == "cad"

    download_resp = test_client.get(
        f"/api/v1/projects/{pid}/files/{file_data['id']}/download",
        headers=headers,
    )
    assert download_resp.status_code == 200
    assert b"ISO-10303-21" in download_resp.content

    del_file = test_client.delete(
        f"/api/v1/projects/{pid}/files/{file_data['id']}",
        headers=headers,
    )
    assert del_file.status_code == 200


def test_modules_and_unconfigured_ai(test_client: TestClient) -> None:
    headers = _register_and_headers(test_client, "modules@barbarik.ai")

    mod_resp = test_client.get("/api/v1/modules", headers=headers)
    assert mod_resp.status_code == 200
    assert mod_resp.json()["total"] == 10

    ai_status = test_client.get("/api/v1/ai/status", headers=headers)
    assert ai_status.status_code == 200
    assert ai_status.json()["configured"] is False

    # Must return explicit 503 when unconfigured (no fake AI responses)
    ai_gen = test_client.post(
        "/api/v1/ai/generate",
        headers=headers,
        json={"prompt": "Design a power budget for a smart ring."},
    )
    assert ai_gen.status_code == 503
    assert ai_gen.json()["code"] == "AI_PROVIDER_NOT_CONFIGURED"


def test_phone_update_and_password_reset_flow(test_client: TestClient) -> None:
    headers = _register_and_headers(test_client, "phoneuser@barbarik.ai")

    # Link a recovery phone number
    phone_resp = test_client.patch(
        "/api/v1/auth/me/phone",
        headers=headers,
        json={"phone_number": "+91 98765-43210"},
    )
    assert phone_resp.status_code == 200, phone_resp.text
    assert phone_resp.json()["phone_number"] == "+919876543210"

    # Request reset OTP via phone number
    req_resp = test_client.post(
        "/api/v1/auth/password-reset/request",
        json={"phone_number": "+919876543210"},
    )
    assert req_resp.status_code == 200, req_resp.text
    otp = req_resp.json()["dev_otp"]
    assert otp and len(otp) == 6

    # Reject wrong OTP
    bad_confirm = test_client.post(
        "/api/v1/auth/password-reset/confirm",
        json={
            "phone_number": "+919876543210",
            "code": "000000" if otp != "000000" else "111111",
            "new_password": "NewStrongPassword99!",
        },
    )
    assert bad_confirm.status_code == 401

    # Confirm valid OTP and set new password
    confirm_resp = test_client.post(
        "/api/v1/auth/password-reset/confirm",
        json={
            "phone_number": "+919876543210",
            "code": otp,
            "new_password": "NewStrongPassword99!",
        },
    )
    assert confirm_resp.status_code == 200, confirm_resp.text

    # Old password fails, new password succeeds
    old_login = test_client.post(
        "/api/v1/auth/login",
        json={"email": "phoneuser@barbarik.ai", "password": "StrongPassword123!"},
    )
    assert old_login.status_code == 401

    new_login = test_client.post(
        "/api/v1/auth/login",
        json={"email": "phoneuser@barbarik.ai", "password": "NewStrongPassword99!"},
    )
    assert new_login.status_code == 200
    assert "access_token" in new_login.json()


def test_update_ai_provider_config(test_client: TestClient) -> None:
    import os

    headers = _register_and_headers(test_client, "aiconfig@barbarik.ai")

    # Missing API key for Gemini returns 422
    bad_resp = test_client.put(
        "/api/v1/ai/config",
        headers=headers,
        json={"provider": "gemini", "model": "gemini-2.5-flash"},
    )
    assert bad_resp.status_code == 422

    try:
        ok_resp = test_client.put(
            "/api/v1/ai/config",
            headers=headers,
            json={"provider": "gemini", "model": "gemini-2.5-flash", "api_key": "test-gemini-key"},
        )
        assert ok_resp.status_code == 200, ok_resp.text
        assert ok_resp.json()["active_provider"] == "gemini"
        assert ok_resp.json()["configured"] is True

        status_resp = test_client.get("/api/v1/ai/status", headers=headers)
        assert status_resp.status_code == 200
        assert status_resp.json()["configured"] is True
    finally:
        test_client.put(
            "/api/v1/ai/config",
            headers=headers,
            json={"provider": "none"},
        )
        os.environ.pop("GEMINI_API_KEY", None)
        os.environ["AI_PROVIDER"] = "none"


def test_jarvis_local_provider_chat_and_calculators(test_client: TestClient) -> None:
    import os

    headers = _register_and_headers(test_client, "jarvis@barbarik.ai")
    try:
        cfg = test_client.put(
            "/api/v1/ai/config",
            headers=headers,
            json={"provider": "jarvis"},
        )
        assert cfg.status_code == 200, cfg.text
        assert cfg.json()["active_provider"] == "jarvis"
        assert cfg.json()["configured"] is True

        conv = test_client.post(
            "/api/v1/chat/conversations",
            headers=headers,
            json={"title": "JARVIS Session"},
        ).json()

        # Math / Ohm's law / LED resistor calculation
        led_msg = test_client.post(
            f"/api/v1/chat/conversations/{conv['id']}/messages",
            headers=headers,
            json={"content": "5V supply se 2V 20mA LED ke liye kitna resistor lagana chahiye?"},
        )
        assert led_msg.status_code == 200, led_msg.text
        assert "150.0" in led_msg.json()["assistant_message"]["content"]

        # SSE streaming check
        stream_resp = test_client.post(
            f"/api/v1/chat/conversations/{conv['id']}/stream",
            headers=headers,
            json={"content": "ESP32 WiFi brownout fix kaise kare?"},
        )
        assert stream_resp.status_code == 200
        assert "event: done" in stream_resp.text
        assert "Brownout" in stream_resp.text or "3.3 V" in stream_resp.text
    finally:
        os.environ["AI_PROVIDER"] = "none"
        os.environ["AI_MODEL"] = ""
        from app.core.config import get_settings

        get_settings.cache_clear()
