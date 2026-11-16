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
