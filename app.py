import psycopg2
import psycopg2.extras
from flask import Flask, render_template, request, jsonify, session
from config import DB_CONFIG, SECRET_KEY

app = Flask(__name__)
app.secret_key = SECRET_KEY

def get_db_connection():
    """Подключение к PostgreSQL БЕЗ обработки Unicode"""
    try:
        # Используем DSN строку вместо параметров для избежания проблем с кодировкой
        dsn = f"dbname={DB_CONFIG['database']} user={DB_CONFIG['user']} password={DB_CONFIG['password']} host={DB_CONFIG['host']} port={DB_CONFIG['port']}"
        conn = psycopg2.connect(dsn)
        conn.set_client_encoding('UTF8')
        return conn
    except Exception as e:
        print(f"❌ Ошибка подключения: {str(e)}")

def db_query(query, params=None, fetch=False):
    conn = get_db_connection()
    cursor = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
    try:
        cursor.execute(query, params or ())
        if fetch:
            result = cursor.fetchall()
        else:
            conn.commit()
            result = None
        return result
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        cursor.close()
        conn.close()

def init_db():
    try:
        if not db_query("SELECT 1 FROM pg_database WHERE datname = 'tech_support'", fetch=True):
            admin_conn = psycopg2.connect(host='localhost', database='postgres', user='postgres', password='new_password_123', port='5432')
            admin_conn.autocommit = True
            admin_conn.cursor().execute('CREATE DATABASE tech_support')
            admin_conn.close()
            
            import config
            config.DB_CONFIG['database'] = 'tech_support'
            print("✅ База данных tech_support создана")

        db_query('''
            CREATE TABLE IF NOT EXISTS users (
                user_id SERIAL PRIMARY KEY,
                username VARCHAR(50) UNIQUE NOT NULL,
                password VARCHAR(100) NOT NULL,
                full_name VARCHAR(100) NOT NULL,
                role VARCHAR(10) NOT NULL CHECK(role IN ('user', 'tech', 'admin')),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        db_query('''
            CREATE TABLE IF NOT EXISTS tickets (
                ticket_id SERIAL PRIMARY KEY,
                title VARCHAR(200) NOT NULL,
                description TEXT NOT NULL,
                category VARCHAR(50) DEFAULT 'General',
                status VARCHAR(20) DEFAULT 'Open' CHECK(status IN ('Open', 'In Progress', 'Resolved', 'Closed')),
                priority VARCHAR(20) DEFAULT 'Medium' CHECK(priority IN ('Low', 'Medium', 'High', 'Critical')),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                created_by INTEGER NOT NULL REFERENCES users(user_id),
                assigned_to INTEGER REFERENCES users(user_id),
                resolution TEXT,
                time_spent DECIMAL DEFAULT 0
            )
        ''')

        if not db_query("SELECT COUNT(*) FROM users", fetch=True)[0][0]:
            for user in [('admin', 'admin123', 'Администратор Системы', 'admin'),
                        ('tech1', 'tech123', 'Петров Алексей', 'tech'),
                        ('user1', 'user123', 'Иванов Иван', 'user')]:
                db_query("INSERT INTO users (username, password, full_name, role) VALUES (%s, %s, %s, %s)", user)
            print("✅ Тестовые пользователи добавлены")
        
        print("✅ База данных инициализирована успешно")
        
    except Exception as e:
        print(f"❌ Ошибка инициализации БД: {e}")

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/login', methods=['POST'])
def login():
    try:
        data = request.get_json()
        username = data.get('username', '').strip()
        password = data.get('password', '').strip()
        
        user = db_query('SELECT * FROM users WHERE username = %s AND password = %s', (username, password), fetch=True)
        
        if user:
            user = user[0]
            session['user_id'] = user['user_id']
            session['username'] = user['username']
            session['full_name'] = user['full_name']
            session['role'] = user['role']
            
            return jsonify({
                'success': True,
                'user': {
                    'id': user['user_id'],
                    'username': user['username'],
                    'full_name': user['full_name'],
                    'role': user['role']
                }
            })
        else:
            return jsonify({'success': False, 'message': 'Неверный логин или пароль'})
            
    except Exception as e:
        return jsonify({'success': False, 'message': f'Ошибка сервера: {str(e)}'}), 500

@app.route('/api/logout')
def logout():
    session.clear()
    return jsonify({'success': True, 'message': 'Вы успешно вышли из системы'})

@app.route('/api/tickets')
def get_tickets():
    try:
        if 'user_id' not in session:
            return jsonify({'success': False, 'message': 'Не авторизован'}), 401
        
        user_id = session['user_id']
        role = session['role']
        
        if role == 'user':
            tickets = db_query('''
                SELECT t.*, u1.full_name as created_by_name, u2.full_name as assigned_to_name 
                FROM tickets t 
                LEFT JOIN users u1 ON t.created_by = u1.user_id 
                LEFT JOIN users u2 ON t.assigned_to = u2.user_id 
                WHERE t.created_by = %s 
                ORDER BY t.created_at DESC
            ''', (user_id,), fetch=True)
        elif role == 'tech':
            tickets = db_query('''
                SELECT t.*, u1.full_name as created_by_name, u2.full_name as assigned_to_name 
                FROM tickets t 
                LEFT JOIN users u1 ON t.created_by = u1.user_id 
                LEFT JOIN users u2 ON t.assigned_to = u2.user_id 
                WHERE t.assigned_to = %s OR t.assigned_to IS NULL
                ORDER BY t.priority DESC, t.created_at DESC
            ''', (user_id,), fetch=True)
        else:
            tickets = db_query('''
                SELECT t.*, u1.full_name as created_by_name, u2.full_name as assigned_to_name 
                FROM tickets t 
                LEFT JOIN users u1 ON t.created_by = u1.user_id 
                LEFT JOIN users u2 ON t.assigned_to = u2.user_id 
                ORDER BY t.created_at DESC
            ''', fetch=True)
        
        return jsonify({'success': True, 'tickets': [dict(ticket) for ticket in tickets]})
        
    except Exception as e:
        return jsonify({'success': False, 'message': f'Ошибка загрузки заявок: {str(e)}'}), 500

@app.route('/api/tickets', methods=['POST'])
def create_ticket():
    try:
        if 'user_id' not in session:
            return jsonify({'success': False, 'message': 'Не авторизован'}), 401
        
        data = request.get_json()
        title = data.get('title', '').strip()
        description = data.get('description', '').strip()
        
        if not title or not description:
            return jsonify({'success': False, 'message': 'Заполните все поля'}), 400
        
        db_query('''
            INSERT INTO tickets (title, description, category, priority, created_by)
            VALUES (%s, %s, %s, %s, %s)
        ''', (title, description, data.get('category', 'General'), data.get('priority', 'Medium'), session['user_id']))
        
        return jsonify({'success': True, 'message': 'Заявка успешно создана'})
        
    except Exception as e:
        return jsonify({'success': False, 'message': f'Ошибка создания заявки: {str(e)}'}), 500

@app.route('/api/tickets/<int:ticket_id>/take', methods=['POST'])
def take_ticket(ticket_id):
    try:
        if 'user_id' not in session or session['role'] not in ['tech', 'admin']:
            return jsonify({'success': False, 'message': 'Недостаточно прав'}), 403
        
        db_query('''
            UPDATE tickets 
            SET assigned_to = %s, status = 'In Progress', updated_at = CURRENT_TIMESTAMP 
            WHERE ticket_id = %s
        ''', (session['user_id'], ticket_id))
        
        return jsonify({'success': True, 'message': 'Заявка взята в работу'})
            
    except Exception as e:
        return jsonify({'success': False, 'message': f'Ошибка взятия заявки: {str(e)}'}), 500

@app.route('/api/tickets/<int:ticket_id>', methods=['PUT'])
def update_ticket(ticket_id):
    try:
        if 'user_id' not in session or session['role'] == 'user':
            return jsonify({'success': False, 'message': 'Недостаточно прав'}), 403
        
        data = request.get_json()
        db_query('''
            UPDATE tickets 
            SET status = %s, resolution = %s, time_spent = %s, updated_at = CURRENT_TIMESTAMP 
            WHERE ticket_id = %s
        ''', (data.get('status'), data.get('resolution'), data.get('time_spent'), ticket_id))
        
        return jsonify({'success': True, 'message': 'Заявка обновлена'})
        
    except Exception as e:
        return jsonify({'success': False, 'message': f'Ошибка обновления заявки: {str(e)}'}), 500

# ДОБАВЛЕНО: Удаление заявки
@app.route('/api/tickets/<int:ticket_id>', methods=['DELETE'])
def delete_ticket(ticket_id):
    try:
        if 'user_id' not in session or session['role'] != 'admin':
            return jsonify({'success': False, 'message': 'Недостаточно прав'}), 403
        
        db_query('DELETE FROM tickets WHERE ticket_id = %s', (ticket_id,))
        
        return jsonify({'success': True, 'message': 'Заявка удалена'})
        
    except Exception as e:
        return jsonify({'success': False, 'message': f'Ошибка удаления заявки: {str(e)}'}), 500

# ДОБАВЛЕНО: Список специалистов
@app.route('/api/technicians')
def get_technicians():
    try:
        if 'user_id' not in session:
            return jsonify({'success': False, 'message': 'Не авторизован'}), 401
        
        technicians = db_query('''
            SELECT user_id, username, full_name 
            FROM users 
            WHERE role IN ('tech', 'admin')
            ORDER BY full_name
        ''', fetch=True)
        
        return jsonify({'success': True, 'technicians': [dict(tech) for tech in technicians]})
        
    except Exception as e:
        return jsonify({'success': False, 'message': f'Ошибка загрузки специалистов: {str(e)}'}), 500

@app.route('/api/stats')
def get_stats():
    try:
        if 'user_id' not in session:
            return jsonify({'success': False, 'message': 'Не авторизован'}), 401
        
        stats = db_query('''
            SELECT 
                COUNT(*) as total,
                SUM(CASE WHEN status = 'Open' THEN 1 ELSE 0 END) as open,
                SUM(CASE WHEN status = 'In Progress' THEN 1 ELSE 0 END) as in_progress,
                SUM(CASE WHEN status = 'Resolved' THEN 1 ELSE 0 END) as resolved,
                SUM(CASE WHEN status = 'Closed' THEN 1 ELSE 0 END) as closed,
                ROUND(AVG(time_spent), 1) as avg_time
            FROM tickets
        ''', fetch=True)[0]
        
        categories = db_query('SELECT category, COUNT(*) as count FROM tickets GROUP BY category', fetch=True)
        
        return jsonify({
            'success': True,
            'stats': dict(stats),
            'categories': [dict(cat) for cat in categories]
        })
        
    except Exception as e:
        return jsonify({'success': False, 'message': f'Ошибка загрузки статистики: {str(e)}'}), 500

@app.route('/api/check-auth')
def check_auth():
    if 'user_id' in session:
        return jsonify({
            'success': True,
            'user': {
                'id': session['user_id'],
                'username': session['username'],
                'full_name': session['full_name'],
                'role': session['role']
            }
        })
    return jsonify({'success': False})

if __name__ == '__main__':
    init_db()
    app.run(debug=True, port=5000)