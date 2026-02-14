
import psycopg2
from config import DB_CONFIG

try:
    conn = psycopg2.connect(**DB_CONFIG)
    print("✅ Подключение к PostgreSQL успешно!")
    
    cursor = conn.cursor()
    cursor.execute("SELECT version();")
    print(f"Версия: {cursor.fetchone()[0]}")
    
    cursor.close()
    conn.close()
except Exception as e:
    print(f"❌ Ошибка: {e}")