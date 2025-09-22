# test_borrow.py
# This script simulates scanning a student ID and a book ISBN to test the borrowing functionality.

from main import insert_data
from isbn_book_info import get_book_info

def simulate_borrowing(roll_no, isbn):
    """Simulates the entire borrowing process without using the camera."""
    print("--- Starting Simulated Borrowing ---")
    print(f"Test Roll Number: {roll_no}")
    print(f"Test ISBN: {isbn}")

    # 1. Fetch book info using the ISBN
    print("\nFetching book information from APIs...")
    book_data = get_book_info(isbn)

    if 'error' in book_data:
        print(f"Error fetching book data: {book_data['error']}")
        return

    title = book_data.get('title', 'N/A')
    # The authors field can be a list, so we join it into a string
    authors = ', '.join(book_data.get('authors', ['N/A']))
    page_count = book_data.get('pageCount')
    categories = ', '.join(book_data.get('categories', ['N/A']))
    
    print(f"Successfully fetched: '{title}' by {authors}")

    # 2. Insert the data into the database by calling the function from main.py
    print("\nInserting record into the database...")
    try:
        insert_data(roll_no, isbn, title, authors, page_count, categories)
        print("\n--- Simulation Successful ---")
        print("A new record should now be in your 'scanned_records' table.")
    except Exception as e:
        print("\n--- Simulation Failed ---")
        print(f"An error occurred during database insertion: {e}")

if __name__ == "__main__":
    # --- CONFIGURE YOUR TEST DATA ---
    # Use a roll number that exists in your `new_users` table to test email functionality.
    test_roll_no = "22adr011" 
    
    # Use a valid ISBN for a real book.
    # Some examples:
    # Harry Potter: "9780590353427"
    # The Hobbit: "9780140283334"
    test_isbn = "9780590353427"
    
    simulate_borrowing(test_roll_no, test_isbn)