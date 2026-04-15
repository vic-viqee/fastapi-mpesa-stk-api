"""
M-Pesa STK Push API

A production-ready FastAPI application for M-Pesa STK Push payments
using the Safaricom Daraja API.
"""

import base64
import json
import logging
import os
import sqlite3
from datetime import datetime
from contextlib import asynccontextmanager
from typing import Optional

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, Header, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

CONSUMER_KEY = os.getenv("CONSUMER_KEY")
CONSUMER_SECRET = os.getenv("CONSUMER_SECRET")
BUSINESS_SHORTCODE = os.getenv("BUSINESS_SHORTCODE", "174379")
PASSKEY = os.getenv("PASSKEY")
BASE_URL = os.getenv("BASE_URL", "http://localhost:8000")
API_KEY = os.getenv("API_KEY")

DATABASE_PATH = "payments.db"

SANDBOX_URL = "https://sandbox.safaricom.co.ke"


def get_db_connection():
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_database():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            merchant_request_id TEXT,
            checkout_request_id TEXT UNIQUE,
            phone_number TEXT,
            amount INTEGER,
            status TEXT DEFAULT 'pending',
            result_code INTEGER DEFAULT -1,
            result_description TEXT,
            mpesa_receipt_number TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_database()
    logger.info("Database initialized")
    yield
    logger.info("Shutting down")


app = FastAPI(
    title="M-Pesa STK Push API",
    description="API for initiating M-Pesa STK Push payments",
    version="1.0.0",
    lifespan=lifespan,
)


class STKPushRequest(BaseModel):
    phone_number: str = Field(..., description="Phone number in format 254XXXXXXXXX")
    amount: int = Field(..., ge=1, le=150000, description="Amount in KES")
    account_reference: str = Field(default="Payment", max_length=20)
    transaction_desc: str = Field(default="M-Pesa Payment", max_length=100)

    @field_validator("phone_number")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        v = v.strip().replace(" ", "")
        if not v.startswith("254") or len(v) != 12:
            raise ValueError("Phone must be in format 254XXXXXXXXX")
        if not v[3:].isdigit():
            raise ValueError("Phone must contain only digits after 254")
        return v


class STKPushResponse(BaseModel):
    success: bool
    message: str
    checkout_request_id: Optional[str] = None
    merchant_request_id: Optional[str] = None


class PaymentStatusResponse(BaseModel):
    checkout_request_id: str
    status: str
    amount: Optional[int] = None
    mpesa_receipt_number: Optional[str] = None
    phone_number: Optional[str] = None
    result_description: Optional[str] = None


class MpesaCallback(BaseModel):
    Body: dict


async def get_access_token() -> Optional[str]:
    if not CONSUMER_KEY or not CONSUMER_SECRET:
        logger.error("M-Pesa credentials not configured")
        return None

    credentials = f"{CONSUMER_KEY}:{CONSUMER_SECRET}"
    encoded_credentials = base64.b64encode(credentials.encode()).decode()

    headers = {"Authorization": f"Basic {encoded_credentials}"}
    url = f"{SANDBOX_URL}/oauth/v1/generate?grant_type=client_credentials"

    async with httpx.AsyncClient() as client:
        try:
            response = await client.get(url, headers=headers, timeout=10.0)
            if response.status_code == 200:
                return response.json().get("access_token")
            logger.error(f"Auth failed: {response.status_code} - {response.text}")
        except Exception as e:
            logger.error(f"Auth error: {e}")
        return None


def verify_api_key(x_api_key: str = Header(...)) -> str:
    if not API_KEY:
        return x_api_key
    if x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid API key")
    return x_api_key


@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "mpesa-stk-api"}


@app.post("/stk-push", response_model=STKPushResponse)
async def stk_push(request: STKPushRequest, _api_key: str = Depends(verify_api_key)):
    token = await get_access_token()
    if not token:
        raise HTTPException(status_code=500, detail="Failed to retrieve access token")

    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    password_str = f"{BUSINESS_SHORTCODE}{PASSKEY}{timestamp}"
    password = base64.b64encode(password_str.encode()).decode()

    payload = {
        "BusinessShortCode": BUSINESS_SHORTCODE,
        "Password": password,
        "Timestamp": timestamp,
        "TransactionType": "CustomerPayBillOnline",
        "Amount": request.amount,
        "PartyA": request.phone_number,
        "PartyB": BUSINESS_SHORTCODE,
        "PhoneNumber": request.phone_number,
        "CallBackURL": f"{BASE_URL}/callback",
        "AccountReference": request.account_reference,
        "TransactionDesc": request.transaction_desc,
    }

    headers = {"Authorization": f"Bearer {token}"}
    url = f"{SANDBOX_URL}/mpesa/stkpush/v1/processrequest"

    async with httpx.AsyncClient() as client:
        try:
            response = await client.post(
                url, json=payload, headers=headers, timeout=30.0
            )
            response_data = response.json()

            if response.status_code == 200 and "CheckoutRequestID" in response_data:
                conn = get_db_connection()
                cursor = conn.cursor()
                cursor.execute(
                    """
                    INSERT INTO payments 
                    (merchant_request_id, checkout_request_id, phone_number, amount, status)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        response_data.get("MerchantRequestID", ""),
                        response_data["CheckoutRequestID"],
                        request.phone_number,
                        request.amount,
                        "initiated",
                    ),
                )
                conn.commit()
                conn.close()

                return STKPushResponse(
                    success=True,
                    message="Payment request sent. Check your phone to complete payment.",
                    checkout_request_id=response_data["CheckoutRequestID"],
                    merchant_request_id=response_data.get("MerchantRequestID"),
                )
            else:
                logger.error(f"STK Push failed: {response_data}")
                return STKPushResponse(
                    success=False,
                    message=response_data.get(
                        "errorMessage", "Failed to initiate payment"
                    ),
                )
        except Exception as e:
            logger.error(f"STK Push error: {e}")
            raise HTTPException(
                status_code=500, detail="Failed to process payment request"
            )


@app.post("/callback")
async def mpesa_callback(request: Request):
    try:
        data = await request.json()
        logger.info(f"Callback received: {data}")

        stk_callback = data.get("Body", {}).get("stkCallback", {})
        result_code = stk_callback.get("ResultCode")
        merchant_request_id = stk_callback.get("MerchantRequestID", "")
        checkout_request_id = stk_callback.get("CheckoutRequestID", "")

        conn = get_db_connection()
        cursor = conn.cursor()

        if result_code == 0:
            metadata = stk_callback.get("CallbackMetadata", {}).get("Item", [])

            def get_value(name: str):
                for item in metadata:
                    if item.get("Name") == name:
                        return item.get("Value")
                return None

            amount = get_value("Amount")
            receipt = get_value("MpesaReceiptNumber")
            phone = get_value("PhoneNumber")

            cursor.execute(
                """
                UPDATE payments 
                SET status = ?, result_code = ?, result_description = ?,
                    mpesa_receipt_number = ?, amount = COALESCE(?, amount),
                    phone_number = COALESCE(?, phone_number), updated_at = CURRENT_TIMESTAMP
                WHERE checkout_request_id = ?
                """,
                (
                    "completed",
                    0,
                    "Payment successful",
                    receipt,
                    amount,
                    phone,
                    checkout_request_id,
                ),
            )

            logger.info(f"Payment Success: Receipt={receipt}, Amount={amount}")
        else:
            result_desc = stk_callback.get("ResultDesc", "Payment failed")
            cursor.execute(
                """
                UPDATE payments 
                SET status = ?, result_code = ?, result_description = ?, updated_at = CURRENT_TIMESTAMP
                WHERE checkout_request_id = ?
                """,
                ("failed", result_code, result_desc, checkout_request_id),
            )
            logger.warning(f"Payment Failed: Code={result_code}, Desc={result_desc}")

        conn.commit()
        conn.close()

    except Exception as e:
        logger.error(f"Callback error: {e}")

    return {"ResultCode": 0, "ResultDesc": "Success"}


@app.get("/payments/{checkout_request_id}", response_model=PaymentStatusResponse)
async def get_payment_status(
    checkout_request_id: str, _api_key: str = Depends(verify_api_key)
):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM payments WHERE checkout_request_id = ?", (checkout_request_id,)
    )
    row = cursor.fetchone()
    conn.close()

    if not row:
        raise HTTPException(status_code=404, detail="Payment not found")

    return PaymentStatusResponse(
        checkout_request_id=row["checkout_request_id"],
        status=row["status"],
        amount=row["amount"],
        mpesa_receipt_number=row["mpesa_receipt_number"],
        phone_number=row["phone_number"],
        result_description=row["result_description"],
    )


@app.get("/payments")
async def list_payments(limit: int = 50, _api_key: str = Depends(verify_api_key)):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM payments ORDER BY created_at DESC LIMIT ?", (limit,))
    rows = cursor.fetchall()
    conn.close()

    return [
        {
            "checkout_request_id": row["checkout_request_id"],
            "status": row["status"],
            "amount": row["amount"],
            "mpesa_receipt_number": row["mpesa_receipt_number"],
            "phone_number": row["phone_number"],
            "created_at": row["created_at"],
        }
        for row in rows
    ]


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
