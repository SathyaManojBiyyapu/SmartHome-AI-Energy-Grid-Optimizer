# Smart Home AI Energy Grid Optimizer

### AI-Powered Smart Home Energy Monitoring, Forecasting and Optimization Platform

A full-stack smart home energy management application that combines machine learning, energy analytics, appliance monitoring and AI-assisted recommendations to help households understand and optimize electricity consumption.

The platform brings energy monitoring, predictive analysis, anomaly detection and appliance-level control into a unified dashboard.

**GitHub Repository:** [SmartHome-AI-Energy-Grid-Optimizer](https://github.com/SathyaManojBiyyapu/SmartHome-AI-Energy-Grid-Optimizer)

---

## Table of Contents

1. Project Overview
2. Problem Statement
3. Project Objectives
4. Key Features
5. Application Modules
6. Application Workflow
7. System Architecture
8. Technology Stack
9. Machine Learning Approach
10. Project Structure
11. Backend and API
12. Database Design
13. Installation and Setup
14. Environment Configuration
15. Testing and Validation
16. Security and Error Handling
17. Screenshots and Demonstration
18. Code0 Development Documentation
19. Known Limitations
20. Future Improvements
21. Project Information

---

## 1. Project Overview

Electricity consumption in modern households is increasing with the growing use of electronic appliances, smart devices and home automation systems.

However, most households have limited visibility into their energy usage patterns, appliance-level consumption, unnecessary energy wastage and potential cost savings.

The Smart Home AI Energy Grid Optimizer addresses these challenges through an interactive energy management platform.

It combines a React-based frontend with a Python backend and machine learning components to monitor energy usage, forecast consumption, detect unusual patterns and provide intelligent recommendations.

The application also includes simulated smart meter readings and appliance controls to demonstrate how an intelligent household energy management system can operate.

### Core Capabilities

- Monitor household energy consumption.
- Visualize energy usage through interactive dashboards.
- Forecast future electricity consumption.
- Detect unusual energy consumption patterns.
- Monitor individual appliance activity.
- Simulate smart meter readings.
- Provide AI-assisted energy recommendations.
- Analyze energy costs and consumption trends.

---

## 2. Problem Statement

Traditional household electricity monitoring systems primarily display consumption readings without providing sufficient insights into future demand, unusual usage patterns or opportunities for optimization.

This creates several challenges:

- Difficulty identifying high-energy-consuming appliances.
- Limited understanding of daily and monthly consumption patterns.
- Lack of predictive insights into future electricity demand.
- Difficulty identifying abnormal consumption.
- Limited guidance on reducing electricity costs.
- Lack of a centralized interface for energy monitoring and appliance management.

This project aims to address these challenges through machine learning, data visualization and intelligent energy management.

---

## 3. Project Objectives

The primary objectives are:

1. Develop a centralized smart home energy monitoring dashboard.
2. Simulate smart meter readings and household energy activity.
3. Apply machine learning techniques to forecast energy consumption.
4. Detect unusual consumption patterns using anomaly detection.
5. Provide appliance-level monitoring and control.
6. Generate useful energy-saving recommendations.
7. Present energy consumption and cost information through interactive visualizations.
8. Build a modular frontend and backend architecture.

---

## 4. Key Features

### 4.1 Smart Energy Dashboard

- Centralized household energy overview.
- Energy consumption metrics.
- Power usage visualization.
- Historical consumption trends.
- Energy cost monitoring.
- Household energy performance indicators.

### 4.2 Energy Monitoring

- Simulated smart meter readings.
- Energy consumption updates.
- Current power usage information.
- Appliance activity monitoring.
- Energy consumption visualization.

### 4.3 Machine Learning-Based Forecasting

- Predictive household energy consumption analysis.
- Gradient Boosting-based forecasting.
- Historical consumption analysis.
- Forecast visualization.
- Insights into expected energy demand.

### 4.4 Anomaly Detection

- Identify unusual consumption patterns.
- Apply Isolation Forest-based anomaly detection.
- Use statistical Z-score analysis.
- Highlight abnormal energy usage.
- Help identify potential energy wastage.

### 4.5 Appliance Management

- View household appliances.
- Monitor appliance activity.
- Simulate appliance state changes.
- View appliance-level energy consumption.
- Demonstrate energy optimization through appliance controls.

### 4.6 AI Energy Assistant

- Interactive energy assistance interface.
- Energy usage explanations.
- Energy-saving suggestions.
- Contextual recommendations.
- Assistance with understanding consumption patterns.

### 4.7 Energy Analytics

- Historical consumption analysis.
- Energy usage trends.
- Cost-related insights.
- Consumption comparisons.
- Data visualization through interactive charts.

---

## 5. Application Modules

The application is organized into multiple functional modules.

| Module | Description |
|---|---|
| Dashboard | Displays an overview of household energy activity |
| Energy Monitoring | Presents simulated meter readings and usage metrics |
| Energy Analytics | Visualizes historical energy consumption |
| Forecasting | Predicts future energy consumption using machine learning |
| Anomaly Detection | Identifies unusual energy consumption patterns |
| Appliance Management | Displays and controls simulated household appliances |
| AI Assistant | Provides energy-related explanations and recommendations |
| System Overview | Presents household energy system information |

---

## 6. Application Workflow

The application follows this general workflow:

**Step 1: Initialize the Application**

The frontend starts and establishes communication with the Python backend.

**Step 2: Load Household Data**

The backend provides available household energy information and initializes the demonstration environment.

**Step 3: Monitor Energy Consumption**

The dashboard displays energy readings, consumption metrics and appliance activity.

**Step 4: Analyze Historical Data**

Energy information is processed to identify consumption trends and usage patterns.

**Step 5: Generate Forecasts**

The machine learning component estimates future energy consumption using historical information.

**Step 6: Detect Anomalies**

The anomaly detection component evaluates consumption patterns and identifies unusual activity.

**Step 7: Generate Recommendations**

The application presents insights and energy-saving suggestions through the dashboard and AI assistant.

**Step 8: Appliance Interaction**

Users can interact with simulated appliance controls and observe changes in the application.

---

## 7. System Architecture

The application follows a frontend-backend architecture with separate responsibilities for the user interface, API layer, data processing and machine learning components.

```text
                     USER
                      |
                      v
                REACT FRONTEND
             React + TypeScript + Vite
                      |
                      v
                   REST API
                      |
                      v
              PYTHON FASTAPI BACKEND
                      |
          +-----------+-----------+
          |           |           |
          v           v           v
      ENERGY DATA  MACHINE    APPLIANCE
      PROCESSING   LEARNING   MANAGEMENT
          |           |
          |      +----+----+
          |      |         |
          |      v         v
          |  FORECASTING  ANOMALY
          |              DETECTION
          |      |         |
          +------+---------+
                      |
                      v
                SQLITE DATABASE
                      |
                      v
                API RESPONSE
                      |
                      v
                REACT DASHBOARD
```

### Architecture Components

**Frontend Layer**

Built with React, TypeScript and Vite. It handles the user interface, dashboards, charts, navigation and interactive controls.

**Backend Layer**

Built using Python and FastAPI. It handles API requests, application logic, energy data processing and communication between application components.

**Machine Learning Layer**

Uses machine learning algorithms for energy consumption forecasting and anomaly detection.

**Database Layer**

Uses SQLite for application data persistence.

**Visualization Layer**

Uses interactive charts and dashboard components to display energy consumption, predictions and analytical results.

---

## 8. Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | React.js |
| Programming Languages | TypeScript, Python |
| Build Tool | Vite |
| Styling | CSS |
| Backend | Python |
| API Framework | FastAPI |
| Database | SQLite |
| Machine Learning | Scikit-learn |
| Forecasting | Gradient Boosting |
| Anomaly Detection | Isolation Forest, Z-score |
| Data Visualization | Recharts, D3 |
| UI Animations | Framer Motion |
| Icons | Lucide React |
| API Documentation | FastAPI Swagger UI |
| Testing | Pytest |
| Development Environment | Visual Studio Code |
| AI Development Assistance | Code0 VS Code Extension |

---

## 9. Machine Learning Approach

Machine learning is used to analyze energy consumption patterns and provide predictive insights.

### 9.1 Energy Consumption Forecasting

The forecasting component uses a Gradient Boosting model to estimate future household energy consumption.

The model uses available historical energy information to identify patterns and generate predictions.

**Purpose:**

- Estimate future energy demand.
- Understand consumption trends.
- Support energy planning.
- Provide predictive insights through the dashboard.

### 9.2 Anomaly Detection

The application uses two complementary approaches to identify unusual energy consumption.

**Isolation Forest**

Isolation Forest is used to identify observations that differ significantly from normal consumption patterns.

**Z-Score Analysis**

Z-score analysis identifies readings that deviate significantly from the statistical mean.

**Purpose:**

- Identify abnormal consumption.
- Highlight unexpected usage patterns.
- Support energy monitoring.
- Help users investigate potential energy wastage.

### 9.3 Model Output

Machine learning results are presented through the dashboard to make predictions and detected anomalies easier to understand.

The models provide analytical estimates and should not be interpreted as guaranteed predictions of actual electricity demand.

---

## 10. Project Structure

```text
SmartHome-AI-Energy-Grid-Optimizer/
│
├── backend/
│   ├── main.py
│   ├── requirements.txt
│   └── ...
│
├── docs/
│   └── ...
│
├── public/
│   └── assets/
│
├── src/
│   ├── assets/
│   ├── components/
│   ├── pages/
│   ├── services/
│   ├── hooks/
│   ├── utils/
│   ├── App.tsx
│   └── ...
│
├── .env.example
├── .gitignore
├── dashboard-preview.png
├── index.html
├── package.json
├── package-lock.json
├── start.ps1
├── tsconfig.json
├── vite.config.ts
└── README.md
```

The structure above summarizes the main repository directories. The backend and frontend contain additional implementation files.

---

## 11. Backend and API

The backend is developed using Python and FastAPI.

It provides API endpoints for communication between the frontend and backend services.

### Backend Responsibilities

- Initialize the application backend.
- Process energy-related requests.
- Provide household energy information.
- Handle simulated meter data.
- Support forecasting and anomaly detection.
- Provide health-check information.
- Serve structured responses to the frontend.

### API Documentation

The backend exposes interactive API documentation through FastAPI Swagger UI.

After starting the backend, open:

```text
http://127.0.0.1:8000/docs
```

### Health Check

The project includes a backend health-check endpoint:

```http
GET /api/capstone/health
```

This endpoint is used by the startup script to verify backend readiness.

Other API endpoints should be documented based on the actual implemented routes.

---

## 12. Database Design

The application uses SQLite for local data persistence.

The database supports the storage and retrieval of household energy information used by the application.

The backend initializes and refreshes the demonstration household data during startup.

The data model supports the application's energy monitoring and analytical workflows.

For exact table names, columns and relationships, refer to the backend database implementation.

---

## 13. Installation and Setup

### Prerequisites

Install the following tools:

- Python 3.10 or later.
- Node.js and npm.
- Git.
- Visual Studio Code.

### 13.1 Clone the Repository

```powershell
git clone https://github.com/SathyaManojBiyyapu/SmartHome-AI-Energy-Grid-Optimizer.git

cd SmartHome-AI-Energy-Grid-Optimizer
```

### 13.2 Start the Complete Application

The repository includes a PowerShell startup script that prepares and starts both the backend and frontend.

Run:

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

The script is designed to:

1. Check the required development tools.
2. Create the backend Python virtual environment if necessary.
3. Install backend dependencies.
4. Start the FastAPI backend.
5. Install frontend dependencies when required.
6. Start the Vite development server.

### 13.3 Validate the Startup Configuration

To check prerequisites and planned startup commands without starting the application:

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1 -Check
```

### 13.4 Start Without Installing Dependencies

If the virtual environment and frontend dependencies are already installed:

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1 -SkipInstall
```

### 13.5 Access the Application

Once the application starts, access the following URLs:

| Service | URL |
|---|---|
| Capstone Dashboard | http://localhost:5173/capstone |
| Main Dashboard | http://localhost:5173/ |
| Backend API | http://127.0.0.1:8000 |
| API Documentation | http://127.0.0.1:8000/docs |

The startup script also displays the demonstration login details for the local environment.

---

## 14. Environment Configuration

The application uses backend and frontend configuration files to manage local development settings.

Refer to `.env.example` and the backend configuration before adding environment variables.

Do not commit real API keys, passwords, database credentials or other secrets to the public repository.

---

## 15. Testing and Validation

Testing is important for ensuring that the application's frontend, backend and machine learning components work as expected.

### Areas to Validate

| Area | Validation |
|---|---|
| Backend | API startup and health-check response |
| Frontend | Application startup and page navigation |
| Database | Data initialization and retrieval |
| Energy Monitoring | Meter data and consumption display |
| Forecasting | Model prediction execution |
| Anomaly Detection | Detection of unusual sample readings |
| Appliance Controls | Simulated state changes |
| API Integration | Frontend and backend communication |
| Error Handling | Invalid requests and unavailable backend |

### Backend Testing

The project uses Pytest for Python backend testing.

From the backend directory, activate the virtual environment and run:

```powershell
cd backend

.\.venv\Scripts\Activate.ps1

python -m pytest
```

Record the actual test results after running the test suite.

### Frontend Build Validation

From the repository root:

```powershell
npm install

npm run build
```

The build command runs TypeScript project checks followed by the Vite production build.

---

## 16. Security and Error Handling

The application should handle invalid requests and unexpected failures without exposing sensitive implementation details.

Important considerations include:

- Backend request validation.
- Proper API error responses.
- Safe handling of configuration values.
- Separation of frontend and backend responsibilities.
- Avoiding hardcoded credentials.
- Handling unavailable backend services.
- Validating incoming data before processing.

The application should be treated as a demonstration and simulation platform unless connected to verified physical smart meter hardware and appropriately secured infrastructure.

---

## 17. Screenshots and Demonstration

### Dashboard Preview

The repository includes a dashboard preview image.

![Smart Home AI Energy Grid Optimizer Dashboard](dashboard-preview.png)

Additional screenshots can be added to demonstrate the application's functionality:

- Main energy dashboard.
- Energy monitoring interface.
- Forecasting results.
- Anomaly detection results.
- Appliance management interface.
- AI energy assistant.
- Energy analytics.

Store additional screenshots in:

```text
docs/screenshots/
```

Link them here using their actual filenames.

### Demo Video

Add a link to a recorded application walkthrough after creating and uploading the demonstration video.

---

## 18. Code0 Development Documentation

**Code0 VS Code Extension:**  
https://marketplace.visualstudio.com/items?itemName=frigga.code0

Code0 is the AI development tool required for the Frigga Cloud Labs technical assessment.

This section documents the use of Code0 while reviewing, improving and testing the Smart Home AI Energy Grid Optimizer.

### Development Activities

| No. | Development Activity | Independent Verification |
|---|---|---|
| 1 | Reviewing the existing frontend and backend architecture | Compare suggested changes with the actual repository structure |
| 2 | Reviewing FastAPI endpoints and request handling | Test relevant endpoints using Swagger UI |
| 3 | Reviewing energy forecasting and anomaly detection logic | Execute relevant model code with sample inputs and inspect outputs |
| 4 | Debugging frontend and backend integration | Run both services and verify dashboard data loading |
| 5 | Reviewing error handling and application reliability | Test invalid inputs, backend failures and application startup |

### Development Record

For each activity, document the following:

**Activity:** Name of the development task.

**Code0 Prompt:** The actual prompt given to Code0.

**Code0 Contribution:** What Code0 suggested or helped implement.

**Independent Verification:** How the suggested solution was reviewed and tested without relying solely on the generated response.

**Outcome:** What changed and whether the result worked as expected.

### Documentation File

Maintain detailed records in:

```text
docs/code0-usage.md
```

Only include activities that were genuinely performed using Code0. Replace the example activity descriptions with actual prompts, code changes, verification steps and outcomes before assessment submission.

---

## 19. Known Limitations

- The application uses simulated smart meter readings rather than verified physical smart meter hardware.
- Forecasting quality depends on the available historical data and model configuration.
- Machine learning predictions may differ from actual household consumption.
- Anomaly detection identifies statistical deviations and does not automatically establish the cause of unusual consumption.
- Appliance controls demonstrate simulated interactions rather than direct control of physical appliances.
- The AI assistant's recommendations should be treated as informational guidance.
- Production deployment would require additional infrastructure, monitoring and security validation.

---

## 20. Future Improvements

Potential improvements include:

- Integration with physical IoT smart meters.
- Real-time energy data streaming.
- Solar generation forecasting.
- Battery storage optimization.
- Dynamic electricity tariff integration.
- More advanced predictive models.
- Improved anomaly explanation.
- Automated appliance scheduling.
- Mobile application support.
- Cloud deployment and monitoring.
- Multi-household energy analytics.

---

## 21. Project Information

| Field | Details |
|---|---|
| Project Name | Smart Home AI Energy Grid Optimizer |
| Repository | SmartHome-AI-Energy-Grid-Optimizer |
| Repository Owner | SathyaManojBiyyapu |
| Frontend | React, TypeScript, Vite |
| Backend | Python, FastAPI |
| Database | SQLite |
| Machine Learning | Scikit-learn |
| Forecasting | Gradient Boosting |
| Anomaly Detection | Isolation Forest, Z-score |
| Testing | Pytest |
| Development Environment | Visual Studio Code |

**GitHub Repository:**  
https://github.com/SathyaManojBiyyapu/SmartHome-AI-Energy-Grid-Optimizer

---

*Smart Home AI Energy Grid Optimizer demonstrates the integration of frontend development, backend API engineering, machine learning, data analytics and interactive energy management in a unified application.*

---

![alt text](image.png)
![alt text](image-1.png)