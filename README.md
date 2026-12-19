# TalentTrack AI
### AI-Assisted Recruitment and Candidate Tracking Platform

**Developed as part of the Software Developer Intern Technical Assessment at Frigga Cloud Labs.**

TalentTrack AI is a recruitment management platform designed to help recruiters organize job openings, process candidate resumes, evaluate candidate profiles, and manage the hiring pipeline through a centralized dashboard.

The application is built using the **MERN stack (MongoDB, Express.js, React.js, and Node.js)**, with AI-assisted resume analysis and candidate-to-job matching capabilities.

---

## Table of Contents

1. [Project Overview](#project-overview)
2. [Problem Statement](#problem-statement)
3. [Key Features](#key-features)
4. [Application Workflow](#application-workflow)
5. [System Architecture](#system-architecture)
6. [Technology Stack](#technology-stack)
7. [Project Structure](#project-structure)
8. [Database Design](#database-design)
9. [Installation and Setup](#installation-and-setup)
10. [Environment Variables](#environment-variables)
11. [API Endpoints](#api-endpoints)
12. [Resume Analysis and Matching](#resume-analysis-and-matching)
13. [Testing and Validation](#testing-and-validation)
14. [Code0 Usage Documentation](#code0-usage-documentation)
15. [Security and Error Handling](#security-and-error-handling)
16. [Future Improvements](#future-improvements)

---

## Project Overview

Recruitment teams often receive large numbers of applications for multiple job openings. Reviewing resumes manually, comparing candidate qualifications, and tracking recruitment progress can become time-consuming.

TalentTrack AI addresses this problem by providing a centralized platform where recruiters can:

- Create and manage job openings.
- Upload and process candidate resumes.
- Extract relevant information from resumes.
- Compare candidate profiles against job requirements.
- Generate candidate match scores.
- Track candidates through different hiring stages.
- Manage interview schedules and recruitment progress.

The platform is designed to support recruiter decision-making. Candidate scores are intended as evaluation indicators, not automatic hiring or rejection decisions.

## Problem Statement

Traditional recruitment workflows frequently involve disconnected spreadsheets, manual resume screening, repetitive data entry, and difficulty tracking candidates across multiple hiring stages.

TalentTrack AI aims to simplify this process through a unified recruitment management system with structured candidate information and automated resume analysis.

## Key Features

### 1. Recruiter Dashboard

- Overview of active job openings.
- Total candidates and applications.
- Candidates shortlisted and interviewed.
- Recruitment pipeline statistics.
- Recent recruitment activities.

### 2. Job Management

- Create, edit, and delete job openings.
- Define job descriptions and responsibilities.
- Specify required and preferred skills.
- Set experience and qualification requirements.
- View candidates associated with each job.

### 3. Resume Upload and Processing

- Upload candidate resumes in supported PDF and DOCX formats.
- Extract text from uploaded documents.
- Identify candidate information and technical skills.
- Store structured candidate profiles.
- Validate file formats and file sizes.

### 4. AI-Assisted Resume Analysis

- Extract relevant skills and qualifications.
- Identify professional experience.
- Analyze projects and certifications.
- Compare resume information with job requirements.
- Generate an explainable candidate match score.

### 5. Candidate Management

- Maintain a centralized candidate database.
- View candidate profiles and uploaded resumes.
- Search and filter candidates.
- View applications and recruitment history.
- Compare candidate profiles.

### 6. Recruitment Pipeline

Track candidates through the following stages:

- Applied
- Under Review
- Shortlisted
- Interview Scheduled
- Selected
- Rejected

Recruiters can update candidate application statuses as the recruitment process progresses.

### 7. Interview Management

- Schedule candidate interviews.
- Store interview dates and times.
- Record interview details.
- Track interview status.
- Maintain interview feedback.

### 8. Recruitment Analytics

- Total applications received.
- Candidate distribution across hiring stages.
- Job-wise application statistics.
- Shortlisting trends.
- Recruitment pipeline overview.

---

## Application Workflow

The application follows this workflow:

**Step 1: Recruiter Access**

The recruiter registers or logs into the platform.

**Step 2: Create Job Opening**

The recruiter creates a job with its description, required skills, experience, and qualifications.

**Step 3: Upload Resumes**

Candidate resumes are uploaded through the recruitment dashboard.

**Step 4: Resume Processing**

The backend extracts text and identifies relevant candidate information.

**Step 5: Candidate Matching**

The system compares candidate profiles with the selected job requirements and calculates a match score.

**Step 6: Candidate Review**

Recruiters review candidate profiles, extracted information, and matching results.

**Step 7: Recruitment Tracking**

Candidates are moved through the recruitment pipeline, and interviews can be scheduled.

---

## System Architecture

TalentTrack AI follows a client-server architecture.

```text
                  RECRUITER
                      |
                      v
              REACT FRONTEND
                      |
                      v
               EXPRESS API
                      |
          +-----------+-----------+
          |           |           |
          v           v           v
     AUTHENTICATION  RESUME     JOB AND
       AND USERS     PROCESSING  CANDIDATES
          |           |           |
          +-----------+-----------+
                      |
                      v
               MATCHING ENGINE
                      |
                      v
                 MONGODB
                      |
                      v
              DASHBOARD RESULTS
```

### Architecture Components

**Frontend:** Provides the recruiter interface, dashboards, forms, candidate profiles, and recruitment pipeline.

**Backend:** Handles authentication, API requests, business logic, resume processing, and validation.

**Database:** Stores recruiter accounts, jobs, candidates, applications, and interview records.

**Resume Processing:** Extracts text and relevant information from uploaded resumes.

**Matching Engine:** Compares extracted candidate information with job requirements and produces explainable matching results.

---

## Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | React.js, JavaScript |
| Build Tool | Vite |
| Styling | Tailwind CSS |
| Backend | Node.js |
| API Framework | Express.js |
| Database | MongoDB |
| ODM | Mongoose |
| Authentication | JWT, bcrypt |
| File Upload | Multer |
| Resume Parsing | PDF and DOCX parsing libraries |
| Matching Logic | Custom weighted scoring algorithm |
| Testing | Node.js Test Runner, Supertest |
| Security | Helmet, express-rate-limit |
| Development Assistance | Code0 VS Code Extension |

---

## Project Structure

```text
TalentTrack-AI/
│
├── client/
│   ├── public/
│   │
│   ├── src/
│   │   ├── assets/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── layouts/
│   │   ├── services/
│   │   ├── hooks/
│   │   ├── context/
│   │   ├── utils/
│   │   ├── App.jsx
│   │   └── main.jsx
│   │
│   └── package.json
│
├── server/
│   ├── config/
│   ├── controllers/
│   ├── middleware/
│   ├── models/
│   ├── routes/
│   ├── services/
│   ├── utils/
│   ├── tests/
│   ├── app.js
│   ├── server.js
│   └── package.json
│
├── docs/
│   ├── architecture.md
│   └── code0-usage.md
│
├── .gitignore
└── README.md
```

---

## Database Design

The application uses MongoDB to store recruitment-related information.

### Recruiters Collection

Stores recruiter account information.

- Name
- Email
- Password hash
- Account creation date

### Jobs Collection

Stores job opening information.

- Job title
- Department
- Job description
- Required skills
- Preferred skills
- Experience requirements
- Qualifications
- Job status

### Candidates Collection

Stores candidate profile information.

- Candidate name
- Email
- Phone number
- Resume file reference
- Extracted skills
- Experience
- Education
- Projects
- Certifications

### Applications Collection

Connects candidates with job openings.

- Candidate reference
- Job reference
- Match score
- Application status
- Application date
- Recruiter notes

### Interviews Collection

Stores interview information.

- Candidate reference
- Job reference
- Interview date
- Interview type
- Interview status
- Feedback

---

## Installation and Setup

### Prerequisites

Make sure the following are installed:

- Node.js
- npm
- MongoDB or MongoDB Atlas account
- Git

### 1. Clone the Repository

```bash
git clone https://github.com/YOUR_USERNAME/TalentTrack-AI.git

cd TalentTrack-AI
```

### 2. Install Backend Dependencies

```bash
cd server

npm install
```

### 3. Install Frontend Dependencies

```bash
cd ../client

npm install
```

### 4. Configure Environment Variables

Create a `.env` file inside the `server` directory.

Refer to the environment variables section below.

### 5. Start the Backend

From the `server` directory:

```bash
npm run dev
```

### 6. Start the Frontend

Open another terminal:

```bash
cd client

npm run dev
```

### 7. Access the Application

Open the local URL displayed by Vite in your browser.

---

## Environment Variables

Create a `.env` file inside the `server` directory.

```env
PORT=5000

MONGODB_URI=your_mongodb_connection_string

JWT_SECRET=your_secure_jwt_secret

CLIENT_URL=http://localhost:5173

NODE_ENV=development
```

**Important:** Never commit environment files, database credentials, JWT secrets, or other sensitive information to GitHub.

---

## API Endpoints

The following endpoints describe the planned API structure. Update them to reflect the implemented routes.

### Authentication

| Method | Endpoint | Description |
|---|---|---|
| POST | `/api/auth/register` | Register recruiter |
| POST | `/api/auth/login` | Login recruiter |
| GET | `/api/auth/me` | Get current recruiter |

### Jobs

| Method | Endpoint | Description |
|---|---|---|
| POST | `/api/jobs` | Create job |
| GET | `/api/jobs` | Get all jobs |
| GET | `/api/jobs/:id` | Get job details |
| PUT | `/api/jobs/:id` | Update job |
| DELETE | `/api/jobs/:id` | Delete job |

### Candidates

| Method | Endpoint | Description |
|---|---|---|
| POST | `/api/candidates/upload` | Upload resume |
| GET | `/api/candidates` | Get candidates |
| GET | `/api/candidates/:id` | Get candidate details |
| PUT | `/api/candidates/:id` | Update candidate |
| DELETE | `/api/candidates/:id` | Delete candidate |

### Applications

| Method | Endpoint | Description |
|---|---|---|
| POST | `/api/applications` | Create application |
| GET | `/api/applications` | Get applications |
| PUT | `/api/applications/:id/status` | Update application status |

### Interviews

| Method | Endpoint | Description |
|---|---|---|
| POST | `/api/interviews` | Schedule interview |
| GET | `/api/interviews` | Get interviews |
| PUT | `/api/interviews/:id` | Update interview |
| DELETE | `/api/interviews/:id` | Delete interview |

---

## Resume Analysis and Matching

TalentTrack AI uses resume extraction and a weighted matching approach to help recruiters identify relevant candidates.

### Resume Information Extraction

The resume processing module aims to identify:

- Technical skills
- Professional experience
- Educational qualifications
- Projects
- Certifications
- Relevant keywords

### Candidate Matching Methodology

The proposed matching model uses the following weighted criteria:

| Evaluation Criteria | Weight |
|---|---:|
| Required Skills | 40% |
| Relevant Experience | 25% |
| Projects | 15% |
| Education | 10% |
| Preferred Skills and Certifications | 10% |
| **Total** | **100%** |

The final score is calculated by comparing the extracted candidate information with the requirements of a particular job.

The matching system is intended to support human evaluation. It does not determine a candidate's employment suitability on its own and should not automatically reject applicants.

---

## Testing and Validation

Testing is an important part of the application development process.

The project is intended to cover:

- Authentication and authorization.
- API request validation.
- Job creation and management.
- Resume upload validation.
- Resume parsing.
- Candidate matching calculations.
- Application status updates.
- Database operations.
- Error handling and invalid requests.

Backend tests can be executed using:

```bash
cd server

npm test
```

Document actual test results and coverage after implementation.

---

## Code0 Usage Documentation

Code0 is used as a development assistance tool during the implementation of TalentTrack AI.

The following activities provide a structure for documenting its use.

| Activity | Development Task | Verification |
|---|---|---|
| 1 | Planning the MERN application architecture | Reviewed the generated structure and adjusted it to the project requirements |
| 2 | Implementing resume upload and processing | Tested supported file formats and invalid uploads |
| 3 | Developing backend APIs and database models | Tested API responses and database operations |
| 4 | Implementing candidate matching logic | Checked scoring calculations against sample candidate profiles |
| 5 | Debugging and testing application workflows | Reproduced issues and verified the fixes independently |

For each activity, maintain a record of:

- The prompt or task given to Code0.
- The code or solution suggested by Code0.
- The changes made after reviewing the suggestion.
- How the result was independently tested.
- The final outcome.

Detailed records should be maintained in:

`docs/code0-usage.md`

This section should be updated with the actual prompts, work completed, and verification results during development.

---

## Security and Error Handling

The application is designed with the following engineering considerations:

- Password hashing before database storage.
- JWT-based authentication.
- Protected API routes.
- Request validation.
- Centralized error-handling middleware.
- File type and file size validation.
- Secure handling of environment variables.
- Appropriate HTTP status codes.
- Protection against excessive API requests.

---

## Future Improvements

Potential improvements include:

- More advanced semantic resume matching.
- Additional resume formats.
- Improved candidate search and filtering.
- Email notifications for interview scheduling.
- Role-based access for multiple recruiters.
- Advanced recruitment analytics.
- Exportable candidate reports.
- Integration with external recruitment platforms.

---

## Project Information

**Project:** TalentTrack AI

**Assessment:** Software Developer Intern Technical Assessment

**Organization:** Frigga Cloud Labs

**Technology:** MongoDB, Express.js, React.js, Node.js

**Repository:** [GitHub Repository](https://github.com/SathyaManojBiyyapu/SmartHome-AI-Energy-Grid-Optimizer)

---

*TalentTrack AI is developed as a recruitment workflow and candidate evaluation platform, with a focus on maintainable architecture, reliable backend APIs, structured data management, and practical application of the MERN stack.*
![alt text](image.png)
![alt text](image-1.png)