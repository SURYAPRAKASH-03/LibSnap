import cv2
from pyzbar.pyzbar import decode
import pyttsx3
import subprocess
import psycopg2 as postgres
from isbn_book_info import get_book_info
from email_alert import get_email, send_mail
import tkinter as tk
import threading
import webbrowser
from tkinter import ttk
from datetime import datetime

# --- DATABASE AND CORE FUNCTIONS ---
def get_db_connection():
    return postgres.connect(
        database="libsnap", user="postgres", password="root", port=5432, host="localhost"
    )

def create_table():
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        sql_query = '''
        CREATE TABLE IF NOT EXISTS scanned_records (
            id serial PRIMARY KEY,
            roll_number VARCHAR(30) NOT NULL,
            isbn_number VARCHAR(100),
            title VARCHAR(100),
            authors VARCHAR(300),
            pageCount INTEGER,
            categories VARCHAR(200),
            scanned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            due_date TIMESTAMP DEFAULT (CURRENT_TIMESTAMP + INTERVAL '15 days'),
            returned BOOLEAN DEFAULT FALSE,
            returned_at TIMESTAMP
        );
        '''
        cursor.execute(sql_query)
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"Error creating table: {e}")

def insert_data(qr_roll_no, isbn_number, title, authors, pageCount, categories):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        sql_query = '''
        INSERT INTO scanned_records (roll_number, isbn_number, title, authors, pageCount, categories) 
        VALUES (%s, %s, %s, %s, %s, %s); 
        '''
        cursor.execute(sql_query, (qr_roll_no, isbn_number, title, authors, pageCount, categories))
        conn.commit()
        conn.close()
        print(f"Data for Roll No '{qr_roll_no}' inserted successfully!")
    except Exception as e:
        print(f"Error inserting data: {e}")

# --- GUI APPLICATION GLOBALS ---
root = None 
main_frame = None

# --- GUI FUNCTIONS ---
def scan_qr():
    engine = pyttsx3.init()
    cap = cv2.VideoCapture(0)
    roll_no = None      
    isbn_number = None
    
    while True:
        ret, frame = cap.read()
        if not ret: break
       
        for barcode in decode(frame):
            barcode_data = barcode.data.decode('utf-8')
            if roll_no is None:
                roll_no = barcode_data
                engine.say(f'Roll Number {roll_no} scanned.'); engine.runAndWait()
            elif isbn_number is None:
                isbn_number = barcode_data
                engine.say('ISBN number scanned.'); engine.runAndWait()
                
                books_data = get_book_info(isbn_number)
                if 'error' in books_data:
                    engine.say("Book information not found."); engine.runAndWait()
                    isbn_number = None; continue

                title = books_data.get('title', 'N/A')
                authors = ', '.join(books_data.get('authors', ['N/A']))
                pageCount = books_data.get('pageCount')
                categories = ', '.join(books_data.get('categories', ['N/A']))

                insert_data(roll_no, isbn_number, title, authors, pageCount, categories)
                
                if root: root.after(0, show_borrow_ui)
                
                roll_no, isbn_number = None, None

        cv2.imshow("LibSnap - Barcode Scanner", frame)
        if cv2.waitKey(1) & 0xFF == ord('q'): break

    cap.release()
    cv2.destroyAllWindows()

def start_scan():
    threading.Thread(target=scan_qr, daemon=True).start() 

def stop_scan():
    if root: root.quit()

def dashboard_shortcut():
    webbrowser.open("http://localhost:5000")

def show_borrow_ui():
    for widget in main_frame.winfo_children(): widget.destroy()
    tk.Label(main_frame, text="Borrow Books", font=("Arial", 16, "bold")).grid(row=0, column=0, columnspan=2, pady=10)
    tk.Label(main_frame, text="Scan Student ID, then scan Book ISBN.", font=("Arial", 11)).grid(row=1, column=0, columnspan=2, pady=10)
    tk.Button(main_frame, text="Start Scanning", command=start_scan, font=("Arial", 12, "bold"), bg="#28a745", fg="white").grid(row=2, column=0, pady=20)
    tk.Button(main_frame, text="Stop Application", command=stop_scan, font=("Arial", 12, "bold"), bg="#dc3545", fg="white").grid(row=2, column=1, pady=20)
    tk.Label(main_frame, text="Currently Borrowed Books:", font=("Arial", 14, "bold")).grid(row=3, column=0, columnspan=2, pady=(20, 5), sticky="w")
    
    tree = ttk.Treeview(main_frame, columns=("Title", "Author", "Due Date", "Status"), show='headings', height=10)
    tree.heading("Title", text="Title"); tree.heading("Author", text="Author"); tree.heading("Due Date", text="Due Date"); tree.heading("Status", text="Status")
    tree.column("Title", width=250); tree.column("Author", width=200); tree.column("Due Date", width=120); tree.column("Status", width=120)
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('''SELECT title, authors, due_date FROM scanned_records WHERE returned = FALSE ORDER BY due_date ASC''')
        for book in cursor.fetchall():
            due = book[2]; status, tag = "On Time", "green"
            if due:
                days = (due.date() - datetime.now().date()).days
                if days < 0: status, tag = f"Overdue by {-days} days", "red"
                elif days < 3: status, tag = f"Due in {days} days", "orange"
            tree.insert("", tk.END, values=(book[0], book[1], due.strftime('%Y-%m-%d') if due else 'N/A', status), tags=(tag,))
    finally:
        if 'conn' in locals() and conn: conn.close()
    
    tree.tag_configure('red', foreground='red'); tree.tag_configure('orange', foreground='orange'); tree.tag_configure('green', foreground='green')
    tree.grid(row=4, column=0, columnspan=2, sticky='nsew')

def show_return_ui():
    for widget in main_frame.winfo_children(): widget.destroy()
    tk.Label(main_frame, text="Return Books", font=("Arial", 16, "bold")).grid(row=0, column=0, columnspan=2, pady=10)
    msg_label = tk.Label(main_frame, text="", font=("Arial", 11))
    msg_label.grid(row=3, column=0, columnspan=2, pady=10)

    def return_book_action():
        selected = tree.selection()
        if not selected:
            msg_label.config(text="Please select a book to return.", fg="red"); return
        book_id = tree.item(selected[0])['values'][0]
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute('''UPDATE scanned_records SET returned = TRUE, returned_at = CURRENT_TIMESTAMP WHERE id = %s RETURNING title;''', (book_id,))
            res = cursor.fetchone()
            if res:
                conn.commit()
                msg_label.config(text=f"Book '{res[0]}' returned successfully!", fg="green")
                tree.delete(selected[0])
        finally:
            if 'conn' in locals() and conn: conn.close()
            
    tree = ttk.Treeview(main_frame, columns=("ID", "Title", "Author"), show='headings', selectmode='browse', height=15)
    tree.heading("ID", text="ID"); tree.heading("Title", text="Title"); tree.heading("Author", text="Author")
    tree.column("ID", width=50); tree.column("Title", width=300); tree.column("Author", width=250)
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('''SELECT id, title, authors FROM scanned_records WHERE returned = FALSE ORDER BY title ASC''')
        for book in cursor.fetchall():
            tree.insert("", tk.END, values=book)
    finally:
        if 'conn' in locals() and conn: conn.close()

    tree.grid(row=1, column=0, columnspan=2, sticky='nsew')
    tk.Button(main_frame, text="Return Selected Book", command=return_book_action, font=("Arial", 12, "bold"), bg="#007bff", fg="white").grid(row=2, column=0, columnspan=2, pady=20)

# --- APPLICATION ENTRY POINT ---
if __name__ == "__main__":
    create_table()
    
    root = tk.Tk()
    root.title("LibSnap - Kiosk")
    root.geometry("950x700")
    
    header_frame = tk.Frame(root, bg="#343a40"); header_frame.pack(side="top", fill="x")
    tk.Label(header_frame, text="LibSnap", font=("Arial", 24, "bold"), bg="#343a40", fg="white").pack(pady=10)

    nav_frame = tk.Frame(root, width=200); nav_frame.pack(side="left", fill="y", padx=10, pady=10)
    main_frame = tk.Frame(root); main_frame.pack(side="right", fill="both", expand=True, padx=10, pady=10)

    btn_style = {"font": ("Arial", 12), "width": 15, "pady": 10}
    tk.Button(nav_frame, text="Borrow Books", command=show_borrow_ui, **btn_style).pack(pady=10)
    tk.Button(nav_frame, text="Return Books", command=show_return_ui, **btn_style).pack(pady=10)
    tk.Button(nav_frame, text="Web Dashboard", command=dashboard_shortcut, **btn_style).pack(pady=10)

    show_borrow_ui()
    root.mainloop()