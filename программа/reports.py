import io
import os
import tempfile
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
import openpyxl
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib import colors
from reportlab.graphics.barcode import code128
import qrcode
from datetime import date


def _register_fonts():
    candidates = [
        ("C:\\Windows\\Fonts\\arial.ttf", "C:\\Windows\\Fonts\\arialbd.ttf"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
         "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
    ]
    for regular, bold in candidates:
        if os.path.exists(regular):
            try:
                pdfmetrics.registerFont(TTFont('Arial', regular))
                if os.path.exists(bold):
                    pdfmetrics.registerFont(TTFont('Arial-Bold', bold))
                else:
                    pdfmetrics.registerFont(TTFont('Arial-Bold', regular))
                return
            except Exception:
                continue

_register_fonts()


def format_price(price):
    try:
        return f"{price:,.0f}".replace(",", " ")
    except:
        return str(price)


# ==========================================
# 1. КВИТАНЦИЯ (DOCX)
# ==========================================
def generate_docx_receipt(row):
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Inches(0.5)
    section.bottom_margin = Inches(0.5)
    section.left_margin = Inches(0.7)
    section.right_margin = Inches(0.7)

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run("АВИАКОМПАНИЯ «AVIASALES»")
    run.font.size = Pt(18)
    run.font.color.rgb = RGBColor(37, 99, 235)
    run.bold = True
    
    subtitle = doc.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.add_run("Маршрут/квитанция. Электронный билет").font.size = Pt(12)

    doc.add_paragraph('\n')
    
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p.add_run(f'Номер билета: ').bold = True
    p.add_run(f'{row[0]}\n')
    p.add_run(f'Дата оформления: ').bold = True
    # Используем текущую дату
    p.add_run(f'{date.today().strftime("%Y-%m-%d")}')

    doc.add_paragraph('\n')
    
    table = doc.add_table(rows=6, cols=2)
    table.style = 'Table Grid'
    
    date_str = row[5].strftime('%Y-%m-%d') if hasattr(row[5], 'strftime') else str(row[5])
    time_str = row[6].strftime('%H:%M') if hasattr(row[6], 'strftime') else str(row[6])[:5]

    cells = [
        ("ПАССАЖИР", row[1]),
        ("ДОКУМЕНТ", f"Паспорт РФ {row[2]} {row[3]}"),
        ("МАРШРУТ", row[4]),
        ("ДАТА ВЫЛЕТА", date_str),
        ("ВРЕМЯ ВЫЛЕТА", time_str),
        ("МЕСТО / СТОИМОСТЬ", f"Место: {row[8]} | Стоимость: {format_price(row[7])} руб.")
    ]
    
    for i, (key, value) in enumerate(cells):
        table.cell(i, 0).text = key
        table.cell(i, 0).paragraphs[0].runs[0].bold = True
        table.cell(i, 1).text = value

    doc.add_paragraph('\n')
    p_footer = doc.add_paragraph()
    p_footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_footer.add_run('Оплата произведена в полном объеме. Приятного полета!\n')
    p_footer.add_run('Внимание! Регистрация заканчивается за 40 минут до вылета.').font.size = Pt(9)

    stream = io.BytesIO()
    doc.save(stream)
    stream.seek(0)
    return stream


# ==========================================
# 2. СВОДКА ПО РЕЙСАМ (XLSX)
# ==========================================
def generate_xlsx_summary(rows):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Сводка по рейсам"
    
    headers = ["№ п/п", "Маршрут", "Дата рейса", "Время вылета",
               "Модель ВС", "Борт №", "Вместимость", "Продано",
               "Загрузка, %", "Выручка, руб."]
    ws.append(headers)

    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="3B82F6", end_color="3B82F6", fill_type="solid")
    alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    thin_border = Border(left=Side(style='thin'), right=Side(style='thin'),
                         top=Side(style='thin'), bottom=Side(style='thin'))

    for col_num, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_num)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = alignment
        cell.border = thin_border

    total_sold = 0
    total_revenue = 0.0

    for index, r in enumerate(rows, 1):
        flight_date = r['flight_date']
        flight_time = r['flight_time']
        formatted_row = [
            index,
            r['direction'],
            flight_date.strftime('%d.%m.%Y') if hasattr(flight_date, 'strftime') else str(flight_date),
            flight_time.strftime('%H:%M') if hasattr(flight_time, 'strftime') else str(flight_time)[:5],
            r['model'],
            r['registration_number'],
            r['capacity'],
            r['sold'],
            float(r['load_percent']) if r['load_percent'] is not None else 0.0,
            format_price(r['revenue'])
        ]
        ws.append(formatted_row)
        total_sold += r['sold']
        total_revenue += float(r['revenue'])

    ws.append(["", "ИТОГО", "", "", "", "", "", total_sold, "", format_price(total_revenue)])
    total_row = ws.max_row
    for col_num in range(1, len(headers) + 1):
        cell = ws.cell(row=total_row, column=col_num)
        cell.font = Font(bold=True)
        cell.border = thin_border
        cell.alignment = alignment

    for row in ws.iter_rows(min_row=2, max_col=len(headers), max_row=ws.max_row):
        for cell in row:
            cell.alignment = alignment
            cell.border = thin_border

    for column in ws.columns:
        max_length = 0
        column_letter = column[0].column_letter
        for cell in column:
            try:
                if len(str(cell.value)) > max_length:
                    max_length = len(str(cell.value))
            except:
                pass
        ws.column_dimensions[column_letter].width = max_length + 2

    stream = io.BytesIO()
    wb.save(stream)
    stream.seek(0)
    return stream


# ==========================================
# 3. ПОСАДОЧНЫЙ ТАЛОН (PDF)
# ==========================================
def generate_pdf_boarding_pass(row, ticket_id):
    try:
        date_str = row[3].strftime('%d %b') if hasattr(row[3], 'strftime') else str(row[3])[:10]
        time_str = row[4].strftime('%H:%M') if hasattr(row[4], 'strftime') else str(row[4])[:5]
    except:
        date_str = "01 JAN"
        time_str = "12:00"

    stream = io.BytesIO()
    # Увеличенная ширина и высота, чтобы всё влезло
    p = canvas.Canvas(stream, pagesize=(800, 400))
    
    bg_color = colors.HexColor("#e0f2fe")
    border_color = colors.HexColor("#3b82f6")
    text_color = colors.HexColor("#0f172a")
    
    # Фон (рамка)
    p.setStrokeColor(border_color)
    p.setFillColor(bg_color)
    p.setLineWidth(2)
    p.roundRect(20, 20, 760, 360, 15, stroke=1, fill=1)
    
    # Линия отрыва (сдвинута левее, чтобы не задевать QR-код)
    p.setStrokeColor(colors.HexColor("#94a3b8"))
    p.setDash(4, 4)
    p.line(520, 20, 520, 380)
    p.setDash(1, 0)
    
    # --- ЛЕВАЯ ЧАСТЬ (ОСНОВНАЯ) ---
    p.setFillColor(text_color)
    p.setFont("Arial-Bold", 20)
    p.drawString(40, 340, "AVIASALES")
    
    p.setFont("Arial", 10)
    p.drawString(40, 320, "ПОСАДОЧНЫЙ ТАЛОН / BOARDING PASS")
    
    p.setFont("Arial-Bold", 9)
    p.drawString(40, 280, "ПАССАЖИР / PASSENGER")
    p.setFont("Arial", 12)
    p.drawString(40, 265, row[1].upper())
    
    p.setFont("Arial-Bold", 9)
    p.drawString(40, 230, "МАРШРУТ / ROUTE")
    p.setFont("Arial", 12)
    p.drawString(40, 215, row[2])
    
    # Блок с датой/временем/местом
    p.setFont("Arial-Bold", 9)
    p.drawString(40, 180, "ДАТА / DATE")
    p.setFont("Arial", 12)
    p.drawString(40, 165, date_str)
    
    p.setFont("Arial-Bold", 9)
    p.drawString(160, 180, "ВРЕМЯ / TIME")
    p.setFont("Arial", 12)
    p.drawString(160, 165, time_str)
    
    p.setFont("Arial-Bold", 9)
    p.drawString(280, 180, "МЕСТО / SEAT")
    p.setFont("Arial-Bold", 16)
    p.drawString(280, 165, row[5])
    
    p.setFont("Arial-Bold", 9)
    p.drawString(400, 180, "БИЛЕТ / TICKET")
    p.setFont("Arial", 12)
    p.drawString(400, 165, str(row[0]))

    # Штрихкод снизу (оставил место, чтобы не наезжал на текст)
    barcode = code128.Code128(str(row[0]).zfill(10), barHeight=45, barWidth=0.6, humanReadable=True)
    barcode.drawOn(p, 40, 40)

    # --- ПРАВАЯ ЧАСТЬ (КОРЕШОК) ---
    p.setFont("Arial-Bold", 14)
    p.drawString(550, 340, "КОРЕШОК")
    
    p.setFont("Arial", 10)
    p.drawString(550, 310, f"Рейс: {row[2]}")
    p.drawString(550, 290, f"Место: {row[5]}")
    p.drawString(550, 270, f"Пассажир: {row[1]}")
    p.drawString(550, 250, f"Билет №: {row[0]}")
    
    # QR-код (уменьшен и сдвинут вниз, чтобы не наезжать)
    qr = qrcode.QRCode(version=1, box_size=10, border=0)
    qr.add_data(f"Ticket:{row[0]}|Seat:{row[5]}|Flight:{row[2]}")
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        img_path = tmp.name
    try:
        img.save(img_path)
        p.drawImage(img_path, 600, 80, width=90, height=90)
    finally:
        if os.path.exists(img_path):
            os.remove(img_path)
    
    p.setFont("Arial", 8)
    p.drawString(620, 60, "Отрывная часть")

    p.showPage()
    p.save()
    stream.seek(0)
    return stream