import psycopg2, os
from dotenv import load_dotenv

load_dotenv()
url = os.getenv("DATABASE_URL")

try:
    conn = psycopg2.connect(url)
    print("Connected successfully!")
    conn.close()
except Exception as e:
    print("Connection failed:", e)
