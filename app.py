from flask import Flask, render_template, request, redirect, url_for, flash, send_file, session, send_from_directory
import sqlite3
import os
import pandas as pd
from datetime import datetime

# --- IMPORT REPORTLAB LENGKAP ---
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader

app = Flask(__name__)
app.secret_key = 'haris_project_premium_secure_key'

# Pathing & Database
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_NAME = os.path.join(BASE_DIR, "data_label_tlc.db")
RATIO = 1.09361  # 1 Meter = 1.09361 Yard


def get_db_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def is_admin():
    return session.get('logged_in') and (
        str(session.get('user', '')).lower() == 'admin' or
        'admin' in str(session.get('jabatan', '')).lower()
    )


def _parse_num(val):
    s = str(val or '').strip().replace(',', '.')
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def format_qty_from_mtr_yrd(mtr_val=None, yrd_val=None, raw_qty=''):
    """Format Q'TY dari input Meter/Yard atau teks langsung."""
    m = _parse_num(mtr_val)
    y = _parse_num(yrd_val)

    if m is not None and y is None:
        y = round(m * RATIO, 2)
        return f"{y:g} YRD ({m:g} MTR)"
    if y is not None and m is None:
        m = round(y / RATIO, 2)
        return f"{y:g} YRD ({m:g} MTR)"
    if m is not None and y is not None:
        return f"{y:g} YRD ({m:g} MTR)"

    return str(raw_qty or '').strip()


def _normalize_col_map(df):
    """Normalisasi nama kolom Excel agar fleksibel."""
    rename_dict = {}
    for col in df.columns:
        key = str(col).strip().lower()
        key_clean = (
            key.replace("'", "")
               .replace(".", "")
               .replace("/", "_")
               .replace("-", "_")
               .replace(" ", "_")
        )
        mapping = {
            'header_title': 'header_title',
            'header': 'header_title',
            'customer': 'header_title',
            'po_number': 'po_number',
            'po_no': 'po_number',
            'no_po': 'po_number',
            'material_name': 'material_name',
            'material': 'material_name',
            'product_name': 'material_name',
            'color': 'color',
            'warna': 'color',
            'c_no': 'c_no',
            'c_no_': 'c_no',
            'cno': 'c_no',
            'lot_batch': 'c_no',
            'meter': 'meter',
            'mtr': 'meter',
            'yard': 'yard',
            'yrd': 'yard',
            'qty': 'qty',
            'quantity': 'qty',
            'length_width': 'qty',
            'gw': 'gw',
            'g_w': 'gw',
            'gross_weight': 'gw',
            'weight': 'gw',
            'nw': 'nw',
            'n_w': 'nw',
            'net_weight': 'nw',
        }
        if key_clean in mapping:
            rename_dict[col] = mapping[key_clean]
    return df.rename(columns=rename_dict)


# --- INISIALISASI DATABASE ---
def init_db():
    try:
        conn = get_db_connection()

        cols = [c['name'] for c in conn.execute("PRAGMA table_info(finish_good)").fetchall()]
        if cols and 'po_number' not in cols:
            conn.execute("DROP TABLE finish_good")

        conn.execute("""CREATE TABLE IF NOT EXISTS finish_good (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            header_title TEXT,
            po_number TEXT,
            material_name TEXT,
            color TEXT,
            c_no TEXT,
            qty TEXT,
            gw TEXT,
            nw TEXT,
            created_at TEXT,
            is_printed INTEGER DEFAULT 0
        )""")

        conn.execute("""CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            password TEXT,
            nama TEXT,
            bagian TEXT
        )""")

        cursor = conn.execute("SELECT COUNT(*) FROM users")
        if cursor.fetchone()[0] == 0:
            conn.execute(
                "INSERT INTO users (username, password, nama, bagian) VALUES (?, ?, ?, ?)",
                ('admin', 'admin123', 'Administrator', 'IT System')
            )
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"[ERROR INIT DB]: {e}")


with app.app_context():
    init_db()


# --- MIDDLEWARE: LOGIN CHECK ---
@app.before_request
def require_login():
    allowed_routes = ['login', 'static']
    if 'logged_in' not in session and request.endpoint not in allowed_routes:
        return redirect(url_for('login'))


# --- LOGIN & LOGOUT ---
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = (request.form.get('username') or '').strip()
        password = request.form.get('password') or ''

        try:
            conn = get_db_connection()
            user = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
            conn.close()

            if user and user['password'] == password:
                session.clear()
                session['logged_in'] = True
                session['user'] = user['username']
                session['nama_lengkap'] = user['nama']
                session['nama_user'] = user['nama']
                session['jabatan'] = user['bagian']

                flash(f"Selamat Datang, {user['nama']}!", "success")
                return redirect(url_for('index'))
            else:
                flash("Username atau Password Salah!", "danger")
        except Exception as e:
            flash(f"Error Login: {str(e)}", "danger")

    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))


# --- MANAGE USERS ---
@app.route('/manage_users')
def manage_users():
    if not is_admin():
        flash("Hanya Administrator yang dapat mengakses Manajemen User!", "warning")
        return redirect(url_for('index'))

    conn = get_db_connection()
    users = conn.execute("SELECT id, username, password, nama, bagian FROM users ORDER BY id ASC").fetchall()
    conn.close()
    return render_template('manage_users.html', users=users)


@app.route('/add_user', methods=['POST'])
def add_user():
    if not is_admin():
        flash("Akses ditolak!", "danger")
        return redirect(url_for('index'))

    username = (request.form.get('username') or '').strip()
    password = request.form.get('password') or ''
    nama_lengkap = (request.form.get('nama_user') or '').strip()
    bagian = (request.form.get('bagian') or '').strip()

    try:
        conn = get_db_connection()
        conn.execute(
            "INSERT INTO users (username, password, nama, bagian) VALUES (?, ?, ?, ?)",
            (username, password, nama_lengkap, bagian)
        )
        conn.commit()
        conn.close()
        flash(f"User {username} berhasil didaftarkan!", "success")
    except Exception as e:
        flash(f"Gagal menambah user: {str(e)}", "danger")

    return redirect(url_for('manage_users'))


@app.route('/edit_user/<int:id>', methods=['GET', 'POST'])
def edit_user(id):
    if not is_admin():
        flash("Akses ditolak!", "danger")
        return redirect(url_for('index'))

    conn = get_db_connection()
    user = conn.execute("SELECT * FROM users WHERE id = ?", (id,)).fetchone()
    if not user:
        conn.close()
        flash("User tidak ditemukan!", "warning")
        return redirect(url_for('manage_users'))

    if request.method == 'POST':
        nama_lengkap = (request.form.get('nama_user') or user['nama']).strip()
        bagian = (request.form.get('bagian') or user['bagian']).strip()
        password_baru = request.form.get('password') or user['password']
        conn.execute(
            "UPDATE users SET nama = ?, bagian = ?, password = ? WHERE id = ?",
            (nama_lengkap, bagian, password_baru, id)
        )
        conn.commit()
        conn.close()
        flash(f"Data user {user['username']} berhasil diperbarui!", "success")
        return redirect(url_for('manage_users'))

    conn.close()
    return render_template('edit_user.html', user=user)


@app.route('/delete_user/<int:id>')
def delete_user(id):
    if not is_admin():
        flash("Akses ditolak!", "danger")
        return redirect(url_for('index'))

    try:
        conn = get_db_connection()
        user = conn.execute("SELECT username FROM users WHERE id = ?", (id,)).fetchone()
        if user:
            if user['username'] == 'admin':
                flash("Akun Administrator Utama tidak boleh dihapus!", "warning")
            else:
                conn.execute("DELETE FROM users WHERE id = ?", (id,))
                conn.commit()
                flash("User berhasil dihapus!", "success")
        conn.close()
    except Exception as e:
        flash(f"Gagal menghapus: {str(e)}", "danger")

    return redirect(url_for('manage_users'))


# --- DASHBOARD UTAMA & SEARCH ---
@app.route('/')
def index():
    conn = get_db_connection()
    search_query = request.args.get('q', '').strip()
    sql = "SELECT * FROM finish_good"
    params = []
    if search_query:
        sql += """ WHERE header_title LIKE ? OR po_number LIKE ? OR material_name LIKE ?
                   OR color LIKE ? OR c_no LIKE ? OR qty LIKE ?"""
        params = [f'%{search_query}%'] * 6

    rows = conn.execute(sql + " ORDER BY id DESC", params).fetchall()
    conn.close()
    return render_template('index.html', rows=rows, search_query=search_query)


# --- CRUD PRODUKSI ---
@app.route('/add', methods=['POST'])
def add():
    header_title = (request.form.get('header_title') or 'VIETNAM ZHONGJU').strip()
    po_number = (request.form.get('po_number') or '').strip()
    material_name = (request.form.get('material_name') or '').strip()
    color = (request.form.get('color') or '').strip()
    c_no = (request.form.get('c_no') or '').strip()

    mtr = (request.form.get('input_mtr') or '').strip()
    yrd = (request.form.get('input_yard') or '').strip()
    qty_final = (request.form.get('qty') or '').strip()
    if not qty_final:
        qty_final = format_qty_from_mtr_yrd(mtr, yrd)

    gw_raw = (request.form.get('gw') or '').strip()
    nw_raw = (request.form.get('nw') or '').strip()
    gw = gw_raw if not gw_raw or 'kg' in gw_raw.lower() else f"{gw_raw} Kg"
    nw = nw_raw if not nw_raw or 'kg' in nw_raw.lower() else f"{nw_raw} Kg"

    created_at = datetime.now().strftime("%d-%m-%Y %H:%M")

    conn = get_db_connection()
    conn.execute(
        """INSERT INTO finish_good
           (header_title, po_number, material_name, color, c_no, qty, gw, nw, created_at, is_printed)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0)""",
        (header_title, po_number, material_name, color, c_no, qty_final, gw, nw, created_at)
    )
    conn.commit()
    conn.close()
    flash("Data Label Berhasil Disimpan!", "success")
    return redirect(url_for('index'))


@app.route('/edit/<int:id>', methods=['GET', 'POST'])
def edit(id):
    conn = get_db_connection()
    if request.method == 'POST':
        header_title = (request.form.get('header_title') or 'VIETNAM ZHONGJU').strip()
        po_number = (request.form.get('po_number') or '').strip()
        material_name = (request.form.get('material_name') or '').strip()
        color = (request.form.get('color') or '').strip()
        c_no = (request.form.get('c_no') or '').strip()
        qty = (request.form.get('qty') or '').strip()
        gw = (request.form.get('gw') or '').strip()
        nw = (request.form.get('nw') or '').strip()

        conn.execute(
            """UPDATE finish_good
               SET header_title=?, po_number=?, material_name=?, color=?, c_no=?, qty=?, gw=?, nw=?
               WHERE id=?""",
            (header_title, po_number, material_name, color, c_no, qty, gw, nw, id)
        )
        conn.commit()
        conn.close()
        flash("Perubahan Data Label Berhasil Disimpan!", "success")
        return redirect(url_for('index'))

    row = conn.execute("SELECT * FROM finish_good WHERE id=?", (id,)).fetchone()
    conn.close()
    return render_template('edit.html', row=row)


# --- SISTEM HAPUS ---
@app.route('/delete/<int:id>')
def delete(id):
    conn = get_db_connection()
    conn.execute("DELETE FROM finish_good WHERE id=?", (id,))
    conn.commit()
    conn.close()
    flash("Data Telah Dihapus.", "info")
    return redirect(url_for('index'))


@app.route('/delete_bulk', methods=['POST'])
def delete_bulk():
    action = request.form.get('action')
    conn = get_db_connection()
    if action == 'delete_all':
        conn.execute("DELETE FROM finish_good")
        flash("SELURUH DATABASE TELAH DIKOSONGKAN!", "success")
    else:
        selected_ids = request.form.getlist('selected_ids')
        if not selected_ids:
            flash("Pilih data yang ingin dihapus!", "warning")
        else:
            placeholders = ','.join(['?'] * len(selected_ids))
            conn.execute(f"DELETE FROM finish_good WHERE id IN ({placeholders})", selected_ids)
            flash(f"{len(selected_ids)} Data Berhasil Dihapus!", "success")
    conn.commit()
    conn.close()
    return redirect(url_for('index'))


# --- IMPORT EXCEL ---
@app.route('/import_excel', methods=['POST'])
def import_excel():
    file = request.files.get('file_excel') or request.files.get('file')
    if not file or not file.filename.lower().endswith(('.xlsx', '.xls')):
        flash("Silakan pilih file Excel (.xlsx / .xls) yang valid!", "warning")
        return redirect(url_for('index'))

    try:
        df = pd.read_excel(file, sheet_name=0, keep_default_na=False).fillna('')
        df = _normalize_col_map(df)

        conn = get_db_connection()
        now_str = datetime.now().strftime("%d-%m-%Y %H:%M")
        inserted_count = 0

        for _, row in df.iterrows():
            header_title = str(row.get('header_title') or 'VIETNAM ZHONGJU').strip()
            po_number = str(row.get('po_number') or '').strip()
            material_name = str(row.get('material_name') or '').strip()
            color = str(row.get('color') or '').strip()
            c_no = str(row.get('c_no') or '').strip()

            if not any([po_number, material_name, color, c_no]):
                continue

            mtr = str(row.get('meter') or '').strip()
            yrd = str(row.get('yard') or '').strip()
            raw_qty = str(row.get('qty') or '').strip()
            qty_val = format_qty_from_mtr_yrd(mtr, yrd, raw_qty)

            gw_raw = str(row.get('gw') or '').strip()
            nw_raw = str(row.get('nw') or '').strip()
            gw = gw_raw if not gw_raw or 'kg' in gw_raw.lower() else f"{gw_raw} Kg"
            nw = nw_raw if not nw_raw or 'kg' in nw_raw.lower() else f"{nw_raw} Kg"

            conn.execute(
                """INSERT INTO finish_good
                   (header_title, po_number, material_name, color, c_no, qty, gw, nw, created_at, is_printed)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0)""",
                (header_title, po_number, material_name, color, c_no, qty_val, gw, nw, now_str)
            )
            inserted_count += 1

        conn.commit()
        conn.close()
        flash(f"{inserted_count} Data Label Berhasil Diimport dari Excel!", "success")
    except Exception as e:
        flash(f"Error Import Excel: {str(e)}", "danger")

    return redirect(url_for('index'))


# --- CETAK LABEL PDF ---
def get_paper_pagesize(paper_key):
    key = str(paper_key or 'A4_LANDSCAPE').strip().upper()
    if key == 'A4_PORTRAIT':
        return A4
    if key == 'F4_LANDSCAPE':
        return (33.0 * cm, 21.5 * cm)
    if key == 'LETTER_LANDSCAPE':
        return landscape((8.5 * 72, 11.0 * 72))
    return landscape(A4)


@app.route('/print', methods=['POST'])
def print_label():
    try:
        selected_ids = request.form.getlist('selected_ids')
        if not selected_ids:
            flash("Centang data yang akan dicetak!", "warning")
            return redirect(url_for('index'))

        conn = get_db_connection()
        placeholders = ','.join(['?'] * len(selected_ids))
        rows = conn.execute(f"SELECT * FROM finish_good WHERE id IN ({placeholders})", selected_ids).fetchall()
        conn.execute(f"UPDATE finish_good SET is_printed = 1 WHERE id IN ({placeholders})", selected_ids)
        conn.commit()
        conn.close()

        paper_size_key = request.form.get('paper_size') or 'A4_LANDSCAPE'
        chosen_pagesize = get_paper_pagesize(paper_size_key)

        pdf_path = os.path.join(BASE_DIR, "Cetak_Label.pdf")
        c = canvas.Canvas(pdf_path, pagesize=chosen_pagesize)
        c.setTitle("Labeling System Digital | Haris Project")

        w_page, h_page = chosen_pagesize
        label_w, label_h = w_page / 2, h_page / 3
        logo_path = os.path.join(BASE_DIR, 'static', 'tlc_logo.png')

        for i, data in enumerate(rows):
            if i > 0 and i % 6 == 0:
                c.showPage()

            col = (i % 6) % 2
            row_pos = (i % 6) // 2
            x_pos = col * label_w + 0.6 * cm
            y_pos = h_page - ((row_pos + 1) * label_h) + 0.35 * cm

            box_w = label_w - 1.2 * cm
            box_h = label_h - 0.7 * cm

            header_h = 1.05 * cm
            header_y = y_pos + box_h - header_h
            left_header_w = 3.6 * cm
            right_header_w = box_w - left_header_w

            c.setStrokeColor(colors.black)
            c.setLineWidth(0.8)
            c.rect(x_pos, header_y, box_w, header_h)

            if os.path.exists(logo_path):
                try:
                    img = ImageReader(logo_path)
                    c.drawImage(
                        img,
                        x_pos - 0.1 * cm,
                        header_y + 0.12 * cm,
                        width=3.2 * cm,
                        height=0.8 * cm,
                        preserveAspectRatio=True,
                        mask='auto'
                    )
                except Exception:
                    pass

            header_text = str(data['header_title'] or 'VIETNAM ZHONGJU').upper()
            c.setFont("Helvetica-Bold", 11)
            c.setFillColor(colors.HexColor('#0f294a'))
            c.drawCentredString(
                x_pos + left_header_w + (right_header_w / 2),
                header_y + 0.35 * cm,
                header_text
            )
            c.setFillColor(colors.black)

            material_formatted = str(data['material_name'] or '').replace('\n', '<br/>')
            style_lbl = ParagraphStyle('LblBold', fontName='Helvetica-Bold', fontSize=8.5, leading=10)
            style_val = ParagraphStyle('LblVal', fontName='Helvetica', fontSize=8.5, leading=10.5)
            style_foot = ParagraphStyle('LblFoot', fontName='Helvetica-Bold', fontSize=8.5, leading=10, alignment=1)

            t_data = [
                [Paragraph("PO Number", style_lbl), ":", Paragraph(str(data['po_number'] or ''), style_val)],
                [Paragraph("MATERIAL<br/>NAME", style_lbl), ":", Paragraph(material_formatted, style_val)],
                [Paragraph("Color", style_lbl), ":", Paragraph(str(data['color'] or ''), style_val)],
                [Paragraph("C/NO.", style_lbl), ":", Paragraph(str(data['c_no'] or ''), style_val)],
                [Paragraph("Q'TY", style_lbl), ":", Paragraph(str(data['qty'] or ''), style_val)],
                [Paragraph("G.W.", style_lbl), ":", Paragraph(str(data['gw'] or ''), style_val)],
                [Paragraph("N.W.", style_lbl), ":", Paragraph(str(data['nw'] or ''), style_val)],
                [Paragraph("Made In Indonesia", style_foot), "", ""]
            ]

            table = Table(t_data, colWidths=[2.7 * cm, 0.35 * cm, box_w - 3.05 * cm])
            table.setStyle(TableStyle([
                ('GRID', (0, 0), (-1, -2), 0.7, colors.black),
                ('BOX', (0, -1), (-1, -1), 0.7, colors.black),
                ('SPAN', (0, -1), (-1, -1)),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('LEFTPADDING', (0, 0), (-1, -1), 4),
                ('RIGHTPADDING', (0, 0), (-1, -1), 4),
                ('TOPPADDING', (0, 0), (-1, -1), 1.5),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 1.5),
            ]))

            _, th = table.wrap(box_w, header_y - y_pos)
            table.drawOn(c, x_pos, header_y - th)

        c.save()

        response = send_file(pdf_path, mimetype='application/pdf')
        response.headers["Content-Disposition"] = "inline; filename=Cetak_Label_Haris.pdf"
        return response

    except Exception as e:
        return f"Error Sistem (Cetak Label): {str(e)}"


# --- EKSPOR LAPORAN (EXCEL & PDF) ---
@app.route('/export_excel')
def export_excel():
    conn = get_db_connection()
    df = pd.read_sql_query(
        """SELECT
               header_title AS 'Header Label',
               po_number AS 'PO Number',
               material_name AS 'Material Name',
               color AS 'Color',
               c_no AS 'C/NO.',
               qty AS "Q'TY",
               gw AS 'G.W.',
               nw AS 'N.W.',
               CASE WHEN is_printed = 1 THEN 'Sudah Cetak' ELSE 'Belum Cetak' END AS 'Status Cetak',
               created_at AS 'Tanggal Input'
           FROM finish_good ORDER BY id DESC""",
        conn
    )
    conn.close()
    output = os.path.join(BASE_DIR, "Laporan_Produksi_Label.xlsx")
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, sheet_name='Data_Label', index=False)
        ws = writer.sheets['Data_Label']
        for col_cells in ws.columns:
            max_len = max(len(str(c.value or '')) for c in col_cells)
            ws.column_dimensions[col_cells[0].column_letter].width = min(max(max_len + 4, 14), 45)
    return send_file(output, as_attachment=True)


@app.route('/export_pdf_laporan')
def export_pdf_laporan():
    try:
        conn = get_db_connection()
        df = pd.read_sql_query("SELECT * FROM finish_good ORDER BY id DESC", conn)
        conn.close()

        pdf_path = os.path.join(BASE_DIR, "Laporan_Data_Label.pdf")
        doc = SimpleDocTemplate(
            pdf_path,
            pagesize=landscape(A4),
            rightMargin=1*cm, leftMargin=1*cm, topMargin=1*cm, bottomMargin=1*cm,
            title="Laporan Data Labeling System | Haris Project"
        )

        elements = []
        styles = getSampleStyleSheet()
        style_h = ParagraphStyle(
            'HeaderStyle', fontSize=8.5, fontName='Helvetica-Bold',
            textColor=colors.whitesmoke, alignment=1
        )
        style_b = ParagraphStyle(
            'BodyStyle', fontSize=8, fontName='Helvetica',
            alignment=1, leading=10
        )

        waktu_sekarang = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
        elements.append(Paragraph(f"<para align='right' size='8'>Dicetak pada: {waktu_sekarang}</para>", styles['Normal']))
        elements.append(Spacer(1, 0.4*cm))
        elements.append(Paragraph("<para align='center' size='13'><b>LAPORAN DATA LABELING SYSTEM DIGITAL</b></para>", styles['Normal']))
        elements.append(Spacer(1, 0.6*cm))

        headers = ['No', 'Header / Tujuan', 'PO Number', 'Material Name', 'Color', 'C/NO.', "Q'TY", 'G.W.', 'N.W.']
        data_tabel = [[Paragraph(f"<b>{h}</b>", style_h) for h in headers]]

        for i, row in df.iterrows():
            data_tabel.append([
                Paragraph(str(i + 1), style_b),
                Paragraph(str(row['header_title'] or ''), style_b),
                Paragraph(str(row['po_number'] or ''), style_b),
                Paragraph(str(row['material_name'] or '').replace('\n', '<br/>'), style_b),
                Paragraph(str(row['color'] or ''), style_b),
                Paragraph(str(row['c_no'] or ''), style_b),
                Paragraph(str(row['qty'] or ''), style_b),
                Paragraph(str(row['gw'] or ''), style_b),
                Paragraph(str(row['nw'] or ''), style_b)
            ])

        col_widths = [0.8*cm, 3.4*cm, 3.8*cm, 6.2*cm, 2.2*cm, 2.0*cm, 3.2*cm, 2.1*cm, 2.1*cm]
        tabel = Table(data_tabel, colWidths=col_widths, repeatRows=1)
        tabel.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#000080')),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
            ('TOPPADDING', (0, 0), (-1, -1), 5),
        ]))

        elements.append(tabel)
        doc.build(elements)

        response = send_file(pdf_path, mimetype='application/pdf')
        response.headers["Content-Disposition"] = "inline; filename=Laporan_Label_HarisProject.pdf"
        return response

    except Exception as e:
        return f"Terjadi kesalahan: {str(e)}"


@app.route('/download_template')
def download_template():
    candidates = [
        os.path.join(BASE_DIR, 'static', 'template_import_lengkap.xlsx'),
        os.path.join(BASE_DIR, 'template_import_lengkap.xlsx'),
        os.path.join(BASE_DIR, 'static', 'template_import.xlsx'),
        os.path.join(BASE_DIR, 'template_import.xlsx'),
    ]
    for path in candidates:
        if os.path.exists(path):
            return send_file(path, as_attachment=True, download_name='template_import_lengkap.xlsx')
    flash("File template Excel tidak ditemukan!", "warning")
    return redirect(url_for('index'))


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)