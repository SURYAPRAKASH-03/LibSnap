from flask import request, render_template, Flask, redirect, url_for, session
import psycopg2 as postgres
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash

# This line is the critical fix.
app = Flask(__name__, static_folder="assets")
app.secret_key = 'libsnap_secret_key_for_sessions'

def get_db_connection():
    """Establishes a connection to the PostgreSQL database."""
    return postgres.connect(
        database="libsnap", user="postgres", password="root", port=5432, host="localhost"
    )

@app.route("/")
def index():
    """Redirects the root URL to the login page."""
    return redirect(url_for('login'))

@app.route("/signup", methods=['GET', 'POST'])
def signup():
    """Handles new user registration with error handling."""
    if request.method == 'POST':
        conn = get_db_connection()
        cursor = conn.cursor()
        
        roll_number = request.form['roll_number']
        email = request.form['email']
        password = request.form['password']

        hashed_password = generate_password_hash(password)

        table_query = '''
CREATE TABLE IF NOT EXISTS new_users (
    roll_number VARCHAR(30) PRIMARY KEY,
    email VARCHAR(255),
    password TEXT
)
'''
        cursor.execute(table_query)

        sql_query = '''INSERT INTO new_users (roll_number, email, password) VALUES (%s, %s, %s)'''
        try:
            cursor.execute(sql_query, (roll_number, email, hashed_password))
            conn.commit()
            return redirect(url_for('login'))
        except postgres.IntegrityError:
            conn.rollback()
            error = f"A user with Roll Number '{roll_number}' already exists."
            return render_template('index.html', error=error)
        finally:
            cursor.close()
            conn.close()

    return render_template('index.html')

@app.route("/login", methods=['GET', 'POST'])    
def login():
    """Handles user login with password checking and error feedback."""
    if request.method == 'POST':
        conn = get_db_connection()
        cursor = conn.cursor()
        
        roll_number = request.form['roll_number']
        password = request.form['password']
        
        login_query = '''SELECT roll_number, email, password FROM new_users WHERE roll_number = %s'''
        cursor.execute(login_query, (roll_number,))
        user = cursor.fetchone()
        cursor.close()
        conn.close()

        if user and check_password_hash(user[2], password):
            session['roll_number'] = user[0]
            session['email'] = user[1]
            return redirect(url_for('dashboard'))
        else:
            error = "Invalid roll number or password. Please try again."
            return render_template('login.html', error=error)
        
    return render_template('login.html')

@app.route("/dashboard")
def dashboard():
    """Renders the main student dashboard."""
    if 'roll_number' not in session:
        return redirect(url_for('login'))
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    roll_number_session = session['roll_number']
    
    borrowed_books_query = '''
        SELECT id, title, authors, due_date 
        FROM scanned_records 
        WHERE roll_number = %s AND (returned = FALSE OR returned IS NULL)
        ORDER BY due_date ASC
    '''
    cursor.execute(borrowed_books_query, (roll_number_session,))
    borrowed_books = cursor.fetchall()
    
    return_history_query = '''
        SELECT title, authors, returned_at 
        FROM scanned_records 
        WHERE roll_number = %s AND returned = TRUE
        ORDER BY returned_at DESC
        LIMIT 10
    '''
    cursor.execute(return_history_query, (roll_number_session,))
    return_history = cursor.fetchall()
    
    cursor.close()
    conn.close()
    
    return render_template(
        'dashboard.html', 
        borrowed_books=borrowed_books,
        return_history=return_history,
        user_email=session.get('email', 'N/A'),
        now=datetime.now()
    )

@app.route('/return_book/<int:book_id>', methods=['POST'])
def return_book(book_id):
    """API endpoint for a student to return a book from the dashboard."""
    if 'roll_number' not in session:
        return {'status': 'error', 'message': 'Authentication required'}, 401
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        update_query = '''
            UPDATE scanned_records 
            SET returned = TRUE, returned_at = CURRENT_TIMESTAMP 
            WHERE id = %s AND roll_number = %s AND (returned = FALSE OR returned IS NULL)
            RETURNING id
        '''
        cursor.execute(update_query, (book_id, session['roll_number']))
        result = cursor.fetchone()
        
        if result:
            conn.commit()
            return {'status': 'success', 'message': 'Book returned successfully'}
        else:
            return {'status': 'error', 'message': 'Book not found or already returned'}, 404
    except Exception as e:
        conn.rollback()
        return {'status': 'error', 'message': 'An internal error occurred'}, 500
    finally:
        cursor.close()
        conn.close()

if __name__ == '__main__':
    app.run(debug=True)