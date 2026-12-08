import os
from psycopg2 import pool
from psycopg2.extras import RealDictCursor

DB_HOST = "10.115.0.125"
DB_PORT = 5433
DB_NAME = "UP01_USER23_YUSOVA"
DB_USER = "user_isp231_23"
DB_PASSWORD = "4a75e4150bf7" 

db_pool = pool.ThreadedConnectionPool(
    minconn=1,
    maxconn=20,
    host=DB_HOST,
    port=DB_PORT,
    dbname=DB_NAME,
    user=DB_USER,
    password=DB_PASSWORD
)

def get_conn():
    return db_pool.getconn()

def release_conn(conn):
    db_pool.putconn(conn)

def get_connection():
    return get_conn()

def close_connection(conn):
    release_conn(conn)

def get_home_data():
    conn = get_conn()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SELECT DISTINCT direction FROM routes ORDER BY direction ASC;")
        routes = [row['direction'] for row in cur.fetchall()]

        cur.execute("""
            SELECT f.flight_id, r.direction, f.flight_date, f.flight_time, 
                   a.model, a.registration_number, r.base_price, a.capacity
            FROM flights AS f
            JOIN routes AS r ON f.route_id = r.route_id
            JOIN aircraft AS a ON f.registration_number = a.registration_number
            ORDER BY 
                CASE WHEN f.flight_date >= CURRENT_DATE THEN 0 ELSE 1 END,
                CASE WHEN f.flight_date >= CURRENT_DATE THEN f.flight_date END ASC,
                CASE WHEN f.flight_date < CURRENT_DATE THEN f.flight_date END DESC,
                f.flight_time ASC;
        """)
        flights = cur.fetchall()
        return routes, flights
    finally:
        release_conn(conn)

def search_flights(direction=None, flight_date=None):
    conn = get_conn()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        query = """
            SELECT f.flight_id, r.direction, f.flight_date, f.flight_time, 
                   a.model, a.registration_number, r.base_price, a.capacity
            FROM flights AS f
            JOIN routes AS r ON f.route_id = r.route_id
            JOIN aircraft AS a ON f.registration_number = a.registration_number
            WHERE 1=1
        """
        params = []
        if direction and direction != "Все направления":
            query += " AND r.direction ILIKE %s"
            params.append(f"%{direction}%")
        if flight_date:
            query += " AND f.flight_date = %s"
            params.append(flight_date)
        
        query += """
            ORDER BY 
                CASE WHEN f.flight_date >= CURRENT_DATE THEN 0 ELSE 1 END,
                CASE WHEN f.flight_date >= CURRENT_DATE THEN f.flight_date END ASC,
                CASE WHEN f.flight_date < CURRENT_DATE THEN f.flight_date END DESC,
                f.flight_time ASC;
        """
        cur.execute(query, params)
        return cur.fetchall()
    finally:
        release_conn(conn)

def get_flight_seats_map(flight_id):
    conn = get_conn()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SELECT 1 FROM flights WHERE flight_id = %s", (flight_id,))
        if not cur.fetchone():
            return None
        cur.execute("""
            SELECT s.seat_number, s.row_number, s.seat_letter, fs.occupied
            FROM flight_seat_status fs
            JOIN airplane_seats s ON fs.registration_number = s.registration_number 
                                  AND fs.seat_number = s.seat_number
            WHERE fs.flight_id = %s
            ORDER BY s.row_number, s.seat_letter;
        """, (flight_id,))
        return cur.fetchall()
    finally:
        release_conn(conn)

def get_my_tickets():
    conn = get_conn()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("""
            SELECT t.ticket_id, p.full_name, p.email, p.birth_date, p.passport_series, p.passport_number, 
                   t.seat_number, r.direction, f.flight_date, f.flight_time, a.model, 
                   t.flight_id, p.passenger_id
            FROM tickets t
            JOIN passengers p ON t.passenger_id = p.passenger_id
            JOIN flights f ON t.flight_id = f.flight_id
            JOIN routes r ON f.route_id = r.route_id
            JOIN aircraft a ON f.registration_number = a.registration_number
            ORDER BY t.ticket_id DESC;
        """)
        return cur.fetchall()
    finally:
        release_conn(conn)

def delete_ticket(ticket_id):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT flight_id, seat_number FROM tickets WHERE ticket_id = %s", (ticket_id,))
        ticket = cur.fetchone()
        if not ticket:
            return False

        flight_id, seat_number = ticket
        cur.execute("DELETE FROM tickets WHERE ticket_id = %s", (ticket_id,))
        cur.execute("""
            UPDATE flight_seat_status SET occupied = FALSE 
            WHERE flight_id = %s AND seat_number = %s;
        """, (flight_id, seat_number))

        conn.commit()
        return True
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        release_conn(conn)

def create_ticket(flight_id, full_name, birth_date, pass_series, pass_number, email, seat):
    conn = get_conn()
    try:
        cur = conn.cursor()

        cur.execute("""
            SELECT occupied FROM flight_seat_status
            WHERE flight_id = %s AND seat_number = %s
            FOR UPDATE;
        """, (flight_id, seat))
        seat_row = cur.fetchone()
        if not seat_row:
            raise Exception("Выбранное место не существует для этого рейса.")
        if seat_row[0]:
            raise Exception("Это место уже занято.")

        cur.execute("""
            SELECT passenger_id FROM passengers 
            WHERE passport_series = %s AND passport_number = %s;
        """, (pass_series, pass_number))
        
        existing_passenger = cur.fetchone()

        if existing_passenger:
            passenger_id = existing_passenger[0]
            cur.execute("SELECT flight_date, flight_time FROM flights WHERE flight_id = %s", (flight_id,))
            new_flight = cur.fetchone()
            if new_flight:
                new_date, new_time = new_flight
                cur.execute("""
                    SELECT t.ticket_id 
                    FROM tickets t
                    JOIN flights f ON t.flight_id = f.flight_id
                    WHERE t.passenger_id = %s AND f.flight_date = %s AND f.flight_time = %s
                """, (passenger_id, new_date, new_time))
                if cur.fetchone():
                    raise Exception("У вас уже есть билет на это же время. Вы не можете купить два билета на одинаковое время.")
        else:
            cur.execute("""
                INSERT INTO passengers (full_name, birth_date, passport_series, passport_number, email) 
                VALUES (%s, %s, %s, %s, %s) RETURNING passenger_id;
            """, (full_name, birth_date, pass_series, pass_number, email))
            passenger_id = cur.fetchone()[0]

        cur.execute("""
            INSERT INTO tickets (passenger_id, flight_id, seat_number) 
            VALUES (%s, %s, %s) RETURNING ticket_id;
        """, (passenger_id, flight_id, seat))
        ticket_id = cur.fetchone()[0]

        cur.execute("""
            UPDATE flight_seat_status SET occupied = TRUE 
            WHERE flight_id = %s AND seat_number = %s;
        """, (flight_id, seat))
        if cur.rowcount == 0:
            raise Exception("Не удалось забронировать место (возможно, оно уже занято).")

        conn.commit()
        return ticket_id
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        release_conn(conn)

def update_passenger(passenger_id, full_name, birth_date, passport_series, passport_number, email):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("""
            UPDATE passengers 
            SET full_name = %s, birth_date = %s, passport_series = %s, passport_number = %s, email = %s 
            WHERE passenger_id = %s
        """, (full_name, birth_date, passport_series, passport_number, email, passenger_id))
        updated = cur.rowcount > 0
        conn.commit()
        return updated
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        release_conn(conn)

def get_routes_summary():
    """Сводка по рейсам: загрузка, продано, выручка."""
    conn = get_conn()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("""
            SELECT r.direction,
                   f.flight_date,
                   f.flight_time,
                   a.model,
                   a.registration_number,
                   a.capacity,
                   COUNT(t.ticket_id) AS sold,
                   ROUND(COUNT(t.ticket_id) * 100.0 / a.capacity, 1) AS load_percent,
                   -- Считаем выручку только за реально купленные билеты
                   COALESCE(SUM(CASE WHEN t.ticket_id IS NOT NULL THEN r.base_price ELSE 0 END), 0) AS revenue
            FROM flights f
            JOIN routes r ON f.route_id = r.route_id
            JOIN aircraft a ON f.registration_number = a.registration_number
            LEFT JOIN tickets t ON t.flight_id = f.flight_id
            GROUP BY r.direction, f.flight_date, f.flight_time, a.model, a.registration_number, a.capacity, r.base_price
            ORDER BY f.flight_date, f.flight_time;
        """)
        return cur.fetchall()
    finally:
        release_conn(conn)

def import_schedule(csv_data):
    conn = get_conn()
    try:
        cur = conn.cursor()
        added_count = 0
        skipped_count = 0
        error_messages = []

        for row in csv_data:
            cur.execute("SELECT route_id FROM routes WHERE direction = %s", (row['direction'],))
            route = cur.fetchone()
            if not route:
                cur.execute("INSERT INTO routes (direction, base_price) VALUES (%s, %s) RETURNING route_id", 
                            (row['direction'], row.get('base_price', 5000)))
                route_id = cur.fetchone()[0]
            else:
                route_id = route[0]
                if 'base_price' in row and row['base_price']:
                    cur.execute("UPDATE routes SET base_price = %s WHERE route_id = %s",
                                (row['base_price'], route_id))

            cur.execute("""
                SELECT flight_id FROM flights 
                WHERE route_id = %s AND flight_date = %s AND flight_time = %s
            """, (route_id, row['flight_date'], row['flight_time']))
            if cur.fetchone():
                skipped_count += 1
                continue

            cur.execute("""
                SELECT flight_id FROM flights 
                WHERE registration_number = %s AND flight_date = %s AND flight_time = %s
            """, (row['registration_number'], row['flight_date'], row['flight_time']))
            if cur.fetchone():
                skipped_count += 1
                error_messages.append(f"Рейс {row['direction']} пропущен: самолёт {row['registration_number']} уже занят.")
                continue

            capacity = int(row.get('capacity', 180))
            
            cur.execute("SELECT registration_number FROM aircraft WHERE registration_number = %s", (row['registration_number'],))
            if not cur.fetchone():
                cur.execute("INSERT INTO aircraft (registration_number, model, capacity) VALUES (%s, %s, %s)",
                            (row['registration_number'], row['model'], capacity))
                
                seats_per_row = 6
                letters = ['A', 'B', 'C', 'D', 'E', 'F']
                rows_count = capacity // seats_per_row
                if capacity % seats_per_row != 0:
                    rows_count += 1
                
                seats_created = 0
                for r in range(1, rows_count + 1):
                    for letter in letters:
                        if seats_created >= capacity:
                            break
                        seat_number = f"{r}{letter}"
                        cur.execute("""
                            INSERT INTO airplane_seats (registration_number, seat_number, row_number, seat_letter) 
                            VALUES (%s, %s, %s, %s)
                        """, (row['registration_number'], seat_number, r, letter))
                        seats_created += 1
            else:
                cur.execute("SELECT capacity FROM aircraft WHERE registration_number = %s", (row['registration_number'],))
                capacity = cur.fetchone()[0]

            cur.execute("""
                INSERT INTO flights (route_id, registration_number, flight_date, flight_time) 
                VALUES (%s, %s, %s, %s) RETURNING flight_id
            """, (route_id, row['registration_number'], row['flight_date'], row['flight_time']))
            flight_id = cur.fetchone()[0]

            cur.execute("SELECT seat_number FROM airplane_seats WHERE registration_number = %s", (row['registration_number'],))
            all_seats = cur.fetchall()
            
            for seat in all_seats:
                cur.execute("""
                    INSERT INTO flight_seat_status (flight_id, registration_number, seat_number, occupied) 
                    VALUES (%s, %s, %s, FALSE)
                """, (flight_id, row['registration_number'], seat[0]))

            added_count += 1

        conn.commit()
        return added_count, skipped_count, error_messages
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        release_conn(conn)