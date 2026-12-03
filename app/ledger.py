"""Business logic. Every money movement runs inside ONE database transaction,
so it either fully succeeds or changes nothing.

Money is stored as whole cents (integers), never floats, to avoid rounding bugs
such as 0.1 + 0.2 != 0.3.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal


class LedgerError(Exception):
    """Base class for all ledger problems."""


class AccountNotFound(LedgerError):
    pass


class InsufficientFunds(LedgerError):
    pass


class InvalidTransfer(LedgerError):
    pass


def to_cents(amount: Decimal) -> int:
    return int(amount * 100)


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def transaction(conn):
    """BEGIN IMMEDIATE takes the write lock up front, so two requests can't
    interleave their check-then-update steps."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise


def get_account(conn, account_id):
    row = conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
    if row is None:
        raise AccountNotFound(f"Account {account_id} not found")
    return dict(row)


def _record(conn, account_id, kind, amount_cents, balance_after_cents, related_id=None):
    conn.execute(
        """INSERT INTO transactions
           (account_id, type, amount_cents, balance_after_cents, related_account_id, created_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (account_id, kind, amount_cents, balance_after_cents, related_id, _now()),
    )


def _debit(conn, account, amount_cents):
    """Subtract money, refusing to go below zero. Returns the new balance."""
    cur = conn.execute(
        "UPDATE accounts SET balance_cents = balance_cents - ? WHERE id = ? AND balance_cents >= ?",
        (amount_cents, account["id"], amount_cents),
    )
    if cur.rowcount == 0:
        raise InsufficientFunds(
            f"Account {account['id']} has {account['balance_cents'] / 100:.2f}, "
            f"cannot take out {amount_cents / 100:.2f}"
        )
    return account["balance_cents"] - amount_cents


def _credit(conn, account, amount_cents):
    conn.execute(
        "UPDATE accounts SET balance_cents = balance_cents + ? WHERE id = ?",
        (amount_cents, account["id"]),
    )
    return account["balance_cents"] + amount_cents


def create_account(conn, owner, initial_cents=0):
    with transaction(conn):
        cur = conn.execute(
            "INSERT INTO accounts (owner, balance_cents, created_at) VALUES (?, ?, ?)",
            (owner, initial_cents, _now()),
        )
        account_id = cur.lastrowid
        if initial_cents > 0:
            _record(conn, account_id, "deposit", initial_cents, initial_cents)
    return get_account(conn, account_id)


def list_accounts(conn):
    return [dict(r) for r in conn.execute("SELECT * FROM accounts ORDER BY id")]


def deposit(conn, account_id, amount_cents):
    with transaction(conn):
        account = get_account(conn, account_id)
        new_balance = _credit(conn, account, amount_cents)
        _record(conn, account_id, "deposit", amount_cents, new_balance)
    return get_account(conn, account_id)


def withdraw(conn, account_id, amount_cents):
    with transaction(conn):
        account = get_account(conn, account_id)
        new_balance = _debit(conn, account, amount_cents)
        _record(conn, account_id, "withdrawal", amount_cents, new_balance)
    return get_account(conn, account_id)


def transfer(conn, from_id, to_id, amount_cents):
    if from_id == to_id:
        raise InvalidTransfer("Cannot transfer to the same account")
    with transaction(conn):
        source = get_account(conn, from_id)
        target = get_account(conn, to_id)
        source_balance = _debit(conn, source, amount_cents)
        target_balance = _credit(conn, target, amount_cents)
        _record(conn, from_id, "transfer_out", amount_cents, source_balance, to_id)
        _record(conn, to_id, "transfer_in", amount_cents, target_balance, from_id)
    return {
        "from_account": get_account(conn, from_id),
        "to_account": get_account(conn, to_id),
        "amount_cents": amount_cents,
    }


def list_transactions(conn, account_id):
    get_account(conn, account_id)  # 404 if the account does not exist
    rows = conn.execute(
        "SELECT * FROM transactions WHERE account_id = ? ORDER BY id", (account_id,)
    )
    return [dict(r) for r in rows]
