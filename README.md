# Expirivent - Grocery Inventory, Expiration Monitoring & POS

```
grocery_system/
├── requirements.txt
├── backend/                      Django + DRF + SQLite
│   ├── manage.py
│   ├── grocery_project/          settings.py, urls.py, wsgi.py, asgi.py
│   └── inventory/                models, serializers, views, urls, admin, dataset_parser
│       ├── data/expirivent_dataset.txt      <- the store's dataset
│       └── management/commands/  import_expirivent_dataset.py, seed_data.py
└── desktop_app/                  Tkinter client
    ├── main.py  api_client.py  theme.py
    └── login_view.py  stocking_view.py  cashier_view.py
```

## 1. Run the backend
```bash
pip install -r requirements.txt
cd backend
# If you used an earlier version of this project, first delete db.sqlite3 and inventory/migrations/
python manage.py makemigrations inventory
python manage.py migrate
python manage.py seed_data                  # users stock1/123 + cashier1/123, then imports the dataset
python manage.py runserver                  # http://127.0.0.1:8000
```
Load only the dataset (no users) any time, safely repeatable:
`python manage.py import_expirivent_dataset [--file path/to/other_dataset.txt]`

## 2. Run the desktop app (second terminal)
```bash
cd desktop_app
python main.py
```
Other server address: `GROCERY_API_URL=http://192.168.1.10:8000/api python main.py`
Linux needs Tk: `sudo apt install python3-tk`.

## How the data model works
- **Product**: code (SKU), name, category, description, purchase price, selling price, minimum stock.
- **Batch**: batch number, quantity received/remaining, date received, expiration date. **Expiry status is per batch**:
  `EXPIRED` if days < 0, `NEAR_EXPIRY` if 0..7 days, else `FRESH`.
- **Stocking dashboard** lists batches in stock. Add New Stock creates a batch (and the product if the code is new);
  an existing product code auto-fills its details. Dispose / Dispose All Expired zero the batch and log a DISPOSAL.
- **Cashier POS** lists products with their earliest sellable batch. Products whose only stock is expired are blocked
  (error popup); near-expiry shows a caution. Checkout is **FEFO**: stock is taken from the earliest-expiring
  non-expired batches, expired batches are never sold, and every sale is logged per batch.
- **StockMovement** keeps the history (SALE / DISPOSAL / RESTOCK). Dataset `RESTOCK` rows with `-` as batch are
  replenishment *requests* (logged, no stock change).

## API
| Endpoint | Method | Who |
|---|---|---|
| `/api/login/`, `/api/logout/` | POST | anyone / logged in |
| `/api/batches/?status=&search=` | GET | both roles |
| `/api/batches/` (add stock), `/api/batches/<id>/` (PATCH qty/expiry, DELETE) | POST/PATCH/DELETE | stocking |
| `/api/batches/<id>/dispose/`, `/api/batches/dispose-expired/` | POST | stocking |
| `/api/batches/summary/` | GET | both |
| `/api/products/?status=&search=&available=1` | GET | both |
| `/api/checkout/` `{items:[{product_id, quantity}]}` | POST | cashier |

## Notes on the dataset
Its dates are fixed (received late Nov 2026, expiring 2026-11-25 → 2028-11-29), so statuses depend on the day you run it.
On 2 Dec 2026 it gives 4 expired, 11 near-expiry and 21 fresh batches. Dev settings (DEBUG, empty password validators)
are for local use only.
