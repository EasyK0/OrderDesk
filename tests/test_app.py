from orderdesk.app import create_app


def test_compose_endpoint():
    client = create_app().test_client()
    res = client.post("/api/compose", json={"line": "paid trio white 2 weeks"})
    data = res.get_json()
    assert res.status_code == 200
    assert data["parsed"]["colour"] == "White"
    assert "370 PLN" in data["text"]
    assert data["html"].startswith("<p ")


def test_snippet_list_and_index():
    client = create_app().test_client()
    names = [s["name"] for s in client.get("/api/snippets").get_json()["snippets"]]
    assert "transfer" in names and "contact" not in names
    assert b"OrderDesk" in client.get("/").data


def test_triage_endpoint():
    client = create_app().test_client()
    data = client.post(
        "/api/triage", json={"message": "I confirm the order, everything is correct."}
    ).get_json()
    assert data["category"] == "confirmation" and data["commands"] == ["confirmed"]
    spam = client.post("/api/triage", json={"message": "You have won bitcoin, click here"}).get_json()
    assert spam["category"] == "spam" and spam["commands"] == [] and spam["reply_allowed"] is False


def test_endpoints_survive_bad_input():
    client = create_app().test_client()
    assert client.post("/api/compose", data="not json", content_type="text/plain").status_code == 200
    assert client.post("/api/compose", json={"line": ["a", 1], "custom": None}).status_code == 200
    assert client.post("/api/triage", json={"message": 12345}).status_code == 200
    assert client.post("/api/compose", json={"line": "paid " * 100000}).status_code in (200, 413)
