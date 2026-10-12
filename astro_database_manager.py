import sqlite3
import os
import json
import csv
import re
from datetime import datetime, timedelta

# =============================================================================
# PERMANENT LIFETIME CLOUD DATABASE CONFIG (NEON POSTGRESQL - EXPIRES: NEVER)
# =============================================================================
NEON_LIFETIME_POSTGRES = "postgresql://neondb_owner:npg_nfBSr0TPY6vd@ep-young-credit-b4lcazzy-pooler.c-6.us-east-2.aws.neon.tech/ssl_astro_engine?sslmode=require"

DATABASE_URL = os.environ.get("DATABASE_URL") or NEON_LIFETIME_POSTGRES
if DATABASE_URL and DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

try:
    import psycopg2
    import psycopg2.extras
    HAS_POSTGRES = True
except ImportError:
    HAS_POSTGRES = False

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_DIR = os.path.join(BASE_DIR, "database")
os.makedirs(DB_DIR, exist_ok=True)
DB_PATH = os.path.join(DB_DIR, "astro_master.db")

class AstroDatabaseManager:
    def __init__(self, db_path=DB_PATH, db_url=None):
        self.db_path = db_path
        self.db_url = db_url or DATABASE_URL
        self.is_postgres = False

        if HAS_POSTGRES and self.db_url:
            try:
                test_conn = psycopg2.connect(self.db_url, connect_timeout=5)
                test_conn.close()
                self.is_postgres = True
                print("[DB] Connected to Neon PostgreSQL Cloud Database: ssl_astro_engine (Permanent Lifetime)")
            except Exception as e:
                print(f"[DB Warning] Could not connect to PostgreSQL ({e}). Falling back to SQLite.")
                self.is_postgres = False
        else:
            print("[DB] Running in SQLite local mode.")

        self.init_db()

    def get_connection(self):
        if self.is_postgres:
            conn = psycopg2.connect(self.db_url)
            conn.autocommit = True
            return conn
        else:
            conn = sqlite3.connect(self.db_path)
            conn.row_factory = sqlite3.Row
            return conn

    def get_cursor(self, conn):
        if self.is_postgres:
            return conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        else:
            return conn.cursor()

    def _format_sql(self, sql):
        if self.is_postgres:
            return sql.replace('?', '%s')
        return sql

    def init_db(self):
        conn = self.get_connection()
        try:
            cursor = self.get_cursor(conn)
            if self.is_postgres:
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS clients (
                        id SERIAL PRIMARY KEY,
                        name TEXT NOT NULL,
                        phone TEXT NOT NULL UNIQUE,
                        start_date TEXT NOT NULL,
                        end_date TEXT NOT NULL,
                        status TEXT DEFAULT 'ACTIVE',
                        active_session_token TEXT,
                        last_active TIMESTAMP,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    );
                ''')
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS daily_records (
                        date_str TEXT NOT NULL,
                        instrument TEXT NOT NULL,
                        title TEXT,
                        sub TEXT,
                        grade TEXT,
                        nakshatra TEXT,
                        pada TEXT,
                        volatility TEXT,
                        degree TEXT,
                        sessions_json TEXT,
                        PRIMARY KEY (date_str, instrument)
                    );
                ''')
            else:
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS clients (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        name TEXT NOT NULL,
                        phone TEXT NOT NULL UNIQUE,
                        start_date TEXT NOT NULL,
                        end_date TEXT NOT NULL,
                        status TEXT DEFAULT 'ACTIVE',
                        active_session_token TEXT,
                        last_active TIMESTAMP,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    );
                ''')
                try:
                    cursor.execute("ALTER TABLE clients ADD COLUMN active_session_token TEXT")
                except Exception:
                    pass
                try:
                    cursor.execute("ALTER TABLE clients ADD COLUMN last_active TIMESTAMP")
                except Exception:
                    pass
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS daily_records (
                        date_str TEXT NOT NULL,
                        instrument TEXT NOT NULL,
                        title TEXT,
                        sub TEXT,
                        grade TEXT,
                        nakshatra TEXT,
                        pada TEXT,
                        volatility TEXT,
                        degree TEXT,
                        sessions_json TEXT,
                        PRIMARY KEY (date_str, instrument)
                    );
                ''')
                conn.commit()

                # Seed default clients if empty in local sqlite
                cursor.execute("SELECT COUNT(*) FROM clients")
                if cursor.fetchone()[0] == 0:
                    default_clients = [
                        ('Rahul Sharma', '9876543210', '2026-09-01', '2026-10-01', 'ACTIVE'),
                        ('Amit Patel', '9812345678', '2026-08-15', '2026-11-15', 'ACTIVE'),
                        ('Vikas Kumar', '9711223344', '2026-08-01', '2026-09-01', 'EXPIRED')
                    ]
                    cursor.executemany('''
                        INSERT INTO clients (name, phone, start_date, end_date, status)
                        VALUES (?, ?, ?, ?, ?)
                    ''', default_clients)
                    conn.commit()
        finally:
            conn.close()

    # --- CLIENT MANAGEMENT METHODS ---
    def get_all_clients(self):
        today = datetime.now().date()

        def safe_parse_date(d_str):
            if not d_str:
                return today
            try:
                return datetime.strptime(str(d_str).strip(), '%Y-%m-%d').date()
            except Exception:
                pass
            parts = re.split(r'[\.\/\-]', str(d_str).strip())
            if len(parts) == 3:
                p1, p2, p3 = parts[0].zfill(2), parts[1].zfill(2), parts[2]
                try:
                    if len(p3) == 4:
                        return datetime.strptime(f"{p3}-{p2}-{p1}", '%Y-%m-%d').date()
                    elif len(p1) == 4:
                        return datetime.strptime(f"{p1}-{p2}-{p3}", '%Y-%m-%d').date()
                except Exception:
                    pass
            return today

        conn = self.get_connection()
        try:
            cursor = self.get_cursor(conn)
            cursor.execute("SELECT * FROM clients ORDER BY id ASC")
            rows = cursor.fetchall()

            clients = []
            for r in rows:
                c = dict(r)
                if isinstance(c.get('created_at'), datetime):
                    c['created_at'] = c['created_at'].strftime('%Y-%m-%d %H:%M:%S')
                if isinstance(c.get('last_active'), datetime):
                    c['last_active'] = c['last_active'].strftime('%Y-%m-%d %H:%M:%S')

                start = safe_parse_date(c.get('start_date'))
                end = safe_parse_date(c.get('end_date'))

                c['start_date'] = start.strftime('%Y-%m-%d')
                c['end_date'] = end.strftime('%Y-%m-%d')

                total_duration = max(1, (end - start).days)
                days_used = max(0, (today - start).days)
                days_remaining = (end - today).days

                if days_remaining <= 0 and c.get('status') != 'BLOCKED':
                    c['status'] = 'EXPIRED'
                elif c.get('status') != 'BLOCKED':
                    c['status'] = 'ACTIVE'

                c['total_duration'] = total_duration
                c['days_used'] = days_used
                c['days_remaining'] = days_remaining
                clients.append(c)

            return clients
        finally:
            conn.close()

    def add_client(self, name, phone, start_date, end_date, update_if_exists=False):
        conn = self.get_connection()
        try:
            cursor = self.get_cursor(conn)
            if self.is_postgres:
                if update_if_exists:
                    cursor.execute('''
                        INSERT INTO clients (name, phone, start_date, end_date, status)
                        VALUES (%s, %s, %s, %s, 'ACTIVE')
                        ON CONFLICT (phone) DO UPDATE SET
                            name = EXCLUDED.name,
                            start_date = EXCLUDED.start_date,
                            end_date = EXCLUDED.end_date,
                            status = 'ACTIVE'
                    ''', (name, phone, start_date, end_date))
                    return {"success": True, "message": f"Client {name} added/updated successfully!", "updated": True}
                else:
                    try:
                        cursor.execute('''
                            INSERT INTO clients (name, phone, start_date, end_date, status)
                            VALUES (%s, %s, %s, %s, 'ACTIVE')
                        ''', (name, phone, start_date, end_date))
                        return {"success": True, "message": f"Client {name} added successfully!"}
                    except Exception as err:
                        if "unique" in str(err).lower() or "conflict" in str(err).lower():
                            return {"success": False, "message": f"Phone number {phone} is already registered!"}
                        raise err
            else:
                try:
                    cursor.execute('''
                        INSERT INTO clients (name, phone, start_date, end_date, status)
                        VALUES (?, ?, ?, ?, 'ACTIVE')
                    ''', (name, phone, start_date, end_date))
                    conn.commit()
                    return {"success": True, "message": f"Client {name} added successfully!"}
                except sqlite3.IntegrityError:
                    if update_if_exists:
                        cursor.execute('''
                            UPDATE clients
                            SET name = ?, start_date = ?, end_date = ?, status = 'ACTIVE'
                            WHERE phone = ?
                        ''', (name, start_date, end_date, phone))
                        conn.commit()
                        return {"success": True, "message": f"Client {name} updated successfully!", "updated": True}
                    return {"success": False, "message": f"Phone number {phone} is already registered!"}
        finally:
            conn.close()

    def extend_client(self, client_id, days=30):
        conn = self.get_connection()
        try:
            cursor = self.get_cursor(conn)
            cursor.execute(self._format_sql("SELECT end_date FROM clients WHERE id = ?"), (client_id,))
            row = cursor.fetchone()
            if not row:
                return {"success": False, "message": "Client not found"}

            end_val = row['end_date'] if isinstance(row, dict) else row[0]
            current_end = datetime.strptime(str(end_val).strip(), '%Y-%m-%d').date()
            new_end = current_end + timedelta(days=days)
            new_end_str = new_end.strftime('%Y-%m-%d')

            cursor.execute(self._format_sql('''
                UPDATE clients 
                SET end_date = ?, status = 'ACTIVE' 
                WHERE id = ?
            '''), (new_end_str, client_id))
            if not self.is_postgres:
                conn.commit()
            return {"success": True, "message": f"Extended access by {days} days until {new_end_str}!"}
        finally:
            conn.close()

    def block_client(self, client_id):
        today_str = datetime.now().strftime('%Y-%m-%d')
        conn = self.get_connection()
        try:
            cursor = self.get_cursor(conn)
            cursor.execute(self._format_sql('''
                UPDATE clients 
                SET end_date = ?, status = 'BLOCKED' 
                WHERE id = ?
            '''), (today_str, client_id))
            if not self.is_postgres:
                conn.commit()
            return {"success": True, "message": "Client blocked successfully!"}
        finally:
            conn.close()

    def delete_client(self, client_id):
        conn = self.get_connection()
        try:
            cursor = self.get_cursor(conn)
            cursor.execute(self._format_sql("DELETE FROM clients WHERE id = ?"), (client_id,))
            if not self.is_postgres:
                conn.commit()
            return {"success": True, "message": "Subscriber removed and deleted from Database successfully!"}
        finally:
            conn.close()

    def unlock_client_device(self, client_id):
        conn = self.get_connection()
        try:
            cursor = self.get_cursor(conn)
            cursor.execute(self._format_sql("UPDATE clients SET active_session_token = NULL WHERE id = ?"), (client_id,))
            if not self.is_postgres:
                conn.commit()
            return {"success": True, "message": "Subscriber device lock reset successfully! User can now login on a new device."}
        finally:
            conn.close()

    def sync_clients_from_google_sheet_url(self, google_sheet_url):
        import urllib.request, io

        url = str(google_sheet_url or '').strip()
        if not url:
            return {"success": False, "message": "Google Sheet URL is empty."}

        if "/edit" in url or "/view" in url:
            url = re.sub(r'/edit.*$', '/export?format=csv', url)
            url = re.sub(r'/view.*$', '/export?format=csv', url)
        elif not url.endswith('/export?format=csv'):
            if 'export?format=csv' not in url:
                if url.endswith('/'):
                    url += 'export?format=csv'
                else:
                    url += '/export?format=csv'

        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'})
            with urllib.request.urlopen(req, timeout=15) as resp:
                csv_bytes = resp.read()
                csv_text = csv_bytes.decode('utf-8', errors='ignore')
        except Exception as e:
            return {"success": False, "message": f"Failed to fetch Google Sheet: {e}. Please ensure the Google Sheet is shared with 'Anyone with the link can view'."}

        f = io.StringIO(csv_text)
        reader = csv.reader(f)
        rows = list(reader)
        if not rows:
            return {"success": False, "message": "Google Sheet is empty."}

        headers = [str(h).strip().lower() for h in rows[0]]
        name_idx, phone_idx, start_idx, end_idx = -1, -1, -1, -1

        for idx, h in enumerate(headers):
            if any(k in h for k in ['phone', 'mobile', 'number', 'cell', 'contact']):
                phone_idx = idx
            elif any(k in h for k in ['name', 'client', 'subscriber', 'customer']):
                name_idx = idx
            elif any(k in h for k in ['start', 'from', 'begin']):
                start_idx = idx
            elif any(k in h for k in ['end', 'expir', 'expire', 'until', 'validity', 'valid']) or h == 'to':
                end_idx = idx

        if phone_idx == -1:
            name_idx, phone_idx = 0, 1

        added_count = 0
        updated_count = 0

        def norm_date(d_str, fallback_days=0):
            if not d_str:
                d = datetime.now() + timedelta(days=fallback_days)
                return d.strftime('%Y-%m-%d')
            d_str = d_str.strip().split(' ')[0]
            for fmt in ('%Y-%m-%d', '%d-%m-%Y', '%d/%m/%Y', '%Y/%m/%d', '%d.%m.%Y'):
                try:
                    return datetime.strptime(d_str, fmt).strftime('%Y-%m-%d')
                except ValueError:
                    pass
            return d_str

        for r in rows[1:]:
            if not r or len(r) <= max(phone_idx, name_idx):
                continue
            raw_name = r[name_idx].strip() if name_idx < len(r) else ""
            raw_phone = re.sub(r'\D', '', r[phone_idx]) if phone_idx < len(r) else ""
            if len(raw_phone) > 10:
                raw_phone = raw_phone[-10:]
            if len(raw_phone) < 10:
                continue

            raw_start = r[start_idx].strip() if start_idx != -1 and start_idx < len(r) else ""
            raw_end = r[end_idx].strip() if end_idx != -1 and end_idx < len(r) else ""

            s_date = norm_date(raw_start, 0)
            e_date = norm_date(raw_end, 30)
            c_name = raw_name if raw_name else f"Subscriber {raw_phone[-4:]}"

            res = self.add_client(c_name, raw_phone, s_date, e_date, update_if_exists=True)
            if res.get("updated"):
                updated_count += 1
            elif res.get("success"):
                added_count += 1

        return {
            "success": True, 
            "message": f"⚡ 24/7 Google Sheet Synced! Added {added_count} new & updated {updated_count} subscribers successfully."
        }

    def logout_client(self, phone, session_token=None):
        conn = self.get_connection()
        try:
            cursor = self.get_cursor(conn)
            if session_token:
                cursor.execute(self._format_sql("UPDATE clients SET active_session_token = NULL WHERE phone = ? AND active_session_token = ?"), (phone.strip(), session_token))
            else:
                cursor.execute(self._format_sql("UPDATE clients SET active_session_token = NULL WHERE phone = ?"), (phone.strip(),))
            if not self.is_postgres:
                conn.commit()
            return {"success": True, "message": "Logged out successfully."}
        finally:
            conn.close()

    def check_client_access(self, phone, session_token=None, is_login=False):
        import uuid
        today = datetime.now().date()
        now_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

        conn = self.get_connection()
        try:
            cursor = self.get_cursor(conn)
            cursor.execute(self._format_sql("SELECT * FROM clients WHERE phone = ?"), (phone.strip(),))
            row = cursor.fetchone()
            if not row:
                return {"has_access": False, "reason": "Phone number not registered. Contact Admin for subscription."}

            c = dict(row)
            if isinstance(c.get('created_at'), datetime):
                c['created_at'] = c['created_at'].strftime('%Y-%m-%d %H:%M:%S')
            if isinstance(c.get('last_active'), datetime):
                c['last_active'] = c['last_active'].strftime('%Y-%m-%d %H:%M:%S')

            end = datetime.strptime(str(c['end_date']).strip(), '%Y-%m-%d').date()
            days_remaining = (end - today).days

            if c.get('status') == 'BLOCKED' or days_remaining <= 0:
                return {"has_access": False, "client": c, "reason": f"Subscription Expired on {c['end_date']}. Contact Admin to renew."}

            active_token = c.get('active_session_token')

            if is_login:
                new_token = f"sess_{uuid.uuid4().hex[:16]}"
                cursor.execute(self._format_sql("UPDATE clients SET active_session_token = ?, last_active = ? WHERE id = ?"), (new_token, now_str, c['id']))
                if not self.is_postgres:
                    conn.commit()
                c['active_session_token'] = new_token
                return {"has_access": True, "client": c, "days_remaining": days_remaining, "session_token": new_token}

            if active_token and active_token.strip():
                if session_token and session_token.strip() == active_token.strip():
                    cursor.execute(self._format_sql("UPDATE clients SET last_active = ? WHERE id = ?"), (now_str, c['id']))
                    if not self.is_postgres:
                        conn.commit()
                    return {"has_access": True, "client": c, "days_remaining": days_remaining, "session_token": active_token}
                elif not session_token or not session_token.strip():
                    cursor.execute(self._format_sql("UPDATE clients SET last_active = ? WHERE id = ?"), (now_str, c['id']))
                    if not self.is_postgres:
                        conn.commit()
                    return {"has_access": True, "client": c, "days_remaining": days_remaining, "session_token": active_token}
                else:
                    return {
                        "has_access": False, 
                        "error": "device_locked", 
                        "reason": "❌ Logged in on another device! Please login again with password to claim this device."
                    }

            new_token = f"sess_{uuid.uuid4().hex[:16]}"
            cursor.execute(self._format_sql("UPDATE clients SET active_session_token = ?, last_active = ? WHERE id = ?"), (new_token, now_str, c['id']))
            if not self.is_postgres:
                conn.commit()
            c['active_session_token'] = new_token
            return {"has_access": True, "client": c, "days_remaining": days_remaining, "session_token": new_token}
        finally:
            conn.close()

    def export_clients_csv(self, output_path=None):
        if not output_path:
            output_path = os.path.join(r"C:\Users\welcome\Desktop", "astro_clients_backup.csv")

        clients = self.get_all_clients()
        with open(output_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(['ID', 'Name', 'Phone', 'Start Date', 'End Date', 'Status', 'Days Used', 'Days Remaining', 'Total Duration'])
            for c in clients:
                writer.writerow([c['id'], c['name'], c['phone'], c['start_date'], c['end_date'], c['status'], c['days_used'], c['days_remaining'], c['total_duration']])
        return output_path

    def import_clients_from_file(self, file_path):
        import pandas as pd
        added_count = 0
        updated_count = 0
        skipped_count = 0
        try:
            if file_path.endswith('.csv'):
                df = pd.read_csv(file_path)
            else:
                df = pd.read_excel(file_path)

            df.columns = [str(col).strip().lower().replace(' ', '_') for col in df.columns]

            name_col = next((c for c in df.columns if any(k in c for k in ['name', 'client', 'subscriber', 'customer'])), None)
            phone_col = next((c for c in df.columns if any(k in c for k in ['phone', 'mobile', 'number', 'cell'])), None)
            start_col = next((c for c in df.columns if any(k in c for k in ['start', 'from', 'begin'])), None)
            end_col = next((c for c in df.columns if any(k in c for k in ['end', 'expiry', 'expire', 'until', 'validity', 'valid']) or c == 'to'), None)

            today_str = datetime.now().strftime('%Y-%m-%d')
            default_end_str = (datetime.now() + timedelta(days=30)).strftime('%Y-%m-%d')

            def parse_phone(val):
                if pd.isna(val): return ''
                try:
                    num_int = int(round(float(val)))
                    phone_str = str(num_int)
                except Exception:
                    phone_str = str(val)
                phone_str = ''.join(filter(str.isdigit, phone_str))
                if len(phone_str) > 10:
                    phone_str = phone_str[-10:]
                return phone_str if len(phone_str) == 10 else ''

            def parse_date(val, fallback_str):
                if pd.isna(val): return fallback_str
                val_str = str(val).strip().split(' ')[0]
                try:
                    dt = pd.to_datetime(val_str, dayfirst=True)
                    return dt.strftime('%Y-%m-%d')
                except Exception:
                    pass
                parts = re.split(r'[\.\/\-]', val_str)
                if len(parts) == 3:
                    p1, p2, p3 = parts[0].zfill(2), parts[1].zfill(2), parts[2]
                    if len(p3) == 4:
                        return f'{p3}-{p2}-{p1}'
                    elif len(p1) == 4:
                        return f'{p1}-{p2}-{p3}'
                return fallback_str

            for _, row in df.iterrows():
                name = str(row[name_col]).strip() if name_col and pd.notna(row[name_col]) else ''
                phone = parse_phone(row[phone_col]) if phone_col else ''

                if not phone or len(phone) < 10 or name.lower() in ['nan', 'none', '']:
                    skipped_count += 1
                    continue

                start_date = parse_date(row[start_col], today_str) if start_col else today_str
                end_date = parse_date(row[end_col], default_end_str) if end_col else default_end_str

                res = self.add_client(name, phone, start_date, end_date, update_if_exists=True)
                if res.get('success'):
                    if res.get('updated'):
                        updated_count += 1
                    else:
                        added_count += 1
                else:
                    skipped_count += 1

            msg = f"Import Complete! Added {added_count} new subscribers"
            if updated_count > 0:
                msg += f", updated {updated_count} existing subscribers"
            if skipped_count > 0:
                msg += f", skipped {skipped_count} invalid/empty rows"
            msg += "."

            return {"success": True, "added": added_count, "updated": updated_count, "skipped": skipped_count, "message": msg}
        except Exception as e:
            return {"success": False, "message": f"Error importing Excel file: {str(e)}"}

    # --- DAILY REVERSAL RECORDS METHODS ---
    def save_daily_record(self, date_str, instrument, record_dict):
        conn = self.get_connection()
        try:
            cursor = self.get_cursor(conn)
            sessions_json = json.dumps(record_dict.get('sessions', []))
            if self.is_postgres:
                cursor.execute('''
                    INSERT INTO daily_records 
                    (date_str, instrument, title, sub, grade, nakshatra, pada, volatility, degree, sessions_json)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (date_str, instrument) DO UPDATE SET
                        title = EXCLUDED.title,
                        sub = EXCLUDED.sub,
                        grade = EXCLUDED.grade,
                        nakshatra = EXCLUDED.nakshatra,
                        pada = EXCLUDED.pada,
                        volatility = EXCLUDED.volatility,
                        degree = EXCLUDED.degree,
                        sessions_json = EXCLUDED.sessions_json
                ''', (
                    date_str, instrument,
                    record_dict.get('title', ''),
                    record_dict.get('sub', ''),
                    record_dict.get('grade', ''),
                    record_dict.get('nakshatra', ''),
                    record_dict.get('pada', ''),
                    record_dict.get('volatility', ''),
                    record_dict.get('degree', ''),
                    sessions_json
                ))
            else:
                cursor.execute('''
                    INSERT OR REPLACE INTO daily_records 
                    (date_str, instrument, title, sub, grade, nakshatra, pada, volatility, degree, sessions_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    date_str, instrument,
                    record_dict.get('title', ''),
                    record_dict.get('sub', ''),
                    record_dict.get('grade', ''),
                    record_dict.get('nakshatra', ''),
                    record_dict.get('pada', ''),
                    record_dict.get('volatility', ''),
                    record_dict.get('degree', ''),
                    sessions_json
                ))
                conn.commit()
        finally:
            conn.close()

    def get_daily_record(self, date_str, instrument):
        conn = self.get_connection()
        try:
            cursor = self.get_cursor(conn)
            cursor.execute(self._format_sql("SELECT * FROM daily_records WHERE date_str = ? AND instrument = ?"), (date_str, instrument))
            row = cursor.fetchone()
            if not row:
                return None
            res = dict(row)
            res['sessions'] = json.loads(res.get('sessions_json', '[]'))
            return res
        finally:
            conn.close()

if __name__ == '__main__':
    db = AstroDatabaseManager()
    clients = db.get_all_clients()
    print("Database Initialized Successfully!")
    print(f"Backend: {'PostgreSQL (Neon Cloud)' if db.is_postgres else 'SQLite (Local)'}")
    print(f"Active Clients Count: {len(clients)}")
    if clients:
        print("Sample First Client:", clients[0]['name'], "-", clients[0]['phone'])
        print("Sample Last Client:", clients[-1]['name'], "-", clients[-1]['phone'])
