from tests.conftest import ADMIN_CREDENTIALS


def test_health_endpoints(client):
    assert client.get('/health').status_code == 200
    assert client.get('/ready').status_code == 200
    security = client.get('/health')
    assert security.headers['x-content-type-options'] == 'nosniff'
    assert security.headers['x-frame-options'] == 'DENY'


def test_production_rejects_development_secrets():
    from app.config import Settings

    try:
        Settings(
            ENVIRONMENT="production",
            SECRET_KEY="change-this-to-a-secure-random-secret-key-in-production-min-32-chars",
            INITIAL_ADMIN_PASSWORD="DocuForgeAdmin2026!",
        ).validate_deployment_secrets()
    except ValueError:
        pass
    else:
        raise AssertionError("Production defaults must be rejected")


def test_login_returns_tokens_for_seed_admin(client):
    resp = client.post('/api/v1/auth/login', json=ADMIN_CREDENTIALS)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert 'access_token' in body
    assert 'refresh_token' in body
    assert body['token_type'] == 'bearer'


def test_current_user_endpoint_works(client):
    login = client.post('/api/v1/auth/login', json=ADMIN_CREDENTIALS)
    token = login.json()['access_token']
    resp = client.get('/api/v1/auth/me', headers={'Authorization': f'Bearer {token}'})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body['email'] == 'admin@docuforge.ai'
    assert body['role_name'] == 'super_admin'


def test_refresh_rotates_tokens(client):
    login = client.post('/api/v1/auth/login', json=ADMIN_CREDENTIALS)
    refresh_token = login.json()['refresh_token']
    resp = client.post('/api/v1/auth/refresh', json={'refresh_token': refresh_token})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body['refresh_token'] != refresh_token
    assert body['access_token']


def test_logout_revokes_session_tokens(client):
    login = client.post('/api/v1/auth/login', json=ADMIN_CREDENTIALS)
    access_token = login.json()['access_token']
    refresh_token = login.json()['refresh_token']
    logout = client.post('/api/v1/auth/logout', json={'refresh_token': refresh_token}, headers={'Authorization': f'Bearer {access_token}'})
    assert logout.status_code == 200, logout.text
    me = client.get('/api/v1/auth/me', headers={'Authorization': f'Bearer {access_token}'})
    assert me.status_code == 401


def test_protected_route_requires_authentication(client):
    resp = client.get('/api/v1/users')
    assert resp.status_code == 401


def test_admin_token_can_access_users(client):
    login = client.post('/api/v1/auth/login', json=ADMIN_CREDENTIALS)
    token = login.json()['access_token']
    resp = client.get('/api/v1/users', headers={'Authorization': f'Bearer {token}'})
    assert resp.status_code == 200
    data = resp.json()
    assert any(item['email'] == 'admin@docuforge.ai' for item in data)


def test_department_duplicate_name_returns_conflict(client):
    login = client.post('/api/v1/auth/login', json=ADMIN_CREDENTIALS)
    token = login.json()['access_token']
    payload = {'name': 'Platform Engineering Test', 'code': 'PLATTEST', 'description': 'Conflict check'}
    first = client.post('/api/v1/departments', json=payload, headers={'Authorization': f'Bearer {token}'})
    assert first.status_code == 200, first.text
    second = client.post('/api/v1/departments', json=payload, headers={'Authorization': f'Bearer {token}'})
    assert second.status_code == 409, second.text


def test_template_duplicate_code_returns_conflict(client):
    login = client.post('/api/v1/auth/login', json=ADMIN_CREDENTIALS)
    token = login.json()['access_token']
    payload = {'name': 'Duplicate Template Check', 'code': 'DUP-TEMPLATE-001', 'description': 'Conflict check'}
    first = client.post('/api/v1/templates', json=payload, headers={'Authorization': f'Bearer {token}'})
    assert first.status_code == 200, first.text
    second = client.post('/api/v1/templates', json=payload, headers={'Authorization': f'Bearer {token}'})
    assert second.status_code == 409, second.text


def test_insufficient_role_gets_403_not_500(client, admin_headers):
    from tests.test_documents_api import _developer_headers

    developer = _developer_headers(client, admin_headers)
    resp = client.post('/api/v1/departments', json={'name': 'Nope', 'code': 'NOPE'}, headers=developer)
    assert resp.status_code == 403
    assert resp.json()['error']['code'] == 'FORBIDDEN'
