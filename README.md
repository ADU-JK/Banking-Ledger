# Mini Banking Ledger

A backend REST API that manages bank accounts, deposits, withdrawals and transfers. Money movements are **atomic** (all-or-nothing), overdrafts are blocked, and every account keeps a full transaction history.

<!-- Add a screenshot after you run it: ![API docs](screenshot.png) -->

## Features
- Create accounts (with an optional opening deposit)
- Deposit, withdraw, and transfer between accounts
- **Atomic transfers:** if any step fails, both accounts are left unchanged (database transaction with rollback)
- **Overdraft protection:** a balance can never go below zero
- **Exact money handling:** amounts are stored as integer cents, not floats, so there are no rounding errors
- Full transaction history per account, including the balance after each transaction
- Clear HTTP errors: `404` unknown account, `409` insufficient funds, `422` invalid input
- Interactive API docs at `/docs`
- Automated tests (`pytest`), including a test that simulates a crash in the middle of a transfer

## Tech stack
Python, FastAPI, SQLite, Pydantic, pytest

## Project structure
```
banking-ledger/
├── app/
│   ├── main.py        # API endpoints and error handling
│   ├── ledger.py      # business logic (transactions, deposits, transfers)
│   └── database.py    # SQLite tables and connection
└── tests/
    ├── test_ledger.py # logic tests
    └── test_api.py    # endpoint tests
```

## Design decisions
- **Integer cents:** `0.1 + 0.2` is not exactly `0.3` in floating point, so money is stored as whole cents.
- **One database transaction per operation:** a transfer debits one account, credits another and writes two history rows. `BEGIN IMMEDIATE ... COMMIT` makes these succeed or fail together.
- **Guarded debit:** the SQL `UPDATE ... WHERE balance_cents >= amount` makes the overdraft check and the update a single step, so two simultaneous withdrawals cannot both pass the check.
- **Database CHECK constraints:** a second line of defense (`balance_cents >= 0`, positive amounts, valid transaction types).

## How to run
```bash
git clone https://github.com/ADU-JK/banking-ledger.git
cd banking-ledger
python -m venv .venv
# Windows: .venv\Scripts\activate    Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```
Open http://127.0.0.1:8000/docs and try the endpoints.

## Run the tests
```bash
pytest
```

## Endpoints
| Method | Path | What it does |
|---|---|---|
| POST / GET | `/accounts` | create / list accounts |
| GET | `/accounts/{id}` | read one account |
| POST | `/accounts/{id}/deposit` | add money |
| POST | `/accounts/{id}/withdraw` | take money out (409 if not enough) |
| POST | `/transfers` | move money between two accounts |
| GET | `/accounts/{id}/transactions` | transaction history |

## Future improvements
- User login and per-user account ownership
- Transfer limits and daily caps
- Export statements as PDF
