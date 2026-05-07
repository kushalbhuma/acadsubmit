# AcadSubmit – Web-Based Student Project Management and Review Scheduling System

## Project Description
AcadSubmit is a web-based platform developed to manage and streamline the academic project workflow between students, guides, and administrators. The system provides functionalities such as project management, guide allocation, document submission, review scheduling, analytics, and blockchain-based document verification.

The platform helps institutions efficiently monitor project activities and improve communication between students and faculty members.

---

# Technologies Used

## Frontend
- HTML5
- CSS3
- JavaScript
- Jinja2 Templates
- Chart.js

## Backend
- Python 3
- Flask Framework

## Database
- SQLite3

## Python Libraries Used
- flask
- sqlite3
- hashlib
- json
- uuid
- datetime
- werkzeug

## Development Tools
- Visual Studio Code
- Python Virtual Environment (venv)

---

# Main Modules

## Student Module
- Project profile management
- Guide request system
- Document submission
- Review tracking
- Feedback viewing
- Conference viewing
- Risk analysis dashboard

## Guide Module
- Student management
- Document review and evaluation
- Review scheduling
- Conference management
- Student analytics dashboard

## Admin Module
- User management
- Guide allocation
- Blockchain monitoring
- Platform analytics

---

# Features

- Secure login and registration system
- Smart guide matching based on project keywords
- Blockchain-secured document records
- Student risk prediction analysis
- Review scheduling system
- Analytics dashboards using charts
- Role-based access control
- Document feedback management

---

# Project Structure

```text
acadsubmit_full/
│
├── app.py
├── acadsubmit.db
├── README.md
│
├── templates/
│   ├── admin/
│   ├── auth/
│   ├── guide/
│   └── student/
│
├── static/
│
├── uploads/
│   └── documents/
│
├── blockchain_blocks/
│
└── venv/
```
# Instructions to Execute the Code

## Step 1: Extract the Project Folder
Extract the project folder named `acadsubmit_full`.

## Step 2: Open Project in Visual Studio Code
Open the extracted project folder in Visual Studio Code.

## Step 3: Open Terminal
Open the terminal inside VS Code.

Menu:
Terminal → New Terminal

## Step 4: Activate Virtual Environment

### Windows
venv\Scripts\activate

After activation, `(venv)` will appear in the terminal.

## Step 5: Install Required Packages

pip install flask werkzeug

## Step 6: Run the Application

python app.py

## Step 7: Open the Application in Browser

http://127.0.0.1:5000