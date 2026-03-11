# Hotel & Restaurant Management (Flask + SQLite)

Modern, responsive demo website with:

- Room listing + booking form + booking receipt (print + QR pay)
- Restaurant menu + cart + billing + printable bill (QR pay)
- Admin panel: manage rooms/menu, view bookings/orders, sales reports

## Run locally (Windows)

1. Create venv and install dependencies:

```bash
python -m venv .venv
.venv\\Scripts\\activate
pip install -r requirements.txt
```

2. Start the server:

```bash
python app.py
```

3. Open:

- Customer site: `http://127.0.0.1:5000/`
- Admin panel: `http://127.0.0.1:5000/admin`

## Notes

- Data is stored in `hotel.db` (SQLite) and auto-created on first run.
- Demo admin has **no login** (can be added if you want).
- To customize QR payment target, set environment variables:
  - `PAYEE_NAME`
  - `PAYEE_UPI_ID`
  - `SECRET_KEY`

