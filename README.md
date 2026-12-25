
# Yeslek Mail

Yeslek Mail is an email delivery and management platform
designed for transactional emails, email templates,
contacts, sender domains and API integrations.

## Technology Stack

- Python
- Flask
- Jinja2
- PostgreSQL
- SQLAlchemy
- Redis
- Celery
- Postfix / SMTP
- Flask-Login
- Flask-WTF
- Flask-Limiter
- Docker
- Google Cloud Run

## Project Structure

```text
yeslek-mail/
├── forms/
├── l10n/
│   ├── fr.json
│   └── en.json
├── migrations/
├── models/
├── routes/
│   ├── auth.py
│   ├── auth_preview.py
│   └── dashboard.py
├── services/
│   ├── email_service.py
│   └── otp_service.py
├── static/
│   ├── css/
│   └── js/
├── templates/
│   ├── auth/
│   ├── components/
│   ├── dashboard/
│   └── layouts/
├── .dockerignore
├── .env
├── .gitignore
├── app.py
├── config.py
├── extensions.py
├── cloudbuild.yaml
├── docker-compose.local.yml
├── Dockerfile
├── requirements.txt
└── README.md
```

## Local Installation

Create a Python virtual environment:

```powershell
python -m venv .venv
```

Install project dependencies:

```powershell
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Environment Configuration

Create a local `.env` file.

```dotenv
APP_ENV=development
PREVIEW_ONLY=true
SESSION_COOKIE_SECURE=false

SECRET_KEY=
OTP_PEPPER=

DATABASE_URL=
REDIS_URL=

SMTP_HOST=
SMTP_PORT=587
SMTP_USERNAME=
SMTP_PASSWORD=
SMTP_FROM_EMAIL=
SMTP_FROM_NAME=Yeslek Mail

SMTP_USE_TLS=true
SMTP_USE_SSL=false
```

Generate independent secret keys using:

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

Never commit environment files containing secrets.

## Run the Application

```powershell
& .\.venv\Scripts\python.exe app.py
```

Local application:

http://127.0.0.1:5000

## Application Routes

| Route | Description |
|---|---|
| / | Application entry point |
| /auth/login | Email authentication |
| /auth/otp | OTP verification |
| /auth/resend-otp | Resend verification code |
| /dashboard | Private dashboard |
| /dashboard/preview | Local demo dashboard |
| /health | Application health |
| /ready | Service readiness |

## Authentication

The authentication flow uses email-based OTP verification.

1. Enter an email address.
2. Request a verification code.
3. Enter the four-digit OTP.
4. Verify the OTP.
5. Create an authenticated session.
6. Access the dashboard.

## Preview Mode

Preview mode is restricted to local development.

```dotenv
PREVIEW_ONLY=true
```

The demonstration OTP is `1234`.

Preview mode does not authenticate real users or send emails.

Never enable preview mode in production.

## Real Authentication

Configure PostgreSQL, Redis and SMTP before enabling
real authentication.

```dotenv
PREVIEW_ONLY=false
```

An active user account must exist in PostgreSQL.

## Database Migrations

After configuring the database:

```powershell
& .\.venv\Scripts\python.exe -m flask --app app db upgrade
```

## Security

Implemented or planned security controls:

- CSRF protection
- Redis-based rate limiting
- HMAC-SHA256 OTP hashing
- OTP expiration
- Single-use OTP verification
- Account status verification
- Secure session cookies
- HTTPS enforcement in production
- Argon2 password hashing
- Hashed API keys
- Database transaction management
- Email delivery deduplication
- GDPR compliance controls

## Languages

Supported languages:

- French
- English

Translation files are stored in the `l10n/` directory.

## Roadmap

- [x] Project architecture
- [x] Flask application
- [x] Dashboard preview
- [x] Login interface
- [x] OTP interface
- [ ] Authentication integration testing
- [ ] PostgreSQL migrations validation
- [ ] SMTP delivery testing
- [ ] Email sending dashboard
- [ ] Email history
- [ ] Email templates
- [ ] Contact management
- [ ] Domain verification
- [ ] SPF, DKIM and DMARC
- [ ] API key management
- [ ] REST API
- [ ] Webhooks
- [ ] Delivery statistics
- [ ] Production deployment

## Production Deployment

Target infrastructure:

- Google Cloud Run
- Google Cloud SQL
- Redis
- Docker
- Postfix / SMTP
- Google Secret Manager

Production domain:

https://mail.yeslek.com

## License

Proprietary software.

Copyright (c) 2026 Yeslek.

All rights reserved.
