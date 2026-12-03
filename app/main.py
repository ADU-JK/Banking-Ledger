"""Mini Banking Ledger - REST API built with FastAPI."""
from contextlib import asynccontextmanager
from decimal import Decimal

from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import database, ledger


@asynccontextmanager
async def lifespan(app):
    database.init_db()
    yield


app = FastAPI(title="Mini Banking Ledger", lifespan=lifespan)

Money = Decimal  # amounts arrive as decimals like 250.75, never floats


# ---------- Request models ----------
class AccountIn(BaseModel):
    owner: str = Field(min_length=1)
    initial_deposit: Money = Field(default=Decimal("0"), ge=0, decimal_places=2, max_digits=12)


class AmountIn(BaseModel):
    amount: Money = Field(gt=0, decimal_places=2, max_digits=12)


class TransferIn(BaseModel):
    from_account: int
    to_account: int
    amount: Money = Field(gt=0, decimal_places=2, max_digits=12)


# ---------- Turn ledger errors into proper HTTP responses ----------
def _error(status):
    async def handler(request, exc):
        return JSONResponse(status_code=status, content={"detail": str(exc)})
    return handler


app.add_exception_handler(ledger.AccountNotFound, _error(404))
app.add_exception_handler(ledger.InsufficientFunds, _error(409))
app.add_exception_handler(ledger.InvalidTransfer, _error(422))


# ---------- Output formatting ----------
def account_view(acc):
    return {
        "id": acc["id"],
        "owner": acc["owner"],
        "balance": acc["balance_cents"] / 100,
        "created_at": acc["created_at"],
    }


def transaction_view(t):
    return {
        "id": t["id"],
        "type": t["type"],
        "amount": t["amount_cents"] / 100,
        "balance_after": t["balance_after_cents"] / 100,
        "related_account_id": t["related_account_id"],
        "created_at": t["created_at"],
    }


# ---------- Endpoints ----------
@app.post("/accounts", status_code=201)
def create_account(body: AccountIn, db=Depends(database.get_db)):
    acc = ledger.create_account(db, body.owner, ledger.to_cents(body.initial_deposit))
    return account_view(acc)


@app.get("/accounts")
def list_accounts(db=Depends(database.get_db)):
    return [account_view(a) for a in ledger.list_accounts(db)]


@app.get("/accounts/{account_id}")
def read_account(account_id: int, db=Depends(database.get_db)):
    return account_view(ledger.get_account(db, account_id))


@app.post("/accounts/{account_id}/deposit")
def deposit(account_id: int, body: AmountIn, db=Depends(database.get_db)):
    return account_view(ledger.deposit(db, account_id, ledger.to_cents(body.amount)))


@app.post("/accounts/{account_id}/withdraw")
def withdraw(account_id: int, body: AmountIn, db=Depends(database.get_db)):
    return account_view(ledger.withdraw(db, account_id, ledger.to_cents(body.amount)))


@app.post("/transfers", status_code=201)
def transfer(body: TransferIn, db=Depends(database.get_db)):
    result = ledger.transfer(
        db, body.from_account, body.to_account, ledger.to_cents(body.amount)
    )
    return {
        "amount": result["amount_cents"] / 100,
        "from_account": account_view(result["from_account"]),
        "to_account": account_view(result["to_account"]),
    }


@app.get("/accounts/{account_id}/transactions")
def transactions(account_id: int, db=Depends(database.get_db)):
    return [transaction_view(t) for t in ledger.list_transactions(db, account_id)]
