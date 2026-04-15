import pytest
from httpx import AsyncClient, ASGITransport
from main import app, init_database, get_db_connection
import os

os.environ["API_KEY"] = "test-api-key"
os.environ["CONSUMER_KEY"] = "test-key"
os.environ["CONSUMER_SECRET"] = "test-secret"
os.environ["PASSKEY"] = "test-passkey"


@pytest.fixture(scope="function", autouse=True)
def setup_database():
    init_database()
    yield
    import sqlite3

    conn = sqlite3.connect("payments.db")
    conn.execute("DELETE FROM payments")
    conn.commit()
    conn.close()


@pytest.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.mark.asyncio
async def test_health_check(client):
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy", "service": "mpesa-stk-api"}


@pytest.mark.asyncio
async def test_stk_push_invalid_phone(client):
    response = await client.post(
        "/stk-push",
        json={"phone_number": "0712345678", "amount": 100},
        headers={"x-api-key": "test-api-key"},
    )
    assert response.status_code == 422
    assert "254XXXXXXXXX" in response.json()["detail"][0]["msg"]


@pytest.mark.asyncio
async def test_stk_push_invalid_amount(client):
    response = await client.post(
        "/stk-push",
        json={"phone_number": "254712345678", "amount": 0},
        headers={"x-api-key": "test-api-key"},
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_stk_push_amount_exceeds_limit(client):
    response = await client.post(
        "/stk-push",
        json={"phone_number": "254712345678", "amount": 200000},
        headers={"x-api-key": "test-api-key"},
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_get_payment_status_not_found(client):
    response = await client.get(
        "/payments/nonexistent", headers={"x-api-key": "test-api-key"}
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_list_payments(client):
    response = await client.get("/payments", headers={"x-api-key": "test-api-key"})
    assert response.status_code == 200
    assert isinstance(response.json(), list)


@pytest.mark.asyncio
async def test_callback(client):
    callback_data = {
        "Body": {
            "stkCallback": {
                "MerchantRequestID": "test-merchant",
                "CheckoutRequestID": "test-checkout",
                "ResultCode": 0,
                "ResultDesc": "Success",
                "CallbackMetadata": {
                    "Item": [
                        {"Name": "Amount", "Value": 100},
                        {"Name": "MpesaReceiptNumber", "Value": "ABC123"},
                        {"Name": "PhoneNumber", "Value": "254712345678"},
                    ]
                },
            }
        }
    }
    response = await client.post("/callback", json=callback_data)
    assert response.status_code == 200
    assert response.json()["ResultCode"] == 0
