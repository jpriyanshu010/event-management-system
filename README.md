# Event Management System

A complete event booking web application built by **Priyanshu Jha** using
**HTML, CSS, JavaScript, Python Flask and SQL**.

Users can browse and search events, create their own events, book seats
(with capacity checks so events never overbook), and manage their bookings
from a dashboard.

## Features

- Register, login and logout with hashed passwords (Werkzeug) and sessions
- Browse events, search by title, filter by category
  (Tech, Workshop, Cultural, Sports, Seminar, Hackathon)
- Create, edit and delete events (only the creator or an admin can change an event)
- Book seats for an event with:
  - seat capacity check (no overbooking)
  - duplicate booking prevention
- My Bookings page with cancel booking (seats are released)
- Dashboard with counts: total events, upcoming events, total bookings,
  seats filled, your events and your bookings
- Seat availability bar on every event card
- Flash messages and form validation
- 6 seeded sample events and a demo admin account
- Responsive dark UI with mobile menu, live search/filter and confirm dialogs

## Demo account

| Email | Password |
|---|---|
| `admin@example.com` | `admin123` |

You can also register your own account from the Register page.

## Option 1: Quick run (SQLite, no database setup)

The app uses SQLite automatically when MySQL is not configured, so it
runs immediately:

```bash
cd event-management-system
pip install -r requirements.txt
python app.py
```

Then open <http://127.0.0.1:5000> in your browser.

A local `events.db` file is created automatically with the tables,
the demo admin and the 6 sample events.

## Option 2: MySQL mode

1. Make sure MySQL Server is running, then create the database and tables:

   ```bash
   mysql -u root -p < schema.sql
   ```

2. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

3. Set the environment variables and run:

   **Windows (PowerShell)**

   ```powershell
   $env:USE_MYSQL="1"
   $env:DB_HOST="localhost"
   $env:DB_USER="root"
   $env:DB_PASSWORD="your_mysql_password"
   $env:DB_NAME="event_management"
   python app.py
   ```

   **macOS / Linux**

   ```bash
   export USE_MYSQL=1
   export DB_HOST=localhost
   export DB_USER=root
   export DB_PASSWORD=your_mysql_password
   export DB_NAME=event_management
   python app.py
   ```

4. Open <http://127.0.0.1:5000>. On first run the demo admin and the
   6 sample events are seeded into MySQL automatically.

## Project structure

```text
event-management-system/
├── app.py               # Flask app: routes, auth, booking logic, DB layer
├── requirements.txt     # Flask, Werkzeug, mysql-connector-python
├── schema.sql           # MySQL database + tables
├── README.md
├── templates/
│   ├── base.html        # shared layout, navbar, flash messages
│   ├── index.html       # event listing, search and category filter
│   ├── login.html
│   ├── register.html
│   ├── dashboard.html   # stats + events created by you
│   ├── event_form.html  # create / edit event
│   └── my_bookings.html
└── static/
    ├── style.css        # responsive dark design
    └── script.js        # mobile menu, live filter, confirm dialogs
```

## Database tables

- `users` — id, name, email (unique), password_hash, role (`user`/`admin`), created_at
- `events` — id, title, description, category, venue, event_date, event_time,
  capacity, price, created_by (foreign key to users), created_at
- `bookings` — id, user_id, event_id, seats, booked_at,
  with a unique constraint on (`user_id`, `event_id`) to stop duplicate bookings

## How booking safety works

- Before inserting a booking, the app sums already-booked seats for the
  event and rejects the booking if it would exceed the event capacity.
- A unique constraint plus an application check prevent the same user
  from booking the same event twice.
- All SQL queries are parameterized, so user input cannot break or
  inject SQL.
