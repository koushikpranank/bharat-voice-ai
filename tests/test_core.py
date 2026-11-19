from services.language import LANGUAGES, normalize


def test_readiness_and_auth(client):
    assert client.get("/healthz").status_code == 200
    assert client.get("/v1/me", headers={"Authorization": ""}).status_code == 401
    assert client.get("/v1/me", headers={"Authorization": "Bearer invalid"}).status_code == 401
    assert client.get("/v1/me").json()["tenant_id"] == "a"


def test_five_languages_and_normalization(client):
    locales = {x["language_code"] for x in client.get("/v1/languages").json()}
    assert locales == {"hi-IN", "te-IN", "ta-IN", "kn-IN", "ml-IN"}
    for locale in LANGUAGES:
        assert normalize("  Order  ₹123.45  కిరణ్ ", locale) == "Order ₹123.45 కిరణ్"


def test_metrics_private(client):
    assert client.get("/metrics", headers={"Authorization": ""}).status_code == 401
    assert "bharat_requests_total" in client.get("/metrics").text
