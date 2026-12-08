import io
import csv
from datetime import date, datetime
from fastapi import FastAPI, Request, Form, UploadFile, File
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from database import (
    get_home_data, search_flights, get_flight_seats_map, create_ticket, 
    get_my_tickets, delete_ticket, get_connection, close_connection, import_schedule, update_passenger,
    get_routes_summary
)
from reports import generate_docx_receipt, generate_xlsx_summary, generate_pdf_boarding_pass

app = FastAPI(title="Aviasales")
app.mount("/static", StaticFiles(directory="templates/static"), name="static")
templates = Jinja2Templates(directory="templates")

@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    routes, flights = get_home_data()
    return templates.TemplateResponse(
        request=request, name="index.html",
        context={
            "routes": routes, "flights": flights, "active_tab": "search",
            "today": date.today()
        }
    )

@app.get("/search", response_class=HTMLResponse)
def search(request: Request, direction: str = "Все направления", flight_date: str = None):
    routes, _ = get_home_data()
    flights = search_flights(direction, flight_date)
    return templates.TemplateResponse(
        request=request, name="index.html",
        context={
            "routes": routes, "flights": flights, "active_tab": "search",
            "today": date.today()
        }
    )

@app.get("/my-tickets", response_class=HTMLResponse)
def my_tickets(request: Request):
    tickets = get_my_tickets()
    return templates.TemplateResponse(
        request=request, name="my_tickets.html",
        context={"tickets": tickets, "active_tab": "tickets"}
    )

@app.get("/import", response_class=HTMLResponse)
def import_page(request: Request):
    return templates.TemplateResponse(
        request=request, name="import.html",
        context={"active_tab": "import"}
    )

@app.post("/api/import-csv")
async def api_import_csv(file: UploadFile = File(...)):
    try:
        contents = await file.read()
        decoded = contents.decode('utf-8-sig')
        reader = csv.DictReader(io.StringIO(decoded))
        data = list(reader)
        if not data:
            return {"status": "error", "message": "Файл пуст"}
        
        required = ['registration_number', 'model', 'capacity', 'direction', 'flight_date', 'flight_time', 'base_price']
        if not all(col in reader.fieldnames for col in required):
            return {"status": "error", "message": "В файле отсутствуют необходимые колонки"}
        
        # Валидация форматов до записи в БД
        for i, row in enumerate(data, start=2):
            try:
                datetime.strptime(row['flight_date'], "%Y-%m-%d")
                datetime.strptime(row['flight_time'], "%H:%M")
                int(row['capacity'])
                float(row['base_price'])
            except Exception:
                return {"status": "error", "message": f"Строка {i}: неверный формат даты/времени/числа"}
        
        added, skipped, errors = import_schedule(data)
        
        msg = f"Успешно добавлено рейсов: {added}."
        if skipped > 0:
            msg += f" Пропущено: {skipped}."
            
        return {"status": "success", "message": msg, "errors": errors}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.get("/api/seats/{flight_id}")
def api_get_seats(flight_id: int):
    seats = get_flight_seats_map(flight_id)
    if seats is None:
        return JSONResponse(status_code=404, content={"status": "error", "message": "Рейс не найден"})
    return JSONResponse(content={"seats": seats})

@app.post("/api/book")
def api_book(
    flight_id: int = Form(...), full_name: str = Form(...), birth_date: str = Form(...),
    pass_series: str = Form(...), pass_number: str = Form(...), email: str = Form(...), seat: str = Form(...)
):
    try:
        try:
            datetime.strptime(birth_date, "%Y-%m-%d")
        except ValueError:
            return JSONResponse(status_code=400, content={"status": "error", "message": "Неверный формат даты рождения"})
        ticket_id = create_ticket(flight_id, full_name, birth_date, pass_series, pass_number, email, seat)
        return {"status": "success", "ticket_id": ticket_id}
    except Exception as e:
        return JSONResponse(status_code=400, content={"status": "error", "message": str(e)})
        
@app.post("/api/delete-ticket/{ticket_id}")
def api_delete_ticket(ticket_id: int):
    try:
        if delete_ticket(ticket_id):
            return {"status": "success"}
        return JSONResponse(status_code=404, content={"status": "error", "message": "Билет не найден"})
    except Exception as e:
        return JSONResponse(status_code=500, content={"status": "error", "message": str(e)})

@app.put("/api/passenger/{passenger_id}")
def api_update_passenger(
    passenger_id: int, 
    full_name: str = Form(...), 
    birth_date: str = Form(...),
    passport_series: str = Form(...),
    passport_number: str = Form(...),
    email: str = Form(...)
):
    try:
        try:
            datetime.strptime(birth_date, "%Y-%m-%d")
        except ValueError:
            return JSONResponse(status_code=400, content={"status": "error", "message": "Неверный формат даты рождения"})
        if update_passenger(passenger_id, full_name, birth_date, passport_series, passport_number, email):
            return {"status": "success"}
        return JSONResponse(status_code=404, content={"status": "error", "message": "Пассажир не найден"})
    except Exception as e:
        return JSONResponse(status_code=500, content={"status": "error", "message": str(e)})

# ==========================================
# КВИТАНЦИЯ (DOCX)
# ==========================================

@app.get("/download/receipt/{ticket_id}")
def download_receipt(ticket_id: int):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT t.ticket_id, p.full_name, p.passport_series, p.passport_number,
               r.direction, f.flight_date, f.flight_time, r.base_price, t.seat_number,
               CURRENT_DATE  -- <--- Добавили текущую дату для квитанции
        FROM tickets t
        JOIN passengers p ON t.passenger_id = p.passenger_id
        JOIN flights f ON t.flight_id = f.flight_id
        JOIN routes r ON f.route_id = r.route_id
        WHERE t.ticket_id = %s
    """, (ticket_id,))
    row = cur.fetchone()
    cur.close()
    close_connection(conn)

    if not row:
        return HTMLResponse("Билет не найден", status_code=404)

    stream = generate_docx_receipt(row)
    return StreamingResponse(stream, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document", headers={"Content-Disposition": f"attachment; filename=receipt_{ticket_id}.docx"})

# ==========================================
# СВОДКА ПО РЕЙСАМ (XLSX)
# ==========================================
@app.get("/download/summary")
def download_summary():
    rows = get_routes_summary()
    stream = generate_xlsx_summary(rows)
    return StreamingResponse(stream, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": "attachment; filename=flights_summary.xlsx"})

# ==========================================
# ПОСАДОЧНЫЙ ТАЛОН (PDF)
# ==========================================
@app.get("/download/boarding-pass/{ticket_id}")
def download_boarding_pass(ticket_id: int):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT t.ticket_id, p.full_name, r.direction, f.flight_date, f.flight_time, t.seat_number
        FROM tickets t
        JOIN passengers p ON t.passenger_id = p.passenger_id
        JOIN flights f ON t.flight_id = f.flight_id
        JOIN routes r ON f.route_id = r.route_id
        WHERE t.ticket_id = %s
    """, (ticket_id,))
    row = cur.fetchone()
    cur.close()
    close_connection(conn)

    if not row:
        return HTMLResponse("Билет не найден", status_code=404)

    stream = generate_pdf_boarding_pass(row, ticket_id)
    return StreamingResponse(stream, media_type="application/pdf", headers={"Content-Disposition": f"attachment; filename=boarding_pass_{ticket_id}.pdf"})