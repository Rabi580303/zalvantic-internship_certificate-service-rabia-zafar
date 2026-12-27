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

This will compile your project and store the build artifacts in the `dist/` directory. By default, the production build optimizes your application for performance and speed.

## Running unit tests

To execute unit tests with the [Vitest](https://vitest.dev/) test runner, use the following command:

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

For more information on using the Angular CLI, including detailed command references, visit the [Angular CLI Overview and Command Reference](https://angular.dev/tools/cli) page.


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
