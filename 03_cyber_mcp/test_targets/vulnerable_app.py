
import hashlib
import pickle
import requests
import sqlite3

# Test-only fake credentials
API_KEY = "sk_test_1234567890abcdef"
password = "demo_password_123"

def get_user(user_id):
    connection = sqlite3.connect("test.db")
    cursor = connection.cursor()

    # Intentionally unsafe SQL construction
    query = "SELECT * FROM users WHERE id = '%s'" % user_id
    cursor.execute(query)

    return cursor.fetchall()


def verify_password(password):
    # Intentionally weak hash
    return hashlib.md5(password.encode()).hexdigest()


def download_data(url):
    # Intentionally insecure TLS configuration
    return requests.get(url, verify=False)


def load_data(serialized_data):
    # Intentionally unsafe deserialization
    return pickle.loads(serialized_data)


def run_dynamic_code(user_input):
    # Intentionally unsafe dynamic execution
    return eval(user_input)
