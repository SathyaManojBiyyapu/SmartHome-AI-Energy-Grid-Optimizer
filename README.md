# Smart Home AI Energy Grid Analyzer

B.Tech capstone project: an AI-powered platform that monitors, analyses,
predicts and optimises household electricity consumption end-to-end.

**Pipeline:** Smart-meter simulation → ingestion → preprocessing → database →
AI engine (forecasting · anomaly detection · peak analysis) → optimisation →
recommendations → dashboard + alerts.

## Quick start

### One command (Windows)

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

Creates the venv, installs both dependency sets, starts the backend (waits for
`/api/capstone/health`) and the Vite dev server, then prints the URLs.
`-Check` prints the planned steps without starting anything; `-SkipInstall`
skips provisioning when the venv and `node_modules` already exist.

After the first setup, the shorter command is:

```powershell
npm start
```

Do not use `npm run dev` by itself for normal use: that starts only the
frontend, while the dashboard also requires the FastAPI backend on port 8000.

### Manual (two terminals)

Backend (FastAPI + SQLite + scikit-learn), http://localhost:8000:

```bash
cd backend
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m uvicorn main:app --reload --port 8000
```

Frontend (React + Vite + TypeScript + Recharts), http://localhost:5173:

```bash
npm install
npm run dev
```

Then open **http://localhost:5173/capstone** — the capstone dashboard. The
demo home `HOME-001` bootstraps itself on backend startup
(`bootstrap.ensure_demo_ready()`, see
[docs/architecture.md](docs/architecture.md#startup-bootstrap)): a fresh
checkout seeds 30 days of readings plus the AI layer automatically, and a
database that has gone stale has its missing window gap-filled, so the
dashboard is never empty. Use **Demo Mode** (top nav) to replay the full
capstone scenario in a few minutes:

1. *Seed 30 days* — realistic historical readings (with controlled anomalies)
2. *Simulate smart meter* — live appliance-level readings
3. *Dashboard* — consumption, cost, peak load, grid state
4. *Simulate peak grid* — grid moves to HIGH_DEMAND / CRITICAL pricing
5. *Inject anomaly* — e.g. AC jumps to ~4.5 kW
6. *Run detection* — Isolation Forest + z-score flag it with an explanation
7. *Run forecast* — 24 h horizon with MAE / RMSE / R²
8. *Generate recommendations* — load-shifting with computed savings

### Run the tests

```bash
cd backend
.venv\Scripts\python -m pytest -q     # 52 tests, isolated temp DB
```

## Technology stack

| Layer | Technology |
| --- | --- |
| Backend | Python, FastAPI, Uvicorn |
| ML | scikit-learn (Gradient Boosting forecasting, Isolation Forest anomalies), NumPy |
| Database | SQLite (collections modelled on the capstone Firestore schema) |
| Frontend | React 19, TypeScript, Vite, React Router, Recharts, lucide-react |
| Tests | pytest (62 tests: physics, preprocessing, AI, API, control, live meter, bootstrap, assistant) |

## Feature tour (11 pages)

The capstone app is mounted at `/` (the older MVP dashboard lives at `/mvp`).
Every page reads the same FastAPI + SQLite backend - nothing is mocked in the
UI.

| Page | Route | What it shows |
| --- | --- | --- |
| Energy Dashboard | `/` | live KPIs, 48 h + 30 d charts, peak demand, grid load, anomalies, recommendations, **monthly budget tracker**, LIVE badge (auto-refresh every 15 s) |
| Energy Analytics | `/analytics` | 30-day rollups, weekly totals, appliance breakdown |
| Appliances | `/appliances` | per-appliance today/week/month kWh + cost, live running state |
| **Live Control** | `/control` | ON/OFF switches per appliance driving a live voltage/power graph (voltage sags under load, `I = P / V·PF`) |
| AI Insights | `/ai` | forecast metrics (MAE/RMSE/R²), feature-importance explainability, anomaly table, recommendations |
| Forecast | `/forecast` | 24 h and 7 d forecast curves |
| Grid Monitor | `/grid` | demand level, dynamic tariff, carbon intensity, grid history |
| Energy History | `/history` | daily consumption/cost, CSV export |
| **Alerts** | `/alerts` | notification feed with severity filters, anomaly detection run, detected-anomaly table |
| Demo Mode | `/simulation` | 7-step runner: seed → simulate → inject anomaly → detect → forecast → recommend |
| System | `/system` | admin: users, homes, collections overview, service health |

A **notification bell** in the top menu bar polls `/alerts` and shows the live
alert count (red badge when critical/high alerts exist).

A floating **AI Energy Assistant** chatbot (bottom-right on every page) answers
questions in natural language — live usage, costs, per-appliance drill-down,
peak, anomalies, forecast, grid — with every number computed from the database
at ask-time (`backend/assistant.py`, `POST /assistant`). It can also run
anomaly detection, forecasts and recommendation generation on request, and
suggests follow-up questions after each answer.

### Live data (real-time meter)

`backend/live_meter.py` runs a background ticker (default every 15 s) that
samples every appliance switched on in Live Control, converts the draw into
interval energy with the same `P = V·I·PF` physics and persists one reading per
appliance. Today's daily aggregate is topped up in the same pass, so the
dashboard, history and analytics grow in real time while the demo runs.

- `GET  /api/capstone/live` - ticker status, switch totals, newest reading
- `POST /api/capstone/live/tick` - force one sample (demo button)
- `POST /api/capstone/live/start|stop` - pause/resume the ticker
- `LIVE_METER_TICK_SECONDS=0` disables it (used by tests)

## Documentation

- [docs/architecture.md](docs/architecture.md) — system architecture
- [docs/ai-model.md](docs/ai-model.md) — AI/ML methodology and metrics
- [docs/api.md](docs/api.md) — API reference
- [docs/database.md](docs/database.md) — database schema

## Key endpoints

Base: `/api/capstone` — see [docs/api.md](docs/api.md) for the full list.

```
GET  /energy/summary       POST /simulation/generate   POST /anomalies/detect
GET  /energy/hourly        POST /simulation/anomaly    POST /recommendations/generate
GET  /energy/daily         GET  /forecast              GET  /grid
GET  /energy/appliance     POST /forecast/run          POST /grid/simulate
GET  /energy/peak          GET  /anomalies             GET  /alerts
GET  /energy/export        GET  /recommendations       GET  /control
GET  /appliances           GET  /analytics/summary     POST /control/toggle
GET  /admin/overview       GET  /admin/homes           POST /control/reset
GET  /live                 POST /live/tick             POST /live/start
GET  /health               POST /live/stop             POST /demo/seed
POST /assistant
```

## Data pipeline (what happens on a request)

```
stored readings ─→ energy.py aggregations ─→ dashboard numbers
stored readings ─→ forecast_ai / anomaly  ─→ AI panels  ─→ recommendations
grid.simulate   ─→ demand level + price   ─→ tariff used in every cost figure
```

The backend also keeps a whole-home smart-meter simulator running (one reading
every 5 s) and a live-control simulator (`/control`) where toggling appliances
moves the house voltage with real physics (`V = 230 − 16·kW/8 kW`, `I = P/(V·PF)`).

## Engineering rules honoured

- No hardcoded dashboard numbers — every value flows from stored readings
  through `energy.py` physics (`P = V·I·PF`, `kWh = kW·h`, `cost = kWh·tariff`).
- No fake AI — forecasting trains a real Gradient-Boosting model per home and
  reports honest chronological hold-out MAE/RMSE/R²; anomalies come from a
  fitted Isolation Forest fused with hour-of-day z-scores, each carrying a
  data-derived explanation.
- Flexible-load "savings" are cost savings from shifting kWh off peak-price
  windows — energy savings are never claimed for pure load shifting.
- No empty dashboard — startup bootstrap guarantees current data exists.

## Known limitations

- SQLite stands in for Firestore; the schema maps 1:1 to the Firestore
  collections in the spec (swap the store layer).
- No authentication layer yet (demo mode); roles/users tables exist.
- Forecast is a per-hour Gradient-Boosting model (recursive multi-step),
  not a full SARIMA/prophet pipeline.
- The grid feed and the smart meter are simulated, not live utility/AMI feeds.

#   S m a r t H o m e - A I - E n e r g y - G r i d - O p t i m i z e r 
 
 



# TalentTrack AI

**MongoDB Express.js React.js Node.js Resume Parsing Candidate Matching Tests**

A full-stack recruitment management platform that helps recruiters create job openings, upload and analyze resumes, identify qualified candidates, compare applicant profiles, and manage the hiring lifecycle.

TalentTrack AI combines resume parsing, skill extraction, explainable candidate matching, applicant ranking, interview management, and recruitment analytics into a unified platform.

**Repository:** `SathyaManojBiyyapu/TalentTrack-AI`

## Table of Contents

- Problem and Solution
- Core Features
- How the Platform Works
- System Architecture
- Technology Stack
- Project Structure
- Database Design
- Local Setup
- One-Command Demo
- API Reference
- Resume Parsing and Matching Methodology
- Testing and Quality
- Screenshots and Demonstration
- Known Limitations
- Code0 Development Activities
- Engineering Principles

## Problem and Solution

Recruitment teams frequently receive large numbers of resumes for individual job openings. Manually reviewing applications, identifying relevant skills, comparing qualifications, and tracking candidate progress can be time-consuming.

Traditional recruitment workflows also make it difficult to maintain centralized candidate records and identify suitable applicants from previously received resumes.

TalentTrack AI addresses these challenges through a centralized recruitment management system.

The application provides a structured workflow:

1. Recruiters create job openings with descriptions, required skills, experience, and qualifications.
2. Recruiters upload individual or multiple resumes in PDF and DOCX formats.
3. The application extracts candidate information, including skills, education, experience, certifications, and projects.
4. An intelligent matching engine compares extracted candidate profiles against job requirements.
5. Each candidate receives an explainable compatibility score.
6. Recruiters review ranked candidates, matching skills, missing qualifications, and original resumes.
7. Recruiters move candidates through different recruitment stages.
8. Interview schedules and recruitment analytics help manage the hiring process.

## Core Features

### 1. Recruiter Dashboard

- Centralized recruitment overview.
- Total job openings and active positions.
- Total registered candidates.
- Application statistics.
- Shortlisted and selected candidate counts.
- Recent recruitment activities.
- Hiring pipeline overview.

### 2. Job Management

- Create and publish job openings.
- Edit and update existing positions.
- Add job descriptions and responsibilities.
- Define required and preferred technical skills.
- Specify minimum experience and educational qualifications.
- Manage active, paused, and closed positions.
- View applicants associated with individual jobs.

### 3. Resume Upload and Processing

- Upload individual PDF and DOCX resumes.
- Support bulk resume uploads.
- Validate file types and file sizes.
- Extract text from uploaded documents.
- Process candidate information.
- Store parsed candidate profiles in MongoDB.
- Maintain references to original resume files.
- Handle invalid or unreadable documents.

### 4. AI-Assisted Resume Analysis

Extract and organize relevant candidate information:

- Full name and contact information.
- Technical skills.
- Soft skills.
- Educational qualifications.
- Professional experience.
- Certifications.
- Academic and professional projects.
- Previous employment details.

The extracted information is organized into structured candidate profiles that recruiters can review and edit when necessary.

### 5. Resume-to-Job Matching

- Compare candidate skills with job requirements.
- Identify exact and equivalent skill matches.
- Evaluate relevant experience.
- Compare education and qualifications.
- Identify missing or preferred skills.
- Generate explainable compatibility scores.
- Display matching evidence for recruiter review.

### 6. Candidate Ranking

- Rank applicants based on job-specific matching scores.
- Display candidate qualifications.
- Highlight matching skills.
- Identify missing requirements.
- Filter candidates by score and recruitment status.
- View original resumes.
- Allow recruiters to independently review every applicant.

### 7. Candidate Database

- Centralized candidate records.
- Search candidates by name, email, or skill.
- Filter by experience, education, and application status.
- View complete candidate profiles.
- Identify duplicate candidate records.
- Retrieve previously uploaded candidates for new openings.

### 8. Candidate Comparison

- Compare multiple candidates side by side.
- Compare technical skills and experience.
- Review educational qualifications.
- Identify strengths and skill gaps.
- Compare job-specific compatibility scores.
- Support recruiter decision-making.

### 9. Recruitment Pipeline

Manage candidates through the following stages:

- Applied
- Screening
- Shortlisted
- Interview
- Selected
- Rejected

Recruiters can update candidate status, add internal notes, and track application progress.

### 10. Interview Management

- Schedule candidate interviews.
- Select interview dates and times.
- Define interview types.
- Assign interviewers.
- Track scheduled and completed interviews.
- Add interview feedback.
- Maintain interview history.

### 11. Analytics and Reports

- Total applications received.
- Active job openings.
- Candidate distribution by recruitment stage.
- Shortlisting statistics.
- Interview statistics.
- Hiring conversion rates.
- Job-wise recruitment performance.

## How the Platform Works

### Step 1: Recruiter Creates a Job Opening

A recruiter creates a vacancy by providing:

- Job title.
- Job description.
- Required technical skills.
- Preferred skills.
- Minimum experience.
- Educational requirements.
- Job location.
- Employment type.

Example:

**Full Stack Developer**

Required skills:
- React.js
- Next.js
- Node.js
- MongoDB
- TypeScript
- REST APIs

### Step 2: Upload Candidate Resumes

Recruiters upload candidate resumes individually or in bulk.

Supported formats:
- PDF
- DOCX

The application validates uploaded documents before processing them.

### Step 3: Resume Parsing

The resume processing service extracts text and identifies relevant candidate information.

The extracted information is organized into structured fields, including skills, education, experience, certifications, and projects.

### Step 4: AI-Assisted Candidate Matching

The matching engine compares the candidate's extracted profile against the selected job requirements.

It identifies:
- Matching technical skills.
- Related or equivalent skills.
- Relevant experience.
- Educational qualifications.
- Missing requirements.

### Step 5: Candidate Ranking

The application generates compatibility scores and displays candidates in ranked order.

Illustrative example:

| Candidate | Match Score | Matching Skills |
|---|---:|---|
| Candidate A | 94% | React, Next.js, Node.js, MongoDB |
| Candidate B | 82% | React, JavaScript, SQL |
| Candidate C | 67% | HTML, CSS, JavaScript |

*Illustrative scores only, not actual candidate evaluations.*

### Step 6: Recruitment Tracking

Recruiters move candidates through the recruitment pipeline, schedule interviews, record feedback, and update application statuses.

### Step 7: Analytics and Reporting

The dashboard presents recruitment statistics, application progress, candidate distribution, and hiring performance.

## System Architecture

### Request and Data Flow

1. React collects recruiter input and displays the application interface.
2. Axios sends HTTP requests to the Express REST API.
3. Express applies authentication, validation, and request middleware.
4. Multer handles resume uploads.
5. Resume parsing services extract document content.
6. Candidate profiles and job information are validated using Mongoose.
7. MongoDB stores recruiter, job, candidate, application, and interview records.
8. The matching engine compares candidate profiles with job requirements.
9. The ranking service calculates and organizes compatibility scores.
10. React retrieves the results and updates the recruitment dashboard.

### Data Pipeline

```text
             RECRUITER
                 |
                 v
          React Dashboard
                 |
                 v
          Express REST API
                 |
          +------+------+
          |             |
          v             v
      Job Creation   Resume Upload
                        |
                        v
                 File Validation
                        |
                 +------+------+
                 |             |
                 v             v
              PDF Parser   DOCX Parser
                 |             |
                 +------+------+
                        |
                        v
                Skill Extraction
                        |
                        v
               Candidate Profiles
                        |
                        v
                  MongoDB
                        |
                        v
                Matching Engine
                        |
                +-------+-------+
                |               |
                v               v
            Match Score     Skill Gap
                |               |
                +-------+-------+
                        |
                        v
                Candidate Ranking
                        |
                        v
              Recruitment Pipeline
                        |
                        v
              Interview Management
                        |
                        v
               Analytics Dashboard
```

## Technology Stack

| Area | Technology | Purpose |
|---|---|---|
| Frontend | React.js | Interactive user interface |
| Programming | JavaScript | Application development |
| Build Tool | Vite | Frontend development and production builds |
| Styling | Tailwind CSS | Responsive interface styling |
| UI Components | Lucide React | Interface icons |
| Backend | Node.js | Server-side application |
| API | Express.js | REST API development |
| Database | MongoDB | Persistent data storage |
| ODM | Mongoose | Database schemas and validation |
| Authentication | JWT, bcrypt | Recruiter authentication |
| File Upload | Multer | Resume upload management |
| PDF Processing | pdf-parse | PDF text extraction |
| DOCX Processing | Mammoth | DOCX text extraction |
| Matching Engine | JavaScript NLP and weighted scoring | Candidate-job matching |
| Testing | Node.js Test Runner / Supertest | Unit and API testing |
| Security | Helmet, express-rate-limit | API security |
| Development Tool | Code0 VS Code Extension | AI-assisted development |

The initial matching engine uses transparent, configurable algorithms. External LLM services are optional rather than required for the core application.

## Project Structure

```text
TalentTrack-AI/
│
├── client/
│   ├── public/
│   ├── src/
│   │   ├── assets/
│   │   ├── components/
│   │   │   ├── dashboard/
│   │   │   ├── candidates/
│   │   │   ├── jobs/
│   │   │   ├── pipeline/
│   │   │   └── common/
│   │   │
│   │   ├── pages/
│   │   │   ├── Login.jsx
│   │   │   ├── Register.jsx
│   │   │   ├── Dashboard.jsx
│   │   │   ├── Jobs.jsx
│   │   │   ├── CreateJob.jsx
│   │   │   ├── Candidates.jsx
│   │   │   ├── CandidateProfile.jsx
│   │   │   ├── CandidateComparison.jsx
│   │   │   ├── Pipeline.jsx
│   │   │   ├── Interviews.jsx
│   │   │   └── Analytics.jsx
│   │   │
│   │   ├── services/
│   │   │   └── api.js
│   │   ├── context/
│   │   ├── hooks/
│   │   ├── App.jsx
│   │   └── main.jsx
│   │
│   └── package.json
│
├── server/
│   ├── src/
│   │   ├── config/
│   │   │   └── database.js
│   │   ├── controllers/
│   │   ├── middleware/
│   │   ├── models/
│   │   ├── routes/
│   │   ├── services/
│   │   │   ├── resumeParser.js
│   │   │   ├── skillExtractor.js
│   │   │   ├── matchingEngine.js
│   │   │   └── rankingService.js
│   │   ├── utils/
│   │   ├── app.js
│   │   └── server.js
│   │
│   ├── tests/
│   └── package.json
│
├── docs/
│   ├── architecture.md
│   └── matching-methodology.md
│
├── uploads/
├── .env.example
├── .gitignore
├── package.json
└── README.md
```

## Database Design

MongoDB will maintain the following collections.

### 1. Recruiters

- Name
- Email
- Password hash
- Company name
- Account timestamps

### 2. Jobs

- Job title
- Job description
- Required skills
- Preferred skills
- Minimum experience
- Education requirements
- Job location
- Employment type
- Job status
- Recruiter reference

### 3. Candidates

- Full name
- Email
- Phone number
- Technical skills
- Soft skills
- Education
- Experience
- Certifications
- Projects
- Resume file reference
- Recruiter reference

### 4. Applications

- Candidate reference
- Job reference
- Match score
- Matched skills
- Missing skills
- Matching explanation
- Application status
- Recruiter notes

### 5. Interviews

- Candidate reference
- Job reference
- Interview date
- Interview type
- Interviewer
- Interview status
- Interview feedback

All recruiter-owned records will be scoped to the authenticated recruiter to prevent unauthorized cross-account access.

## Local Setup

### Prerequisites

- Node.js 20 or newer.
- npm 10 or newer.
- MongoDB 7 or compatible MongoDB deployment.
- Git.
- VS Code.

### 1. Clone the Repository

```bash
git clone https://github.com/SathyaManojBiyyapu/TalentTrack-AI.git

cd TalentTrack-AI
```

### 2. Install Dependencies

```bash
npm install
```

The project uses npm workspaces for frontend and backend dependency management.

### 3. Configure Environment Variables

Create a `.env` file using `.env.example`.

```env
PORT=5000
MONGODB_URI=mongodb://127.0.0.1:27017/talenttrack
JWT_SECRET=your_secure_secret
CLIENT_ORIGIN=http://localhost:5173
MAX_FILE_SIZE=5242880
```

Do not commit actual credentials or secrets to GitHub.

### 4. Start MongoDB

Start your local MongoDB service or configure a MongoDB Atlas connection string.

### 5. Start Development Servers

```bash
npm run dev
```

This starts the React frontend and Express backend.

### 6. Access the Application

| Service | URL |
|---|---|
| Frontend | http://localhost:5173 |
| Backend API | http://localhost:5000 |
| API Health Check | http://localhost:5000/api/health |

### 7. Build for Production

```bash
npm run build
```

### 8. Run Tests

```bash
npm test
```

## One-Command Demo

The application will provide a demonstration workflow with sample job openings and sample candidate records.

The demonstration will cover:

1. Recruiter registration and login.
2. Creating a Full Stack Developer job opening.
3. Uploading sample PDF and DOCX resumes.
4. Extracting candidate information.
5. Running the candidate matching engine.
6. Viewing ranked candidates.
7. Comparing candidate profiles.
8. Updating recruitment stages.
9. Scheduling interviews.
10. Reviewing recruitment analytics.

Sample data will be clearly identified as demonstration data.

## API Reference

Base URL:

```text
http://localhost:5000/api
```

### Authentication

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/auth/register` | Register recruiter |
| POST | `/auth/login` | Recruiter login |
| GET | `/auth/me` | Retrieve recruiter profile |

### Job Management

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/jobs` | Retrieve job openings |
| POST | `/jobs` | Create a job |
| GET | `/jobs/:id` | Retrieve job details |
| PATCH | `/jobs/:id` | Update job |
| DELETE | `/jobs/:id` | Delete job |

### Resume and Candidate Management

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/resumes/upload` | Upload individual resumes |
| POST | `/resumes/bulk` | Bulk resume upload |
| GET | `/candidates` | Retrieve candidates |
| GET | `/candidates/:id` | Retrieve candidate profile |
| PATCH | `/candidates/:id` | Update candidate details |
| DELETE | `/candidates/:id` | Delete candidate record |

### Matching and Ranking

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/matching/:jobId` | Match candidates against a job |
| GET | `/matching/:jobId/rankings` | Retrieve candidate rankings |
| GET | `/matching/:jobId/:candidateId` | Retrieve matching explanation |
| POST | `/matching/compare` | Compare multiple candidates |

### Recruitment and Interviews

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/applications` | Retrieve applications |
| PATCH | `/applications/:id/status` | Update application status |
| POST | `/interviews` | Schedule interview |
| GET | `/interviews` | Retrieve interviews |
| PATCH | `/interviews/:id` | Update interview |

### Analytics

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/analytics/overview` | Recruitment overview |
| GET | `/analytics/jobs` | Job-wise recruitment statistics |
| GET | `/analytics/pipeline` | Candidate pipeline statistics |

## Resume Parsing and Matching Methodology

### Resume Parsing

The application uses document-processing libraries to extract text from PDF and DOCX resumes.

The extracted text is processed to identify:

- Technical skills.
- Soft skills.
- Education and qualifications.
- Professional experience.
- Certifications.
- Projects and practical experience.

Extracted information is normalized and stored as structured candidate data.

### Skill Extraction

The skill extraction service uses a configurable technical and professional skills dictionary.

It supports:
- Skill normalization.
- Case-insensitive matching.
- Common technology aliases.
- Duplicate skill removal.
- Categorization of technical and soft skills.

### Candidate Matching

The matching engine calculates job-specific compatibility scores using configurable weighted criteria.

| Evaluation Criteria | Weight |
|---|---:|
| Required technical skills | 40% |
| Relevant experience | 25% |
| Education | 10% |
| Projects and practical experience | 15% |
| Preferred skills and certifications | 10% |
| **Total** | **100%** |

The scoring process:

1. Retrieves the selected job requirements.
2. Retrieves parsed candidate profiles.
3. Normalizes required and extracted skills.
4. Calculates the required skill match percentage.
5. Evaluates relevant experience.
6. Compares educational qualifications.
7. Evaluates project relevance and preferred skills.
8. Generates an overall compatibility score.
9. Produces matching explanations and missing skill lists.
10. Ranks candidates for recruiter review.

Scores are configurable indicators of job-related compatibility, not probabilities of employment success.

### Explainable Matching

Each candidate profile provides:

- Overall match score.
- Matching technical skills.
- Missing required skills.
- Preferred skill matches.
- Relevant experience.
- Education comparison.
- Matching explanation.

The platform does not automatically reject candidates based on matching scores. Final recruitment decisions remain with human recruiters.

## Testing and Quality

Run all automated tests:

```bash
npm test
```

The test suite will cover:

- Recruiter registration and authentication.
- Job creation and validation.
- Job update and deletion.
- PDF and DOCX resume processing.
- Unsupported file formats.
- Missing or invalid resume information.
- Candidate database operations.
- Matching score calculations.
- Skill normalization.
- Candidate ranking.
- Candidate comparison.
- Recruitment status updates.
- Interview scheduling.
- API error handling.
- Recruiter-level data access restrictions.

### Quality Verification

```bash
npm run build

npm test
```

The final verification process will include:

- Frontend production build.
- Backend API testing.
- MongoDB integration testing.
- Resume upload testing.
- Validation and error handling.
- Manual end-to-end workflow testing.

## Screenshots and Demonstration

The repository will include screenshots demonstrating:

1. Recruiter Dashboard.
2. Job Creation.
3. Resume Upload and Processing.
4. Candidate Database.
5. AI Resume Analysis.
6. Candidate Ranking.
7. Candidate Comparison.
8. Recruitment Pipeline.
9. Interview Management.
10. Analytics Dashboard.

A short demonstration video will showcase the complete recruitment workflow, from creating a job opening to ranking candidates and scheduling interviews.

## Known Limitations

- Resume extraction accuracy depends on document structure and formatting.
- Scanned PDF documents may require OCR support.
- Matching scores depend on the configured scoring rules and extracted information.
- Semantic matching across different terminology may be limited without an embedding or language model integration.
- Interview scheduling does not initially include external calendar integrations.
- Email notifications require an external email service.
- Production deployment requires secure document storage, monitoring, and additional infrastructure.
- The platform assists recruiters but does not replace human evaluation.

## Code0 Development Activities

Code0 VS Code Extension was used as an AI-assisted development tool during the implementation of this assessment project.

The following development activities will be documented in `CODE0_USAGE.md`.

### 1. Project Architecture and Planning

- Used Code0 to review the MERN architecture.
- Planned frontend components, backend routes, database models, and service separation.
- Independently verified the application structure and module responsibilities.

**Outcome:** A modular and maintainable project architecture.

### 2. Resume Parsing and Data Extraction

- Used Code0 to assist with PDF and DOCX parsing implementation.
- Reviewed extracted candidate information and field validation.
- Independently tested valid, invalid, and incomplete resume documents.

**Outcome:** A structured resume processing workflow.

### 3. API and Database Integration

- Used Code0 to assist with Express API development and Mongoose integration.
- Reviewed database schemas, CRUD operations, and validation logic.
- Independently verified API responses and MongoDB persistence.

**Outcome:** Functional recruitment APIs with structured database operations.

### 4. Candidate Matching Engine

- Used Code0 to review the weighted matching algorithm and skill comparison logic.
- Improved the matching explanation and missing skill identification.
- Independently tested candidate profiles against different job requirements.

**Outcome:** Explainable candidate matching and ranking.

### 5. Testing, Debugging, and Refactoring

- Used Code0 to identify potential bugs and improve error handling.
- Reviewed API and integration tests.
- Independently executed automated tests and production builds.

**Outcome:** Improved application reliability and maintainability.

All Code0-assisted changes will be reviewed, tested, and understood before submission. Actual prompts, changes, verification steps, and outcomes will be recorded during development.

## Engineering Principles

The project follows these engineering principles:

1. **Modular Architecture:** Frontend, backend, database, and business logic are separated into maintainable modules.
2. **Data Integrity:** Mongoose schemas and request validation maintain consistent application data.
3. **Secure Authentication:** Password hashing and JWT-based authentication protect recruiter accounts.
4. **Explainable Matching:** Candidate compatibility scores include supporting evidence and skill-gap information.
5. **Human Decision-Making:** AI-assisted scores support recruiters without automatically rejecting applicants.
6. **Reliable File Processing:** Resume uploads include file validation and error handling.
7. **Reproducible Testing:** Automated tests verify important application workflows.
8. **Maintainable Code:** Reusable components, services, middleware, and consistent coding conventions support future development.

## About the Project

**TalentTrack AI** is a full-stack recruitment management project developed as part of the Software Developer Intern technical assessment for Frigga Cloud Labs.

The project demonstrates practical application development using MongoDB, Express.js, React.js, and Node.js, with a focus on document processing, database management, candidate matching, REST API development, and software testing.

**Developed by:** Sathya Manoj Biyyapu

**GitHub:** SathyaManojBiyyapu

**Project Type:** MERN Stack | Full-Stack Development | Recruitment Management | Resume Intelligence

**Assessment:** Frigga Cloud Labs – Software Developer Intern