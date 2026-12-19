from fastapi.testclient import TestClient


def _auth(client: TestClient, email: str) -> dict:
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "MFG Engineer", "password": "StrongPassword123!"},
    )
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _project(client: TestClient, headers: dict, name: str) -> str:
    r = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": name, "category": "smart_home_iot", "description": "Step 8 Manufacturing project"},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_manufacturing_bom_currency_dfm_suppliers_and_3d_print(test_client: TestClient) -> None:
    headers = _auth(test_client, "mfg_lead@barbarik.ai")
    proj_id = _project(test_client, headers, "Industrial Air Node")

    # Seed CAD & Circuit designs so BOM & DFM inspect real project data
    cad = test_client.post(
        "/api/v1/cad/designs",
        headers=headers,
        json={
            "name": "AirNode Housing",
            "project_id": proj_id,
            "scene_json": {
                "parameters": {"length": 90, "width": 60, "height": 28, "wall_thickness": 0.9},
                "parts": [
                    {
                        "id": "shell_1",
                        "name": "Top Enclosure",
                        "component_type": "enclosure",
                        "params": {"length": 90, "width": 60, "height": 28, "wall_thickness": 0.9},
                        "position": [0, 0, 0],
                        "scale": [1, 1, 1],
                        "tolerance_mm": 0.25,
                    },
                    {
                        "id": "bolt_1",
                        "name": "M3 Mounting Screw",
                        "component_type": "screw",
                        "params": {"diameter": 3.0},
                        "position": [10, 0, 10],
                        "scale": [1, 1, 1],
                    },
                ],
                "joints": [],
            },
        },
    )
    assert cad.status_code == 201
    cad_id = cad.json()["id"]

    cir = test_client.post(
        "/api/v1/electronics/circuits",
        headers=headers,
        json={"name": "AirNode Mainboard", "project_id": proj_id},
    )
    assert cir.status_code == 201
    cir_id = cir.json()["id"]

    # 1. Verify documented materials (11) & methods (8) + curated unverified suppliers
    caps = test_client.get("/api/v1/manufacturing/capabilities", headers=headers)
    assert caps.status_code == 200
    assert len(caps.json()["materials"]) >= 11
    assert len(caps.json()["methods"]) == 8

    sups = test_client.get("/api/v1/manufacturing/suppliers", headers=headers)
    assert sups.status_code == 200 and len(sups.json()) >= 4
    assert all(s["price_verified"] is False for s in sups.json())

    # Add a verified distributor quote for ESP32-WROOM-32E
    ver_sup = test_client.post(
        "/api/v1/manufacturing/suppliers",
        headers=headers,
        json={
            "supplier_name": "DigiKey Verified Quote",
            "product_name": "ESP32-WROOM-32E",
            "manufacturer": "Espressif",
            "manufacturer_part_number": "ESP32-WROOM-32E",
            "category": "electronics",
            "unit_price": 3.15,
            "currency": "USD",
            "price_verified": True,
            "moq": 10,
            "lead_time_days": 4,
            "availability_status": "in_stock_verified",
        },
    )
    assert ver_sup.status_code == 201 and ver_sup.json()["price_verified"] is True

    # 2. Create manufacturing plan populated from CAD + Circuit + verified supplier quote
    plan_res = test_client.post(
        "/api/v1/manufacturing/plans",
        headers=headers,
        json={
            "name": "AirNode Pilot Run",
            "project_id": proj_id,
            "cad_design_id": cad_id,
            "circuit_design_id": cir_id,
            "currency": "USD",
            "production_quantity": 25,
            "primary_method": "fdm_3d_printing",
            "enclosure_material": "abs",
        },
    )
    assert plan_res.status_code == 201, plan_res.text
    pj = plan_res.json()
    plan_id = pj["id"]
    statuses = {b["part_number"]: b["price_status"] for b in pj["bom_items_json"]}
    assert statuses.get("ESP32-WROOM-32E") == "verified"
    assert "estimated" in statuses.values()
    assert pj["cost_breakdown_json"]["total_estimated_cost"] > 0
    assert pj["cost_breakdown_json"]["has_unverified_estimates"] is True

    # DFM should flag 0.9 mm wall thickness failing FDM 1.2 mm minimum!
    wall_check = next(c for c in pj["dfm_report_json"]["checks"] if c["check"] == "minimum_wall_thickness")
    assert wall_check["status"] == "fail"

    # 3. Currency switch to INR + quantity scale
    usd_total = pj["cost_breakdown_json"]["total_estimated_cost"]
    upd_inr = test_client.patch(
        f"/api/v1/manufacturing/plans/{plan_id}",
        headers=headers,
        json={"currency": "INR", "production_quantity": 25},
    )
    assert upd_inr.status_code == 200
    inr_cost = upd_inr.json()["cost_breakdown_json"]
    assert inr_cost["currency"] == "INR"
    assert inr_cost["total_estimated_cost"] > usd_total * 50.0

    # 4. 3D Printing workflow & strict slicer G-code honesty guard
    p3d = test_client.post(
        f"/api/v1/manufacturing/plans/{plan_id}/print-3d",
        headers=headers,
        json={"printer_profile": "bambu_x1c", "material_id": "petg", "layer_height_mm": 0.16, "infill_pct": 25},
    )
    assert p3d.status_code == 200
    assert p3d.json()["print_3d_json"]["gcode_validated_by_slicer"] is False
    assert p3d.json()["print_3d_json"]["estimated_print_time_min"] > 0

    strict_slice = test_client.post(
        f"/api/v1/manufacturing/plans/{plan_id}/print-3d",
        headers=headers,
        json={"printer_profile": "prusa_mk4", "strict_slicer_gcode": True},
    )
    assert strict_slice.status_code == 503
    assert strict_slice.json()["code"] == "SLICER_UNAVAILABLE"

    # 5. Exports (BOM CSV download & Production Markdown saved to Project Vault)
    csv_exp = test_client.post(
        f"/api/v1/manufacturing/plans/{plan_id}/export",
        headers=headers,
        json={"format": "bom_csv", "save_to_project": False},
    )
    assert csv_exp.status_code == 200 and "Price Status" in csv_exp.text

    md_vault = test_client.post(
        f"/api/v1/manufacturing/plans/{plan_id}/export",
        headers=headers,
        json={"format": "documentation_md", "save_to_project": True},
    )
    assert md_vault.status_code == 200 and md_vault.json()["original_filename"].endswith(".md")

    proj_det = test_client.get(f"/api/v1/projects/{proj_id}", headers=headers)
    assert proj_det.status_code == 200
    assert proj_det.json()["bom_summary_json"]["currency"] == "INR"

    # 6. Supplier update/delete, BOM sync, cost overrides & additional exports
    sup_id = ver_sup.json()["id"]
    upd_sup = test_client.patch(
        f"/api/v1/manufacturing/suppliers/{sup_id}",
        headers=headers,
        json={"unit_price": 2.95, "lead_time_days": 3},
    )
    assert upd_sup.status_code == 200 and upd_sup.json()["unit_price"] == 2.95

    synced = test_client.post(f"/api/v1/manufacturing/plans/{plan_id}/sync-suppliers", headers=headers)
    assert synced.status_code == 200
    assert "production_plan" in synced.json()["documentation_json"]

    ovr = test_client.patch(
        f"/api/v1/manufacturing/plans/{plan_id}",
        headers=headers,
        json={
            "cost_overrides": {
                "currency": "EUR",
                "production_quantity": 50,
                "pcb_cost_per_unit": 1.8,
                "packaging_cost_per_unit": 0.9,
            }
        },
    )
    assert ovr.status_code == 200
    assert ovr.json()["cost_breakdown_json"]["currency"] == "EUR"
    assert ovr.json()["cost_breakdown_json"]["production_quantity"] == 50

    json_exp = test_client.post(
        f"/api/v1/manufacturing/plans/{plan_id}/export",
        headers=headers,
        json={"format": "plan_json", "save_to_project": False},
    )
    assert json_exp.status_code == 200 and "cost_breakdown" in json_exp.text

    gcode_exp = test_client.post(
        f"/api/v1/manufacturing/plans/{plan_id}/export",
        headers=headers,
        json={"format": "preview_gcode", "save_to_project": False},
    )
    assert gcode_exp.status_code == 200 and "NOT SLICED BY CURA" in gcode_exp.text

    del_sup = test_client.delete(f"/api/v1/manufacturing/suppliers/{sup_id}", headers=headers)
    assert del_sup.status_code == 204
