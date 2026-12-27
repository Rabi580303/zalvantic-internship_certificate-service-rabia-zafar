# CertificateGenerator

This project was generated using [Angular CLI](https://github.com/angular/angular-cli) version 22.2.3.

## Development server

To start a local development server, run:

```bash
ng serve
```

Once the server is running, open your browser and navigate to `http://localhost:4200/`. The application will automatically reload whenever you modify any of the source files.

## Code scaffolding

Angular CLI includes powerful code scaffolding tools. To generate a new component, run:

```bash
ng generate component component-name
```

For a complete list of available schematics (such as `components`, `directives`, or `pipes`), run:

```bash
ng generate --help
```

## Building

To build the project run:

```bash
ng build
```

This will compile the project and store the build artifacts in the `dist/` directory.

## Running unit tests

To execute Angular unit tests, use:

```bash
ng test
```

## Running end-to-end tests

For end-to-end (e2e) testing, run:

```bash
ng e2e
```

Angular CLI does not come with an end-to-end testing framework by default. You can choose one that suits your needs.

## Additional Resources

For more information on using the Angular CLI, visit the [Angular CLI Overview and Command Reference](https://angular.dev/tools/cli).

---

## Backend API Security (Week 7)

The Python certificate service includes security protections to prevent unauthorized access and misuse.

### Security Features

- **API Key Authentication:** Protected API endpoints require an `X-API-Key` header.
- **Secure Key Storage:** API keys are stored as SHA-256 hashes instead of plain-text secrets.
- **Rate Limiting:** Each API key is limited to 60 requests per 60-second window.
- **Audit Logging:** Important actions, including certificate generation, template uploads, bulk job submissions, and certificate revocation, are recorded.
- **Certificate Revocation:** Authorized users can revoke certificates. The public verification page displays revoked certificates as revoked.

### Protected API Endpoints

- `GET /templates`
- `POST /templates`
- `POST /documents`
- `POST /bulk`
- `GET /bulk/{job_id}`
- `GET /bulk/{job_id}/download`
- `POST /certificates/{verification_id}/revoke`

The certificate verification endpoint `GET /verify/{verification_id}` remains publicly accessible.

### Security Testing

The backend security tests cover:

- Missing, invalid, and revoked API keys.
- Rate-limit enforcement.
- Certificate revocation.
- Audit logging.
- Existing certificate verification and bulk-generation functionality.

Run the backend tests from the Python service directory:

```powershell
python -m pytest -q
```

### OWASP Security Relevance

The implemented protections address security concerns related to:

- **A01: Broken Access Control** — API key authentication and authorization.
- **A02: Cryptographic Failures** — Hashing API keys before storage.
- **A04: Insecure Design** — Rate limiting and abuse prevention.
- **A09: Security Logging and Monitoring** — Audit logs of important actions.

These are targeted protections, not a claim of complete OWASP compliance.

---

## Week 1: Generate a Certificate PDF

The first week focused on generating one professional certificate PDF using Python.

### Technologies
- HTML: Defines the certificate structure and content.
- CSS: Controls the certificate design and layout.
- Jinja2: Inserts dynamic information into the HTML template.
- WeasyPrint: Converts the HTML and CSS into a PDF.

### Project Files
- `src/app/python-certificate/app.py`
- `src/app/python-certificate/templates/certificate.html`
- `src/app/python-certificate/static/style.css`

### Run the Certificate Generator

Open PowerShell in the Python certificate directory:

```powershell
cd src/app/python-certificate
python app.py
```

The generated PDF is saved in the `output` directory.

## Week 8: Make It Shippable

The project is packaged and prepared for reliable deployment, bulk certificate generation, testing, and continuous integration.

### 1. Docker Setup

The Python backend uses Docker Compose to run three services:

- **API:** Runs the FastAPI application.
- **Redis:** Stores background job information.
- **Worker:** Processes bulk certificate-generation jobs.

Requirements:

- Docker Desktop
- Docker Compose

Open PowerShell in the backend directory:

```powershell
cd src/app/python-certificate
```

Set the `CERTIFICATE_SECRET_KEY` environment variable to a secure secret before starting the services. Keep the same secret across restarts so existing certificate signatures can still be verified. Never commit this secret to GitHub.

Build and start the services:

```powershell
docker compose up --build -d
```

Check the services:

```powershell
docker compose ps
```

Open the API documentation:

http://localhost:8000/docs

### 2. Bulk Certificate Generation

The backend supports background generation of multiple certificates.

To generate a bulk batch:

1. Open `http://localhost:8000/docs`.
2. Find `POST /bulk`.
3. Enter the certificate records and template ID.
4. Submit the request with a valid API key.
5. Copy the returned job ID.
6. Check job progress using `GET /bulk/{job_id}`.
7. Download the completed ZIP using `GET /bulk/{job_id}/download`.

The worker processes the certificates in the background and packages the generated PDFs into a ZIP file.

### 3. Load Testing

The project includes `load_test.py`, which uses HTTPX to send concurrent requests to the public certificate verification endpoint.

Before running the test, replace the placeholder certificate ID in `load_test.py` with an existing certificate ID.

Run:

```powershell
python load_test.py
```

The script reports:

- Total requests.
- Successful and failed requests.
- Average response time.
- Total test time.

### 4. Backend Tests

Run the backend tests from the Python service directory:

```powershell
python -m pip install pytest httpx
python -m pytest -q
```

### 5. GitHub Actions CI

The GitHub Actions workflow is located at:

`.github/workflows/ci.yml`

It automatically runs on pushes and pull requests.

The workflow:

- Sets up Python 3.12.
- Installs required system dependencies for WeasyPrint.
- Installs Python project dependencies.
- Runs the backend test suite.

### 6. Stop Docker Services

To stop the running containers:

```powershell
docker compose down
```

The database and output directories are mounted as local volumes, so their contents are retained when the containers are stopped.