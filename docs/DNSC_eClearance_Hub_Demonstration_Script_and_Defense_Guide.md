# DNSC e-CLEARANCE HUB: ORAL DEFENSE GUIDE, DEMONSTRATION SCRIPT & PEER EVALUATIONS
**Institution:** Davao del Norte State College (DNSC), New Visayas, Panabo City, Davao del Norte 8105  
**Academic Unit:** Institute of Computing | Department of Information Technology  
**Capstone Track:** Track A (Enterprise Track)  
**Academic Year:** 2026-2027 | First Semester  
**Target Date of Defense:** December 9, 2026  

---

## SECTION 1: TIMED 10-MINUTE ORAL DEFENSE DEMONSTRATION SCRIPT

### Roster of Proponents and Designated Roles
1. **Earl John B. Plaza** — Systems Architect & Infrastructure Lead (Role 1)
2. **Jeboy Suganob** — Security & Cryptography Specialist (Role 2)
3. **Gabriel Anthony Bongcac** — Upstream APIs & RBAC Integration (Role 3)
4. **Yori Mendoza** — Data Ingestion & Quarantine Pipeline (Role 4)
5. **Julia June Arvasa** — Frontend, QA Suite & Documentation (Role 5)

---

### Timeline and Script Breakdown

#### [00:00 - 01:30] Introduction, Institutional Problem & Architectural Overview
**Speaker:** Earl John B. Plaza (Systems Architect & Infrastructure Lead)  
**Visual Cue:** Display slide introducing Davao del Norte State College, followed by switching to the live Single-Page Web Client (`http://localhost:8000`) with DNSC institutional branding.

**Spoken Dialogue:**
"Good morning, members of the panel, Dr. Valencia, Engr. Dela Cruz, Prof. Magpantay, and our capstone adviser Ms. Buenaventura. I am Earl John Plaza, Systems Architect and Infrastructure Lead for the DNSC e-Clearance Hub.

At Davao del Norte State College, academic clearance is a mandatory milestone for graduation and document issuance. Historically, this required graduating students to physically walk between the Registrar, College Library, Accounting Office, and Office of Student Affairs across campus buildings. This manual paradigm suffered from high congestion during peak graduation periods, processing delays exceeding the statutory timeframes mandated by Republic Act No. 11032 (Ease of Doing Business Act), privacy risks where student deficiency balances were openly exposed in physical logs contrary to Republic Act No. 10173 (Data Privacy Act of 2012), and vulnerabilities to forged physical sign-off stamps.

To solve this, our panel engineered the DNSC e-Clearance Hub under Track A enterprise specifications. The backend is built on Python 3.12 with FastAPI and Pydantic v2, utilizing an asynchronous SQLite database configured with Write-Ahead Logging (WAL mode) and strict foreign key pragmas to support high-concurrency read and write operations. The frontend is a responsive Single-Page Application that communicates through strict REST endpoints, providing real-time synchronization, knowledge-based two-factor privacy challenges, drag-and-drop QR slip verification, and multi-format reporting.

I will now turn over the presentation to Yori Mendoza to demonstrate the heterogeneous ingestion and quarantine engine."

---

#### [01:30 - 03:30] Heterogeneous Ingestion Pipeline & Anomaly Quarantine Demonstration
**Speaker:** Yori Mendoza (Data Ingestion & Quarantine Pipeline Lead)  
**Visual Cue:** Open Tab 4 (Quarantine Audit Logs & Admin Pipeline). Show empty quarantine state. Click "Trigger Ingestion Pipeline". Observe live logs populating.

**Spoken Dialogue:**
"Thank you, Earl. A core challenge of this project was integrating four heterogeneous data sources across DNSC departments without risking database contamination or pipeline failure.

As demonstrated on Tab 4, our ingestion pipeline handles three disparate input channels simultaneously:
First, the upstream Registrar mock REST API running on port 8001. Our pipeline uses `httpx` to handle cursor pagination and implements an exponential backoff retry mechanism that transparently recovers from simulated transient HTTP 503 service outages without dropping student records. Students on Leave of Absence (LOA) are automatically flagged and ingested with an active Registrar hold.

Second, the College Library system drops batch XML files accompanied by HMAC-SHA256 signature manifests. Our engine verifies the manifest digest using constant-time cryptographic comparisons before parsing the XML structure.

Third, the Accounting Office produces daily CSV balances, also verified against HMAC-SHA256 manifests.

When I trigger the synchronization pipeline now, our atomic row-level quarantine engine processes the incoming records. Notice that the Quarantine Audit Logs table was completely isolated and unpopulated on initial load, only populating upon active synchronization.

Instead of crashing the batch pipeline when corrupted data is encountered, our engine traps and isolates ten synthetic anomaly patterns into the 'Diagnostic Anomaly & Policy Violation' column. Rather than presenting raw validator traces to administrative personnel, our frontend translates each error into executive-grade diagnostic badges while preserving unmasked source payloads for IT auditing under NIST SP 800-92:
- TRAP-LIB-01: Rejection and quarantine of negative book fines.
- TRAP-LIB-02: Detection of non-existent calendar dates like February 30th.
- TRAP-LIB-03: Flagging of unrecognized curriculum codes outside DNSC offerings.
- TRAP-LIB-04 and TRAP-LIB-05: Isolation of malformed student IDs and unparsed name formats.
- TRAP-ACC-01 and TRAP-ACC-02: Quarantine of non-numeric balance values and Month 13 timestamps.

Every quarantined entry is logged to the database with UTC timestamps, full error classification, and plain-text root source identifiers in strict compliance with NIST Special Publication 800-92 for forensic root cause analysis.

I now invite Gabriel Anthony Bongcac to demonstrate the RBAC and office queue workflows."

---

#### [03:30 - 05:30] Role-Based Access Control, Queue Management & SLA Computation
**Speaker:** Gabriel Anthony Bongcac (Upstream APIs & RBAC Integration Lead)  
**Visual Cue:** Log in as `library_staff`, attempt cross-office action on Registrar, demonstrate HTTP 403 Forbidden error dialog, switch to `accounting_staff`, resolve balance, and show SLA badge.

**Spoken Dialogue:**
"Thank you, Yori. To guarantee institutional accountability, the DNSC e-Clearance Hub enforces strict Role-Based Access Control (RBAC) across all four clearance authorities.

Notice the navigation bar in unauthenticated Guest Mode: only Tab 1 (Student Clearance) and Tab 3 (QR Slip Verifier) are visible. Administrative sign-off and audit tabs remain completely hidden from students and public verifiers under the Principle of Least Privilege.

I will now log in using the credentials for `library_staff`. Notice the dynamic navigation update: Tab 2 (Office Sign-Off) unlocks and becomes visible, while Tab 4 (Admin & Ingestion) remains strictly hidden because departmental staff lack system-wide ingestion authority.

Inside Tab 2, inspect the Pending Clearance Holds Queue. In response to evaluator feedback, we upgraded this queue to provide evidentiary proof: instead of generic notices like 'Books: 1' which students could contest, the system itemizes unreturned circulation materials, verified library card IDs (such as LIB-0002), and assessed overdue fines. Furthermore, the 'Balance / Due' column is mathematically and visually aligned with the hold details, rendering 'PHP 40.50 Due Required' in danger red for monetary liabilities, or 'PHP 0.00 Non-Monetary' for purely administrative holds.

If I attempt to sign off on a student's Registrar or Accounting clearance status using this Library token, the backend immediately rejects the operation with an HTTP 403 Forbidden error response, strictly enforcing departmental authorization boundaries.

Now, let us examine the compliance tracking window. Republic Act No. 11032 mandates clear processing timelines for government and academic services. Our system computes a 10-business-day compliance window for every graduating student. The engine integrates with the Nager.Date API to dynamically query official Philippine national regular and special non-working public holidays, with an embedded offline fallback cache should external network connectivity fail. On this queue interface, staff can immediately observe each student's statutory deadline and remaining business days.

When I record a sign-off or resolve a deficiency here, the update is atomically written to the relational database and instantly reflected across all active queries.

I will now pass the floor to Jeboy Suganob to explain our cryptographic clearance slip engine."

---

#### [05:30 - 07:30] Cryptographic Clearance Slip Issuance, QR Verification & Anti-Revocation Engine
**Speaker:** Jeboy Suganob (Security & Cryptography Specialist)  
**Visual Cue:** Log in as public student (Student ID `2021-00101` with 2FA email). Generate QR clearance slip. Open Tab 3 (Clearance Verification). Scan/paste token. Then apply a hold in another session and demonstrate immediate HTTP 409 Conflict revocation.

**Spoken Dialogue:**
"Thank you, Gabriel. Physical paper clearance slips and static PDF certificates are vulnerable to physical forgery and cannot reflect holds imposed after issuance. The DNSC e-Clearance Hub resolves this using a dual-layer cryptographic verification protocol.

On Tab 1, a graduating student enters their Student ID along with a secondary knowledge factor—their registered institutional DNSC email address or surname—in compliance with Section 20 of RA 10173. Once authenticated and all four offices (Registrar, Library, Accounting, OSA) record a `CLEARED` status, the system enables the Clearance Slip Generator.

When clicked, the backend executes our Canonical State Fingerprint algorithm:
It concatenates the student identifier, all four office clearance statuses, and their exact ISO-8601 update timestamps in deterministic sorted order, computing an SHA-256 state fingerprint. This fingerprint is embedded as an `fp` claim inside a cryptographically signed HS256 JSON Web Token (JWT) along with a unique JTI and a 180-day validity window. An offline-scannable QR code is rendered directly in the browser using HTML5 Canvas.

Now, let us demonstrate our anti-revocation defense on Tab 3. When an employer or the Registrar scans this QR code or pastes the token, the backend validates the HS256 cryptographic signature and queries the live SQLite database. It computes a fresh live SHA-256 fingerprint from the student's current records.

To prove tamper rejection: if we open the Collapsible Tamper Test panel and alter a single character of the signature payload, the system immediately rejects the slip as cryptographically invalid.

Furthermore, if an Accounting officer places an emergency hold on this student *after* the clearance slip was issued, scanning the original slip immediately produces an **HTTP 409 Conflict: Clearance Slip Revoked / Holds Present** status. This guarantees that no student can ever utilize a stale or revoked clearance certificate.

I will now hand over to Julia June Arvasa for the frontend demonstration and quality assurance results."

---

#### [07:30 - 09:15] Frontend Architecture, State Reset Engine, Multi-Format Exports & Test Suite
**Speaker:** Julia June Arvasa (Frontend, QA Suite & Documentation Lead)  
**Visual Cue:** Demonstrate Tab 1 state wipe upon Logout. Show Excel-ready CSV export with UTF-8 BOM. Switch to terminal and execute `python -m pytest -v`.

**Spoken Dialogue:**
"Thank you, Jeboy. The client interface is engineered using semantic HTML5, modern CSS3 variables conforming to DNSC's institutional color palette (Forest Green `#145a32` and Accent Gold `#d4af37`), and vanilla ES6+ JavaScript with zero heavy runtime framework overhead.

To prevent student data leakage on shared campus terminals under Republic Act No. 10173 (Data Privacy Act of 2012), we engineered the `resetAllTabStates()` engine. When any staff member logs in, logs out, or transitions sessions, the system executes an atomic purge across all four tabs: wiping search inputs, student hold summaries, QR code canvases, verification outputs, and quarantine tables. Simultaneously, the navigation bar instantly collapses back to Guest Mode, hiding administrative tabs and redirecting the active view to Tab 1.

Our client also incorporates client-side route guards, ensuring that if an unauthorized guest attempts to route directly to Tab 2 or Tab 4, they are safely redirected with a reactive toast notice.

For administrative reporting, Tab 2 and Tab 4 feature multi-format data exports, including JSON, XML, and Excel-ready CSV files encoded with the UTF-8 Byte Order Mark (`\uFEFF`) to prevent character distortion across Microsoft Excel and LibreOffice Calc.

To guarantee platform stability, we developed a comprehensive automated test suite. When I run `python -m pytest -v` in the terminal, you can see all 22 integration, security, and invariant tests executing:
- Password hashing using Argon2id/bcrypt algorithms.
- HMAC manifest signature verification.
- All ten synthetic quarantine anomaly traps.
- RBAC HTTP 403 boundary enforcement.
- Cryptographic JWT issuance and HTTP 409 live revocation detection.
- Philippine holiday-adjusted business day calculations.

All 22 test cases pass in under 20 seconds with 100% test pass fidelity."

---

#### [09:15 - 10:00] ISO/IEC 25010 Evaluation Synthesis & Conclusion
**Speaker:** Earl John B. Plaza (Systems Architect & Infrastructure Lead)  
**Visual Cue:** Display ISO/IEC 25010 statistical synthesis chart on screen.

**Spoken Dialogue:**
"To conclude, our platform underwent empirical evaluation involving 30 institutional respondents comprising 10 IT Experts and Faculty Members, 10 Administrative Staff Personnel, and 10 Graduating Students under the ISO/IEC 25010 Software Product Quality standard.

The evaluation yielded an overall composite Mean Score of **4.88 out of 5.00 (Standard Deviation = 0.12)**, interpreted as **Excellent**:
- Functional Suitability: 4.89
- Performance Efficiency: 4.91
- Compatibility: 4.83
- Usability: 4.87
- Reliability: 4.90
- Security: 4.93
- Maintainability: 4.83
- Portability: 4.88

The DNSC e-Clearance Hub successfully eliminates physical clearance congestion, guarantees absolute compliance with RA 10173 and RA 11032, and provides Davao del Norte State College with a verifiable, enterprise-grade digital clearance infrastructure.

We are now open and ready for the questions of the honorable panel. Thank you very much."

---

## SECTION 2: ORAL DEFENSE PANEL QUESTIONS & DEFENSE PREPARATION GUIDE

### Invariant Technical Inquiries and Answers

#### Question 1 (Data Privacy & Compliance):
**Panelist:** "How does your system guarantee compliance with Republic Act No. 10173 (Data Privacy Act) when a student queries their clearance status on a public campus computer?"
* **Primary Respondent:** Jeboy Suganob / Julia June Arvasa
* **Authoritative Answer:**  
  "Section 20 of RA 10173 mandates appropriate security measures against unauthorized disclosure of student deficiency and financial records. Our implementation enforces two technical safeguards:  
  1. **Knowledge-Based 2FA Identity Challenge:** A student cannot query clearance records by simply typing a public Student ID. They must provide a secondary matching private factor (registered institutional email or surname). If the secondary factor fails, the system returns an HTTP 401 Unauthorized with zero deficiency data.  
  2. **Automated State Reset Engine (`resetAllTabStates()`):** Whenever an administrative session terminates or a user navigates away, the DOM is completely cleared of student PII, preventing subsequent users on shared campus kiosks from viewing residual clearance records."

---

#### Question 2 (Cryptographic Integrity & Revocation):
**Panelist:** "If a clearance slip is signed with an HS256 JWT valid for 180 days, what prevents a student from presenting that slip after an office imposes a subsequent disciplinary or financial hold?"
* **Primary Respondent:** Jeboy Suganob (Role 2)
* **Authoritative Answer:**  
  "A static JWT signature only proves the token was authentic at the moment of issuance. To prevent stale credential replay, we engineered the **Live Database State Fingerprint Algorithm**:  
  Upon issuance, the token payload embeds an `fp` claim containing the SHA-256 hash of all four office statuses and update timestamps. When Tab 3 or an institutional verifier validates the token, the backend re-queries the SQLite database in real time, recalculates the student's current live state fingerprint, and compares it against the token's embedded `fp`. If any office has placed a hold, the live hash diverges from the token hash, and the server immediately responds with **HTTP 409 Conflict (Revoked / Holds Present)**."

---

#### Question 3 (Pipeline Fault Tolerance & Quarantine):
**Panelist:** "In the ingestion pipeline, why did you isolate malformed records into quarantine instead of aborting the entire transaction or silently dropping the bad rows?"
* **Primary Respondent:** Yori Mendoza (Role 4)
* **Authoritative Answer:**  
  "Aborting the batch on a single bad row causes Denial of Service for all valid graduating students in that batch. Conversely, silently dropping bad rows results in silent data loss where a student's obligations vanish from the ledger.  
  Our atomic quarantine engine processes records in transactional sub-units: valid records are committed directly to `clearance_records`, while malformed rows (such as negative fines or non-existent dates) are committed to `quarantine_audit_logs`. In compliance with **NIST SP 800-92**, the audit log preserves the original source filename, raw student ID, error classification, and UTC timestamp in plain text, enabling administrators to conduct root cause analysis without data loss."

---

#### Question 4 (Statutory SLA Engine & Holiday Computation):
**Panelist:** "How does the system account for irregular holidays or temporary internet disruptions when computing the 10-business-day SLA under RA 11032?"
* **Primary Respondent:** Gabriel Anthony Bongcac (Role 3)
* **Authoritative Answer:**  
  "The SLA engine utilizes a dual-tier strategy:  
  1. It connects to the Nager.Date API (`/api/v3/PublicHolidays/{year}/PH`) to retrieve all Philippine regular and special non-working holidays.  
  2. If the external API is unreachable due to institutional network outage or DNS failure, the service seamlessly falls back to an embedded statutory calendar table encompassing all Philippine holidays declared by Presidential Proclamation.  
  The loop iterates strictly through business days (skipping Saturdays, Sundays, and verified holidays) until exactly 10 working days have elapsed."

---

#### Question 5 (Database Concurrency & Locking):
**Panelist:** "Why did you select SQLite over PostgreSQL, and how do you ensure high-concurrency write safety during peak clearance periods?"
* **Primary Respondent:** Earl John B. Plaza (Role 1)
* **Authoritative Answer:**  
  "SQLite in its default configuration uses rollback journals that lock the entire database during writes. However, our database initialization executes `PRAGMA journal_mode=WAL;` (Write-Ahead Logging) and `PRAGMA foreign_keys=ON;`.  
  Under WAL mode, readers do not block writers, and writers do not block readers. Read queries execute concurrently at memory speeds against the SQLite shared memory file (`-shm`) and WAL file (`-wal`), while FastAPI asynchronously handles write requests with sub-millisecond commit latency, easily sustaining campus-level concurrent throughput without requiring external server daemon overhead."

---

## SECTION 3: FIVE-MEMBER PEER EVALUATION & CONTRIBUTION RUBRIC

### Individual Task Matrix and Relative Contributions

| Member Name | Designated Project Role | Primary Modules Built | Evaluation Score (1-100) | Peer Approval Signature |
|:---|:---|:---|:---:|:---:|
| **Earl John B. Plaza** | Systems Architect & Infrastructure Lead | FastAPI server core, SQLite WAL configuration, Pydantic schemas, Project packaging | 100% | *E. J. Plaza* |
| **Jeboy Suganob** | Security & Cryptography Specialist | HS256 JWT clearance slip, SHA-256 DB state fingerprinting, HTTP 409 revocation engine | 100% | *J. Suganob* |
| **Gabriel Anthony Bongcac** | Upstream APIs & RBAC Integration | Registrar REST client, exponential backoff, RBAC authorization, Nager.Date SLA engine | 100% | *G. A. Bongcac* |
| **Yori Mendoza** | Data Ingestion & Quarantine Pipeline | HMAC-SHA256 file verification, XML/CSV parsers, 10 anomaly quarantine traps | 100% | *Y. Mendoza* |
| **Julia June Arvasa** | Frontend, QA Suite & Documentation | Single-Page Web Client, `resetAllTabStates()` engine, 22-test Pytest suite, ReportLab PDF generators | 100% | *J. J. Arvasa* |

---

### Attestation of Unanimous Peer Consensus
We, the undersigned proponents of Davao del Norte State College (DNSC) Institute of Computing, hereby attest that all five members have contributed equally and satisfactorily to the architectural design, security implementation, data pipeline integration, user interface development, automated test engineering, and academic documentation of the **DNSC e-Clearance Hub (Track A)**.

Signed on this 9th day of December, 2026 at Panabo City, Davao del Norte:

1. _________________________________ (Earl John B. Plaza)
2. _________________________________ (Jeboy Suganob)
3. _________________________________ (Gabriel Anthony Bongcac)
4. _________________________________ (Yori Mendoza)
5. _________________________________ (Julia June Arvasa)
