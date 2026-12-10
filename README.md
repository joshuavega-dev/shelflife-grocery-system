# ShelfLife — Inventory & Cashier POS System

Inventory, batch expiration tracking (FEFO), and Cashier POS system built with Django and Django REST Framework.

## Setup & Running

1. Open terminal in backend/:
   cd backend
   python -m venv venv
   .\venv\Scripts\Activate.ps1
2. Install packages:
   pip install django djangorestframework pillow
3. Run migrations & server:
   python manage.py makemigrations
   python manage.py migrate
   python manage.py runserver
4. Open http://127.0.0.1:8000/ in your browser.
