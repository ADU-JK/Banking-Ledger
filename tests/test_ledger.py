from decimal import Decimal

import pytest

from app import ledger


def test_to_cents_is_exact():
    assert ledger.to_cents(Decimal("0.10")) == 10
    assert ledger.to_cents(Decimal("250.75")) == 25075


def test_create_account_with_initial_deposit_records_history(conn):
    acc = ledger.create_account(conn, "Asha", 50000)
    assert acc["balance_cents"] == 50000
    history = ledger.list_transactions(conn, acc["id"])
    assert len(history) == 1 and history[0]["type"] == "deposit"


def test_create_account_with_zero_has_no_history(conn):
    acc = ledger.create_account(conn, "Asha")
    assert ledger.list_transactions(conn, acc["id"]) == []


def test_deposit_and_withdraw(conn):
    acc = ledger.create_account(conn, "Asha", 10000)
    ledger.deposit(conn, acc["id"], 2500)
    after = ledger.withdraw(conn, acc["id"], 4000)
    assert after["balance_cents"] == 8500


def test_many_small_deposits_have_no_rounding_error(conn):
    acc = ledger.create_account(conn, "Asha")
    for _ in range(3):
        ledger.deposit(conn, acc["id"], ledger.to_cents(Decimal("0.10")))
    assert ledger.get_account(conn, acc["id"])["balance_cents"] == 30


def test_overdraft_is_rejected_and_balance_unchanged(conn):
    acc = ledger.create_account(conn, "Asha", 1000)
    with pytest.raises(ledger.InsufficientFunds):
        ledger.withdraw(conn, acc["id"], 1001)
    assert ledger.get_account(conn, acc["id"])["balance_cents"] == 1000
    assert len(ledger.list_transactions(conn, acc["id"])) == 1  # only the initial deposit


def test_withdraw_exact_balance_is_allowed(conn):
    acc = ledger.create_account(conn, "Asha", 1000)
    assert ledger.withdraw(conn, acc["id"], 1000)["balance_cents"] == 0


def test_transfer_moves_money_and_records_both_sides(conn):
    a = ledger.create_account(conn, "Asha", 10000)
    b = ledger.create_account(conn, "Ravi", 0)
    result = ledger.transfer(conn, a["id"], b["id"], 3000)
    assert result["from_account"]["balance_cents"] == 7000
    assert result["to_account"]["balance_cents"] == 3000
    assert ledger.list_transactions(conn, a["id"])[-1]["type"] == "transfer_out"
    last_in = ledger.list_transactions(conn, b["id"])[-1]
    assert last_in["type"] == "transfer_in" and last_in["related_account_id"] == a["id"]


def test_transfer_with_insufficient_funds_changes_nothing(conn):
    a = ledger.create_account(conn, "Asha", 1000)
    b = ledger.create_account(conn, "Ravi", 500)
    with pytest.raises(ledger.InsufficientFunds):
        ledger.transfer(conn, a["id"], b["id"], 5000)
    assert ledger.get_account(conn, a["id"])["balance_cents"] == 1000
    assert ledger.get_account(conn, b["id"])["balance_cents"] == 500


def test_transfer_to_same_account_is_rejected(conn):
    a = ledger.create_account(conn, "Asha", 1000)
    with pytest.raises(ledger.InvalidTransfer):
        ledger.transfer(conn, a["id"], a["id"], 100)


def test_transfer_to_missing_account_leaves_source_unchanged(conn):
    a = ledger.create_account(conn, "Asha", 1000)
    with pytest.raises(ledger.AccountNotFound):
        ledger.transfer(conn, a["id"], 999, 100)
    assert ledger.get_account(conn, a["id"])["balance_cents"] == 1000


def test_transfer_is_atomic_when_something_fails_midway(conn, monkeypatch):
    """If the 2nd history record fails, the money movement must be rolled back."""
    a = ledger.create_account(conn, "Asha", 10000)
    b = ledger.create_account(conn, "Ravi", 0)
    real_record = ledger._record
    calls = {"n": 0}

    def flaky_record(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("simulated crash")
        return real_record(*args, **kwargs)

    monkeypatch.setattr(ledger, "_record", flaky_record)
    with pytest.raises(RuntimeError):
        ledger.transfer(conn, a["id"], b["id"], 3000)
    monkeypatch.setattr(ledger, "_record", real_record)

    assert ledger.get_account(conn, a["id"])["balance_cents"] == 10000
    assert ledger.get_account(conn, b["id"])["balance_cents"] == 0
    assert len(ledger.list_transactions(conn, a["id"])) == 1  # still just the opening deposit


def test_history_of_missing_account_raises(conn):
    with pytest.raises(ledger.AccountNotFound):
        ledger.list_transactions(conn, 42)
