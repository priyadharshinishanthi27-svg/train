# 🌐 Internet Service Provider Automation System

A small Flask + SQLite web app that automates the day-to-day work of an ISP.

## Features
- **Dashboard** – customers, active subscriptions, open tickets, revenue and unpaid totals
- **Plans & Subscription** – browse plans, sign up customers (first invoice is created automatically)
- **Billing automation** – one click generates this month's invoice for every active subscription (no duplicates); mark invoices paid
- **Technical support** – create and resolve tickets per customer
- **Speed test** – latency + download test between browser and server, history saved
- **Network test** – TCP reachability and response time for Google DNS, Cloudflare DNS, Google, GitHub
- **Train live status** – enter a train number to see station-wise arrival/departure, delays and Plotly charts (`requests` for the API call)

## Tech stack
Python 3.10+, Flask, Flask-SQLAlchemy, SQLite, HTML/CSS/vanilla JS.

## Project structure
```
isp-automation-system/
├── app.py
├── trains.py
├── requirements.txt
├── Procfile
├── LICENSE
├── .gitignore
├── README.md
├── static/style.css
└── templates/
    ├── base.html  dashboard.html  plans.html  subscribe.html
    ├── customers.html  billing.html  support.html
    └── speedtest.html  network.html  train.html
```

## Run locally
```bash
git clone https://github.com/<your-username>/isp-automation-system.git
cd isp-automation-system
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```
Open http://127.0.0.1:5000. The SQLite database and the 4 default plans are created automatically on first run.

## Configuration (environment variables)
| Variable | Purpose | Default |
|---|---|---|
| `SECRET_KEY` | Flask session/flash signing key | `change-me-in-production` |
| `DATABASE_URL` | Database URI | `sqlite:///isp.db` |
| `RAIL_API_URL` | Live-status API URL with `{train_no}` placeholder (optional; demo data if unset) | – |
| `RAIL_API_KEY` | API key for the above | – |
| `RAIL_API_HOST` | RapidAPI host header, if applicable | – |
| `FLASK_DEBUG` | Set to `1` for debug mode | off |

## Deploy
The included `Procfile` works on Render / Railway / Heroku (`gunicorn app:app`). Set `SECRET_KEY` there. Note: GitHub Pages cannot host Flask apps; it only serves static sites.

## Notes
This is a demo project with no login system. Add authentication before using it with real customer data.

## License
MIT
