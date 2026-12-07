# IT312 Final Project Live Demonstration & Panel Defense Script
**Project Title:** DNSC e-Clearance Hub (Track A)  
**Institution:** Davao del Norte State College (DNSC), New Visayas, Panabo City, Davao del Norte 8105  
**Course:** IT312 – Systems Integration and Architecture (1st Semester, AY 2026–2027)  
**Allocated Time:** 10-Minute Live System Demonstration + 5-Minute Panel Q&A  

---

## Part 1: Team Roles & Presentation Sequence

| Speaker | Member Name | Role & Ownership | Presentation Focus |
|---|---|---|---|
| **Speaker 1** | Earl John Plaza | Systems Architect & Infrastructure Lead (Role 1) | Architecture overview, JWT token cryptography, SLA calculation engine |
| **Speaker 2** | Yori Mendoza | Data Ingestion & Quarantine Pipeline (Role 4) | Multi-format drop folder ingestion, HMAC verification, quarantine audit log |
| **Speaker 3** | Gabriel Anthony Bongcac | Upstream APIs & RBAC Integration (Role 3) | Registrar REST client, transient 503 retry, Nager.Date holiday SLA |
| **Speaker 4** | Jeboy Suganob | Security & Cryptography Specialist (Role 2) | RBAC access control, live SHA-256 DB state fingerprinting, 409 Conflict revocation |
| **Speaker 5** | Julia Narvasa | Frontend, QA Suite & Documentation (Role 5) | Responsive SPA UI, smart search filter, offline QR code, rating evaluation |

---

## Part 2: Minute-by-Minute Live Demonstration Timeline (10 Minutes)

### Minute 00:00 – 01:30 | Introduction & Architecture Overview (Speaker 1: Earl John Plaza)
- **Verbal Delivery:**
  "Good day, esteemed panel members and course instructors. We are Set C Group 1, presenting the DNSC e-Clearance Hub for Davao del Norte State College.
  Legacy student clearance across DNSC has historically relied on physical paper forms routed through the Library, Accounting, OSA, and Registrar. This resulted in long queues, lost records, signature forgery, and lack of statutory SLA tracking.
  Our solution is an automated, tamper-resilient clearance hub built on Python 3.12 and FastAPI. It integrates upstream Registrar REST endpoints, HMAC-SHA256 authenticated XML and CSV file drops, role-based departmental access, and cryptographically verifiable JWT clearance slips."
- **Screen Action:** Display System Architecture Diagram and open browser to `http://127.0.0.1:8000`.

---

### Minute 01:30 – 03:30 | Multi-Format Ingestion & Quarantine Pipeline (Speaker 2: Yori Mendoza)
- **Verbal Delivery:**
  "We will now demonstrate automated data ingestion on Tab 4: Admin & Ingestion. 
  Our ingestion pipeline monitors the drop folder for nightly Library XML exports and daily Accounting CSV balance sheets. To guarantee data authenticity, every file is verified against companion HMAC-SHA256 manifest signatures before processing.
  Malformed records—such as negative fines, invalid student ID patterns, corrupted amounts, or unmapped program codes—are rejected immediately and written to the Quarantine Audit Log with plain-text source identifiers and exact failure reasons in compliance with NIST SP 800-92."
- **Screen Action:**
  1. Log in with `registrar_admin` / `RegAdmin!2025`.
  2. Navigate to **Admin & Ingestion**.
  3. Click **Trigger Ingestion Pipeline**.
  4. Point out the populated Quarantine Audit Log displaying rejected LOA students and malformed records.

---

### Minute 03:30 – 05:00 | Student Self-Service & Statutory Holiday Compliance (Speaker 3: Gabriel Anthony Bongcac)
- **Verbal Delivery:**
  "Moving to Tab 1: Student Clearance, students can view their consolidated status across all college departments.
  Notice the Statutory Compliance Window. Under institutional mandates, clearance must be resolved within 10 business days. Our system connects to the Nager.Date Philippine Public Holidays API to dynamically exclude weekends and official Philippine holidays. If the external holiday API is unreachable, an automated offline fallback maintains statutory compliance without interrupting service."
- **Screen Action:**
  1. Click **Student Clearance**.
  2. Enter Student ID `2026-29417` (Mark Navarro) and click **Lookup Status**.
  3. Highlight the calculated clearance deadline and remaining business days.
  4. Display the active departmental deficiencies table.

---

### Minute 05:00 – 07:00 | Departmental RBAC, Smart Search & Office Sign-Off (Speaker 5: Julia Narvasa)
- **Verbal Delivery:**
  "On Tab 2: Office Sign-Off, departmental staff access their dedicated hold queues enforced by HTTP Basic Auth RBAC.
  Notice our Smart Search Filter: as staff type any student ID, name, program, or hold reason, the table filters dynamically in real time without screen refresh.
  Furthermore, our Hybrid Table Refresher combines event-driven updates, an on-demand manual refresh button, and a background sync interval with an active pause/resume toggle."
- **Screen Action:**
  1. Switch to **Office Sign-Off**.
  2. Switch active office to **College Library**.
  3. Type `2026` in the search box to demonstrate real-time row filtering.
  4. Click **Clear** to restore all records.
  5. Click **Sign-Off** on Student `2026-29417`, enter audit remarks, and observe the instant queue update.
  6. Switch to **Accounting** and sign off the remaining hold.

---

### Minute 07:00 – 08:45 | JWT Issuance, Offline QR & Live Revocation (Speaker 4: Jeboy Suganob)
- **Verbal Delivery:**
  "Once all departmental obligations are satisfied, the student generates an official cryptographic clearance slip.
  The slip is encoded as an HS256 JSON Web Token embedded with a live SHA-256 database state fingerprint. The QR code is rendered entirely offline in the browser using QRCode.js, ensuring zero student data is leaked to external third-party generators.
  On Tab 3: QR Slip Verifier, any campus verifier can paste or scan the token. The server verifies the signature and validates the state fingerprint.
  Now observe what happens if a hold is registered after token issuance: if a staff member adds an active deficiency, re-verifying the exact same token triggers an immediate HTTP 409 Conflict revocation response."
- **Screen Action:**
  1. On Tab 1, generate the official clearance slip for `2026-29417` and copy the JWT token.
  2. Open Tab 3 (**QR Slip Verifier**), paste the token, and click **Verify Clearance Slip** -> Displays `HTTP 200 OK - Valid`.
  3. Switch to Tab 2 or API to inject an active hold on `2026-29417`.
  4. Return to Tab 3 and re-verify the token -> Displays `HTTP 409 Conflict - Revoked (Database State Divergence)`.

---

### Minute 08:45 – 10:00 | Consolidated Registrar Exports & Conclusion (Speaker 1: Earl John Plaza)
- **Verbal Delivery:**
  "Finally, on Tab 4, the Registrar can generate and download consolidated clearance summary reports in CSV, JSON, and XML serialization formats.
  Across 17 automated test suites and an empirical ISO/IEC 25010 evaluation by 30 external raters, the DNSC e-Clearance Hub achieved an overall weighted mean of 4.91 out of 5.00.
  Thank you, and we now welcome the questions of the panel."
- **Screen Action:** Download CSV, JSON, and XML reports from Tab 4, show the terminal test runner with 100% passing tests, and open the floor for panel defense.

---

## Part 3: Panel Defense Q&A Preparation (5 Minutes)

### Question 1: How does your system prevent a student from using a forged or modified JWT clearance slip?
- **Response (Speaker 4 - Security Lead):**
  "Our JWT clearance slips are cryptographically signed using HS256 with a high-entropy secret key stored securely in environment variables. Any unauthorized modification to the payload—such as changing the student ID, clearance status, or timestamp—immediately invalidates the cryptographic signature, resulting in an HTTP 401/400 validation failure upon verification."

### Question 2: What happens if a student is cleared, receives a slip, but is later flagged for an unreturned library book?
- **Response (Speaker 1 - Systems Architect):**
  "Standard JWTs are stateless and cannot detect post-issuance database changes. To solve this, our hub embeds a live SHA-256 database state fingerprint inside the token payload at issuance. When the token is verified, the hub computes the current hash of the student's database holds. If an active hold has been added, the state fingerprint diverges, and the system immediately issues an HTTP 409 Conflict revocation response."

### Question 3: How does the system handle network downtime when querying Philippine holidays?
- **Response (Speaker 3 - API Developer):**
  "Our statutory compliance engine implements a tiered fallback. It attempts to resolve live holidays for the current year from the Nager.Date API with a strict 3-second connection timeout. If the external API is unreachable or returns a 5xx status, the engine automatically falls back to an embedded statutory calendar table containing all Philippine regular and special non-working holidays, ensuring uninterrupted SLA tracking."

### Question 4: How does your ingestion pipeline handle file tampering in the drop folder?
- **Response (Speaker 2 - Ingestion Lead):**
  "Every export file dropped into the shared directory must be accompanied by an HMAC-SHA256 signed `.manifest.json` file generated with a pre-shared departmental key. Before opening or parsing any CSV or XML file, the ingestion engine calculates the HMAC-SHA256 digest of the file bytes. If even a single byte or number has been altered, the digest mismatch causes the file to be rejected and logged to the Quarantine Audit Log."
