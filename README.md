# FastAPI M-Pesa STK Push API

A production-ready FastAPI application for M-Pesa STK Push payments using the Safaricom Daraja API.

![Python](https://img.shields.io/badge/Python-3.12+-blue.svg)
![FastAPI](https://img.shields.io/badge/FastAPI-0.110+-green.svg)
![M-Pesa](https://img.shields.io/badge/M--Pesa-STK%20Push-orange.svg)

## Features

- **Async Architecture** - Non-blocking I/O with `httpx` and `asyncio`
- **Pydantic Validation** - Automatic request/response validation
- **SQLite Database** - Persistent payment tracking
- **API Key Authentication** - Secure endpoint access
- **OpenAPI Documentation** - Auto-generated API docs
- **Comprehensive Testing** - Unit and integration tests

## Project Structure

```
fastapi-mpesa-stk-api/
├── main.py              # Application entry point
├── test_main.py         # Unit tests
├── requirements.txt     # Dependencies
├── .env.example        # Environment template
├── .gitignore
└── README.md
```

## Setup

### Prerequisites

- Python 3.12+
- M-Pesa Developer Account ([Sign up](https://developer.safaricom.co.ke))

### Installation

1. **Clone and setup virtual environment**
```bash
git clone https://github.com/vic-viqee/fastapi-mpesa-stk-api.git
cd fastapi-mpesa-stk-api
python -m venv .venv
source .venv/bin/activate  # Linux/Mac
# or
.venv\Scripts\activate  # Windows
```

2. **Install dependencies**
```bash
pip install -r requirements.txt
```

3. **Configure environment variables**
```bash
cp .env.example .env
# Edit .env with your M-Pesa credentials
```

4. **Get M-Pesa credentials from [Safaricom Developer Portal](https://developer.safaricom.co.ke)**

5. **Update `.env` file**
```env
CONSUMER_KEY=your-consumer-key
CONSUMER_SECRET=your-consumer-secret
BUSINESS_SHORTCODE=174379
PASSKEY=your-passkey
BASE_URL=http://localhost:8000
API_KEY=your-secure-api-key
```

6. **Run the server**
```bash
uvicorn main:app --reload
```

7. **Access API documentation**
   - Swagger UI: http://localhost:8000/docs
   - ReDoc: http://localhost:8000/redoc

### Local Development with Ngrok

For callbacks to work locally:

1. Install ngrok: `npm install -g ngrok`
2. Start FastAPI: `uvicorn main:app --reload`
3. Start ngrok: `ngrok http 8000`
4. Update `.env`:
```env
BASE_URL=https://your-ngrok-url.ngrok-free.app
```

## API Endpoints

| Endpoint | Method | Description | Auth |
|----------|--------|-------------|------|
| `/health` | GET | Health check | No |
| `/stk-push` | POST | Initiate payment | API Key |
| `/callback` | POST | M-Pesa callback | No |
| `/payments/{id}` | GET | Get payment status | API Key |
| `/payments` | GET | List all payments | API Key |

## Usage Examples

### Initiate STK Push Payment

```bash
curl -X POST http://localhost:8000/stk-push \
  -H "Content-Type: application/json" \
  -H "x-api-key: your-api-key" \
  -d '{
    "phone_number": "254712345678",
    "amount": 100,
    "account_reference": "Order123",
    "transaction_desc": "Payment for order"
  }'
```

**Response:**
```json
{
  "success": true,
  "message": "Payment request sent. Check your phone to complete payment.",
  "checkout_request_id": "ws_123456789",
  "merchant_request_id": "123_456_789"
}
```

### Check Payment Status

```bash
curl http://localhost:8000/payments/ws_123456789 \
  -H "x-api-key: your-api-key"
```

**Response:**
```json
{
  "checkout_request_id": "ws_123456789",
  "status": "completed",
  "amount": 100,
  "mpesa_receipt_number": "ABC123456789",
  "phone_number": "254712345678",
  "result_description": "Payment successful"
}
```

### List All Payments

```bash
curl http://localhost:8000/payments?limit=10 \
  -H "x-api-key: your-api-key"
```

## Testing

```bash
pytest test_main.py -v
```

## M-Pesa Transaction Flow

```
┌──────────┐     ┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│  Client  │────▶│  FastAPI    │────▶│  Safaricom  │────▶│  User's     │
│  App     │     │  Server     │     │  API        │     │  Phone      │
└──────────┘     └─────────────┘     └─────────────┘     └─────────────┘
                        │                                       │
                        │                                       │
                        │◀──────────────Callback────────────────┘
                        ▼
                 ┌─────────────┐
                 │  SQLite     │
                 │  Database   │
                 └─────────────┘
```

## Environment Variables

| Variable | Description | Required |
|----------|-------------|----------|
| `CONSUMER_KEY` | Daraja API consumer key | Yes |
| `CONSUMER_SECRET` | Daraja API consumer secret | Yes |
| `BUSINESS_SHORTCODE` | Business shortcode | Yes |
| `PASSKEY` | M-Pesa passkey | Yes |
| `BASE_URL` | Public URL for callbacks | Yes |
| `API_KEY` | API authentication key | Recommended |
| `MPESA_ENVIRONMENT` | sandbox or production | No (default: sandbox) |

## Security Notes

- Never commit `.env` file to version control
- Use HTTPS in production
- Rotate API keys regularly
- Enable rate limiting for production

## License

MIT License
