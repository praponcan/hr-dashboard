# LSC Display — Pixoo64 HR Dashboard

Real-time employee clock-in statistics on a [Pixoo64](https://divoom.com/products/pixoo-64) LED display.

![Python](https://img.shields.io/badge/python-3.10+-blue)

## Screens

The display rotates through 4 screens:

| # | Screen | Description |
|---|--------|-------------|
| 1 | **Clock-In** | Today's stats — on-time, late, leave, absent |
| 2 | **First In** | Top 5 earliest arrivals with medal colors |
| 3 | **Weekly** | Mon–Fri stacked bar chart (on-time vs late) |
| 4 | **Attendance** | Ring gauge showing clock-in percentage |

## Requirements

- Python 3.10+
- [Pixoo64](https://divoom.com/products/pixoo-64) device on the same network
- PostgreSQL database with `users` and `clock_ins` tables

### Database schema

```sql
CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    first_name VARCHAR(100) NOT NULL
);

CREATE TABLE clock_ins (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id),
    date DATE NOT NULL,
    clock_in_time TIMESTAMP NOT NULL,
    status VARCHAR(20) NOT NULL  -- 'on_time', 'late', 'leave'
);
```

## Setup

```bash
# Clone
git clone https://github.com/<your-username>/lsc-display.git
cd lsc-display

# Install dependencies
pip install -r requirements.txt

# Configure
cp .env.example .env
# Edit .env with your DATABASE_URL and PIXOO_IP
```

## Usage

```bash
# Run with real device
python main.py

# Run with tkinter simulator (no device needed)
python main.py --simulated

# Options
python main.py --ip 192.168.1.50      # override device IP
python main.py --brightness 60        # set brightness 0-100
python main.py --dwell 15             # seconds per screen
```

## Run as a service (Ubuntu)

```bash
chmod +x install.sh
./install.sh
```

This creates a systemd service that starts on boot and auto-restarts on failure.

```bash
sudo systemctl status  lsc-display   # check status
sudo journalctl -u lsc-display -f    # live logs
sudo systemctl restart lsc-display   # restart
sudo systemctl stop    lsc-display   # stop
```

## License

MIT
