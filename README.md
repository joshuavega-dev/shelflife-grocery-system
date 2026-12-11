# ShelfLife — Inventory & Cashier POS System

Inventory, batch expiration tracking (FEFO), and Cashier POS system built with Django and Django REST Framework.

## Setup & Running

-open grocery_ system to integrated terminal
- cd .\grocery_system\backend
- .\venv\Scripts\Activate.ps1


  for admin

  - cd ..\desktop_app
  - py main.py





Reset Sequence
cd ..\backend
.\venv\Scripts\Activate.ps1

py -c "import sqlite3; conn = sqlite3.connect('db.sqlite3'); cur = conn.cursor(); cur.execute(\"DELETE FROM sqlite_sequence WHERE name IN ('inventory_user', 'auth_user')\"); conn.commit(); conn.close(); print('Sequence reset done')"


@'
import sqlite3
conn = sqlite3.connect('db.sqlite3')
cur = conn.cursor()
cur.execute("DELETE FROM sqlite_sequence WHERE name IN ('inventory_user', 'auth_user')")
conn.commit()
conn.close()
print("Sequence reset done")
'@ | py -
