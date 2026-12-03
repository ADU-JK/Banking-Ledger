def new_account(client, owner, initial=0):
    return client.post("/accounts", json={"owner": owner, "initial_deposit": initial}).json()


def test_create_and_read_account(client):
    acc = new_account(client, "Asha", 500.50)
    assert acc["balance"] == 500.50
    assert client.get(f"/accounts/{acc['id']}").json()["owner"] == "Asha"
    assert len(client.get("/accounts").json()) == 1


def test_deposit_and_withdraw(client):
    acc = new_account(client, "Asha", 100)
    r = client.post(f"/accounts/{acc['id']}/deposit", json={"amount": 25.25})
    assert r.json()["balance"] == 125.25
    r = client.post(f"/accounts/{acc['id']}/withdraw", json={"amount": 25.25})
    assert r.json()["balance"] == 100


def test_overdraft_returns_409(client):
    acc = new_account(client, "Asha", 100)
    r = client.post(f"/accounts/{acc['id']}/withdraw", json={"amount": 100.01})
    assert r.status_code == 409
    assert client.get(f"/accounts/{acc['id']}").json()["balance"] == 100


def test_transfer_success(client):
    a = new_account(client, "Asha", 1000)
    b = new_account(client, "Ravi", 0)
    r = client.post("/transfers", json={"from_account": a["id"], "to_account": b["id"], "amount": 250})
    assert r.status_code == 201
    assert r.json()["from_account"]["balance"] == 750
    assert r.json()["to_account"]["balance"] == 250


def test_transfer_insufficient_funds_returns_409_and_changes_nothing(client):
    a = new_account(client, "Asha", 100)
    b = new_account(client, "Ravi", 0)
    r = client.post("/transfers", json={"from_account": a["id"], "to_account": b["id"], "amount": 500})
    assert r.status_code == 409
    assert client.get(f"/accounts/{a['id']}").json()["balance"] == 100
    assert client.get(f"/accounts/{b['id']}").json()["balance"] == 0


def test_transfer_to_same_account_returns_422(client):
    a = new_account(client, "Asha", 100)
    r = client.post("/transfers", json={"from_account": a["id"], "to_account": a["id"], "amount": 10})
    assert r.status_code == 422


def test_unknown_account_returns_404(client):
    assert client.get("/accounts/999").status_code == 404
    assert client.post("/accounts/999/deposit", json={"amount": 10}).status_code == 404
    assert client.get("/accounts/999/transactions").status_code == 404


def test_invalid_amounts_return_422(client):
    acc = new_account(client, "Asha", 100)
    for bad in (-5, 0, 10.123):
        r = client.post(f"/accounts/{acc['id']}/deposit", json={"amount": bad})
        assert r.status_code == 422


def test_transaction_history(client):
    a = new_account(client, "Asha", 1000)
    b = new_account(client, "Ravi", 0)
    client.post(f"/accounts/{a['id']}/withdraw", json={"amount": 100})
    client.post("/transfers", json={"from_account": a["id"], "to_account": b["id"], "amount": 200})
    history = client.get(f"/accounts/{a['id']}/transactions").json()
    assert [t["type"] for t in history] == ["deposit", "withdrawal", "transfer_out"]
    assert history[-1]["balance_after"] == 700
    assert history[-1]["related_account_id"] == b["id"]
