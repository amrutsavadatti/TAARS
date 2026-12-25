from fastapi.testclient import TestClient

from app.main import app


def test_app_starts_and_health_responds():
    # The "with" block runs the app's startup and shutdown.
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
