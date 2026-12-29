from importlib import import_module

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Существующие в БД пользователи
users = [
    {
        'id': 1,
        'name': 'Ivan Ivanov',
        'age': 20,
        'male': True,
    },
    {
        'id': 2,
        'name': 'Petr Petrov',
        'age': 21,
        'male': True,
    },
]


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv('DB_ADDR', 'localhost')
    monkeypatch.setenv('DB_USER', 'test')
    monkeypatch.setenv('DB_PASSWORD', 'test')
    monkeypatch.setenv('DB_NAME', 'test')

    from user_backend.__main__ import app
    from user_backend.models.base import Base
    from user_backend.models.user import User

    session = import_module('user_backend.db.session')
    engine = create_engine(f'sqlite:///{tmp_path / "test.db"}')
    maker = sessionmaker(bind=engine)
    monkeypatch.setattr(session, 'engine', engine)
    monkeypatch.setattr(session, '_session', maker)

    try:
        Base.metadata.create_all(engine)
        with maker.begin() as db:
            db.add_all([User(**user) for user in users])

        with TestClient(app) as test_client:
            yield test_client
    finally:
        engine.dispose()


def test_get_existed_user(client):
    """Получение существующего пользователя"""
    response = client.get('/api/v1/users/1')
    assert response.status_code == 200
    assert response.json() == users[0]

    response = client.get('/api/v1/users/')
    assert response.status_code == 200
    assert sorted(response.json(), key=lambda user: user['id']) == users


def test_get_unexisted_user(client):
    """Получение несуществующего пользователя"""
    response = client.get('/api/v1/users/999')
    assert response.status_code == 404
    assert response.json() == {'detail': 'User not found'}


def test_create_user_with_valid_data(client):
    """Создание пользователя с корректными данными"""
    data = {'name': 'New User', 'age': 18, 'male': False}
    response = client.post('/api/v1/users/', json=data)
    assert response.status_code == 201
    user_id = response.json()
    assert isinstance(user_id, int)
    assert user_id not in {user['id'] for user in users}

    response = client.get(f'/api/v1/users/{user_id}')
    assert response.status_code == 200
    assert response.json() == {'id': user_id, **data}


def test_create_user_with_invalid_age(client):
    """Создание пользователя с некорректным возрастом"""
    data = {'name': 'Another User', 'age': 'invalid', 'male': True}
    response = client.post('/api/v1/users/', json=data)
    assert response.status_code == 422


def test_update_user_name(client):
    """Изменение имени пользователя"""
    data = {'name': 'Updated Name'}
    response = client.put('/api/v1/users/2', json=data)
    assert response.status_code == 204

    response = client.get('/api/v1/users/2')
    assert response.status_code == 200
    assert response.json() == {**users[1], **data}


def test_delete_user(client):
    """Удаление пользователя"""
    response = client.delete('/api/v1/users', params={'user_id': 1})
    assert response.status_code == 204
    assert response.content == b''

    response = client.get('/api/v1/users/1')
    assert response.status_code == 404
    assert response.json() == {'detail': 'User not found'}
