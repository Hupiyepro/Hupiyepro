from uuid import UUID, uuid4

from sqlalchemy import select

from app.models import AuditLog, City, Region, Role, User
from app.security import hash_password


def create_admin(db_session) -> User:
    admin = User(
        username=f"location-admin-{uuid4().hex[:8]}",
        password_hash=hash_password("Strong-location-admin-password-41"),
        roles=[Role(name="ADMIN_GOVERNMENT", is_super_admin=True)],
    )
    db_session.add(admin)
    db_session.commit()
    return admin


def test_admin_location_management_lists_creates_and_updates_existing_schema_records(
    client,
    db_session,
) -> None:
    assert client.get("/api/v1/admin/locations").status_code == 401
    admin = create_admin(db_session)
    login = client.post(
        "/api/v1/auth/login",
        json={
            "username": admin.username,
            "password": "Strong-location-admin-password-41",
        },
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    initial = client.get("/api/v1/admin/locations", headers=headers)
    created_region = client.post(
        "/api/v1/admin/locations/regions",
        headers=headers,
        json={"name": "Region One"},
    )
    region_id = created_region.json()["id"]
    created_city = client.post(
        "/api/v1/admin/locations/cities",
        headers=headers,
        json={"name": "City One", "region_id": region_id},
    )
    duplicate_city = client.post(
        "/api/v1/admin/locations/cities",
        headers=headers,
        json={"name": "City One", "region_id": region_id},
    )
    updated_region = client.put(
        f"/api/v1/admin/locations/regions/{region_id}",
        headers=headers,
        json={"name": "Updated Region"},
    )
    updated_city = client.put(
        f"/api/v1/admin/locations/cities/{created_city.json()['id']}",
        headers=headers,
        json={"name": "Updated City", "region_id": region_id},
    )
    listed = client.get("/api/v1/admin/locations", headers=headers)

    assert login.status_code == 200
    assert initial.status_code == 200
    assert created_region.status_code == 200
    assert created_city.status_code == 200
    assert duplicate_city.status_code == 409
    assert updated_region.status_code == 200
    assert updated_city.status_code == 200
    assert listed.json()["regions"] == [
        {
            "id": region_id,
            "name": "Updated Region",
            "cities": [{"id": created_city.json()["id"], "name": "Updated City"}],
        }
    ]
    assert db_session.scalar(select(Region).where(Region.id == UUID(region_id))) is not None
    assert db_session.scalar(select(City).where(City.name == "Updated City")) is not None
    assert db_session.scalar(
        select(AuditLog).where(AuditLog.event_type == "admin.location.city_updated")
    ) is not None


def test_admin_location_management_rejects_unknown_region_for_city(client, db_session) -> None:
    admin = create_admin(db_session)
    login = client.post(
        "/api/v1/auth/login",
        json={
            "username": admin.username,
            "password": "Strong-location-admin-password-41",
        },
    )
    response = client.post(
        "/api/v1/admin/locations/cities",
        headers={"Authorization": f"Bearer {login.json()['access_token']}"},
        json={"name": "Orphan City", "region_id": str(uuid4())},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Region not found"
