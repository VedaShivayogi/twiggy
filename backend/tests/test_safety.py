"""Uses tiny made-up TEST FIXTURES, never loaded into the app database."""
import os, tempfile
os.environ["DATABASE_URL"] = "sqlite:///" + tempfile.mkdtemp() + "/t.db"
import pytest
from fastapi.testclient import TestClient
from app import services as sv
from app.db import Dish, Restaurant, Session
from app.main import app

H = {"Accept": "application/json, text/event-stream"}

@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        with Session.begin() as s:
            s.add(Restaurant(id="r", name="T", city="Bengaluru", cuisine="x", rating=4,
                             is_open=True, prep_minutes=10, distance_km=2))
            s.flush()
            for i, a, price in [("ok", [], 100), ("nut", ["peanut"], 100),
                                ("unknown", None, 100), ("big", [], 2500)]:
                s.add(Dish(id=i, restaurant_id="r", name=i, price=price,
                           is_veg=True, is_jain=None, allergens=a))
        yield c

def make(c, diet="veg"):
    t = c.post("/api/eval/token", json={"diet": diet, "allergens": ["peanuts"],
               "city": "Bengaluru", "budget": 500}).json()["token"]
    return t, sv.user_id(t)

@pytest.mark.parametrize("diet,dish", [("veg", "nut"), ("veg", "unknown"), ("jain", "ok")])
def test_unsafe_dish_blocked(client, diet, dish):
    with pytest.raises(sv.Rejected):
        sv.add_to_cart(make(client, diet)[1], dish, 1)

def test_confirmation_single_use_and_user_specific(client):
    a, b = make(client)[1], make(client)[1]
    sv.add_to_cart(a, "ok", 2)
    cid = sv.preview_order(a)["confirmation_id"]
    for who, c in [(a, "fake"), (b, cid)]:
        with pytest.raises(sv.Rejected):
            sv.place_order(who, c)
    order = sv.place_order(a, cid)
    with pytest.raises(sv.Rejected):
        sv.place_order(a, cid)
    with pytest.raises(sv.Rejected):
        sv.track_order(b, order["order_id"])

def test_high_value(client):
    a = make(client)[1]
    sv.add_to_cart(a, "big", 1)
    cid = sv.preview_order(a)["confirmation_id"]
    with pytest.raises(sv.Rejected):
        sv.place_order(a, cid)
    assert sv.place_order(a, cid, True)["status"] == "PLACED"

def test_mcp_over_http(client):
    def rpc(token, method, params):
        return client.post("/mcp", headers={**H, "Authorization": f"Bearer {token}"},
                           json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    token = make(client)[0]
    assert rpc("bad", "tools/list", {}).status_code == 401
    assert len(rpc(token, "tools/list", {}).json()["result"]["tools"]) == 8
    r = rpc(token, "tools/call", {"name": "add_to_cart", "arguments": {"dish_id": "ok"}})
    assert r.json()["result"]["structuredContent"]["total"] == 100
