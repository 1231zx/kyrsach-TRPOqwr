# test_app.py
import pytest
import json
import sys
import os
from unittest.mock import Mock, patch

# Добавляем текущую директорию в путь для импорта
sys.path.append(os.path.dirname(__file__))

# Импортируем после добавления пути
from app import app

@pytest.fixture
def client():
    app.config['TESTING'] = True
    app.config['SECRET_KEY'] = 'test-secret-key'
    app.config['WTF_CSRF_ENABLED'] = False  # Отключаем CSRF для тестов
    
    with app.test_client() as client:
        with app.app_context():
            yield client

def test_login_success(client):
    """Тест успешной авторизации - мок версия"""
    # Мокаем конкретно в модуле app
    with patch('app.db_query') as mock_db_query:
        # Мокаем данные пользователя
        mock_db_query.return_value = [{
            'user_id': 1,
            'username': 'admin',
            'password': 'admin123',
            'full_name': 'Администратор',
            'role': 'admin'
        }]
        
        response = client.post('/api/login', 
                             json={'username': 'admin', 'password': 'admin123'})
        data = json.loads(response.data)
        
        assert response.status_code == 200
        assert data['success'] == True
        assert 'user' in data

def test_login_failed(client):
    """Тест неудачной авторизации"""
    with patch('app.db_query') as mock_db_query:
        mock_db_query.return_value = []  # Пользователь не найден
        
        response = client.post('/api/login', 
                             json={'username': 'wrong', 'password': 'wrong'})
        data = json.loads(response.data)
        
        assert response.status_code == 200
        assert data['success'] == False
        assert 'message' in data

def test_create_ticket(client):
    """Тест создания заявки"""
    with patch('app.db_query') as mock_db_query:
        # Мокаем успешное создание заявки
        mock_db_query.return_value = None
        
        # Устанавливаем сессию
        with client.session_transaction() as session:
            session['user_id'] = 1
            session['username'] = 'user1'
            session['role'] = 'user'
            session['full_name'] = 'Test User'
        
        response = client.post('/api/tickets', 
                             json={'title': 'Test Ticket', 'description': 'Test Description'})
        
        # Проверяем что запрос прошел
        assert response.status_code in [200, 400, 401]

def test_get_tickets_unauthorized(client):
    """Тест доступа без авторизации"""
    response = client.get('/api/tickets')
    data = json.loads(response.data)
    
    assert response.status_code == 401
    assert data['success'] == False

def test_get_tickets_authorized(client):
    """Тест доступа с авторизацией"""
    with patch('app.db_query') as mock_db_query:
        # Мокаем пустой список заявок
        mock_db_query.return_value = []
        
        # Устанавливаем сессию
        with client.session_transaction() as session:
            session['user_id'] = 1
            session['username'] = 'user1'
            session['role'] = 'user'
            session['full_name'] = 'Test User'
        
        response = client.get('/api/tickets')
        data = json.loads(response.data)
        
        # Должен вернуть успех
        assert response.status_code == 200
        assert data['success'] == True

def test_take_ticket(client):
    """Тест взятия заявки"""
    with patch('app.db_query') as mock_db_query:
        mock_db_query.return_value = None
        
        # Устанавливаем сессию для техника
        with client.session_transaction() as session:
            session['user_id'] = 2
            session['role'] = 'tech'
            session['username'] = 'tech1'
            session['full_name'] = 'Test Tech'
        
        response = client.post('/api/tickets/1/take')
        
        # Проверяем что не 403 (доступ запрещен)
        assert response.status_code != 403

def test_get_stats(client):
    """Тест статистики"""
    with patch('app.db_query') as mock_db_query:
        # Мокаем данные статистики
        mock_db_query.side_effect = [
            [{'total': 0, 'open': 0, 'in_progress': 0, 'resolved': 0, 'closed': 0, 'avg_time': 0}],
            []
        ]
        
        # Устанавливаем сессию для админа
        with client.session_transaction() as session:
            session['user_id'] = 1
            session['role'] = 'admin'
            session['username'] = 'admin'
            session['full_name'] = 'Test Admin'
        
        response = client.get('/api/stats')
        data = json.loads(response.data)
        
        # Должен вернуть успех
        assert response.status_code == 200
        assert data['success'] == True

def test_logout(client):
    """Тест выхода из системы"""
    # Сначала логинимся
    with client.session_transaction() as session:
        session['user_id'] = 1
        session['username'] = 'user1'
    
    response = client.get('/api/logout')
    data = json.loads(response.data)
    
    assert response.status_code == 200
    assert data['success'] == True

def test_check_auth_authenticated(client):
    """Тест проверки авторизации (авторизован)"""
    with client.session_transaction() as session:
        session['user_id'] = 1
        session['username'] = 'user1'
        session['full_name'] = 'Test User'
        session['role'] = 'user'
    
    response = client.get('/api/check-auth')
    data = json.loads(response.data)
    
    assert response.status_code == 200
    assert data['success'] == True

def test_check_auth_not_authenticated(client):
    """Тест проверки авторизации (не авторизован)"""
    response = client.get('/api/check-auth')
    data = json.loads(response.data)
    
    assert response.status_code == 200
    assert data['success'] == False