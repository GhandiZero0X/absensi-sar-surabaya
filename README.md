# 🏢 Attendance & Operational Management — SAR Surabaya

This repository contains a **Flask**-based web application for personnel and operational management at **SAR Surabaya**. The application provides core functionalities such as attendance tracking, employee data management, standby scheduling, internal announcements, and integrated report summaries.

---

## 🚀 Feature Summary

- **📊 Information Dashboard:** Summary of attendance statistics, standby status, and daily operational recaps.
- **👥 Employee Data Management (CRUD):** Comprehensive profile management, job positions, and personal employee data archives.
- **⏱️ Integrated Attendance System:** Daily check-in/check-out logging with support for importing data from fingerprint machines.
- **📅 Standby Schedule Management:** Organization of teams and operational standby shifts for SAR.
- **📝 Leave Request & Logging:** Management of sick leave, annual leave, and official duty requests along with their activity history.
- **📢 Internal Information Media:** Delivery of announcements and important updates to all personnel.

---

## 🛠️ Tech Stack

- **Backend:** Python 3.12, Flask
- **Database:** MySQL / MariaDB
- **Templating Engine:** Jinja2
- **Frontend:** HTML5, CSS3, JavaScript
- **Dependency Management:** `pip` (`requirements.txt`)

---

## 📂 Project Structure

The main directory structure of this repository is as follows:

```bash
absensi-sar-surabaya/
├── app/                        # Main Flask application package
│   ├── controllers/            # Business logic and request handlers
│   ├── development/            # Development artifacts & design documentation
│   │   ├── frontend/           # Static pages / UI mockups (HTML/CSS/JS)
│   │   ├── schema_usecase/     # CDM, PDM, ERD diagrams, and SQL schemas
│   │   └── sourcecode/         # Development code references or archives
│   ├── models/                 # Database models & table access
│   ├── routes/                 # Endpoint definitions and URL routing
│   ├── static/                 # Static assets (CSS, JS, images, fonts)
│   ├── templates/              # Jinja2-based HTML templates
│   ├── utils/                  # Utility and helper functions
│   └── __init__.py             # App module initialization
├── testing/                    # Testing scripts (unit & integration tests)
├── __init__.py                 # Root package initialization
├── .env.example                # Example environment variables template
├── .gitignore                  # List of files/folders ignored by Git
├── .hintrc                     # Frontend linter/hinting configuration
├── app.py                      # Main entry point to run the server
├── config.py                   # Application configuration & database connection
├── README.md                   # Project documentation
└── requirements.txt            # Python library/dependency list
```

### 📌 `app/development/` Folder Details
The `development/` folder is used to store supporting artifacts during the system design phase:
- **`frontend/`**: Stores static user interface prototypes before integration into Jinja2.
- **`schema_usecase/`**: Stores database architecture documentation (CDM, PDM, ERD diagrams) as well as `.sql` files for table creation and seed data.
- **`sourcecode/`**: Stores code experiments or archives created during the development process.

---

## ⚙️ Installation & Local Setup

Follow these steps to run the project on your local machine:

1. **Clone the repository:**
   ```bash
   git clone https://github.com/GhandiZero0X/absensi-sar-surabaya.git
   cd absensi-sar-surabaya
   ```

2. **Create and activate a virtual environment (recommended):**
   ```bash
   # Windows
   python -m venv .venv
   .\.venv\Scripts\activate

   # Linux / macOS
   python3 -m venv .venv
   source .venv/bin/activate
   ```

3. **Install all dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure the `.env` file:**
   Copy the `.env.example` file to `.env`, then adjust the values:
   ```bash
   # Windows
   copy .env.example .env

   # Linux / macOS
   cp .env.example .env
   ```
   Ensure the following variables are properly filled out in `.env`:
   ```env
   DATABASE_HOST=localhost
   DATABASE_PORT=3306
   DATABASE_USER=root
   DATABASE_PASSWORD=your_password
   DATABASE_NAME=basarnas_db
   SECRET_KEY=your_secret_key
   ```

5. **Create the database in MySQL / MariaDB:**
   Run the following SQL command in your MySQL client:
   ```sql
   CREATE DATABASE basarnas_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
   ```

6. **Import the database schema and initial data (optional):**
   If SQL files are available inside `app/development/schema_usecase/`, import them into the newly created database:
   ```bash
   mysql -u root -p basarnas_db < app/development/schema_usecase/sql/schema_basarnas.sql
   mysql -u root -p basarnas_db < app/development/schema_usecase/sql/seed_sample_data.sql
   ```

7. **Run the application:**
   ```bash
   python app.py
   ```
   The application can be accessed via your browser at `http://localhost:5000` (or according to the port configured in `config.py`).

---

## 🧪 Running Tests

To ensure the database connection and functions are working properly, run the test scripts located in the `testing/` folder:

```bash
# Using pytest (if installed)
pytest -q

# Or run the test script directly
python testing/test_connection.py
```

---

## 📋 Operational Notes & Contributing

- **Credential Security:** Never commit the `.env` file or database credentials to the repository.
- **DB Schema Management:** Please document any table structure changes back into the diagrams in `app/development/schema_usecase/` and the corresponding `.sql` files.
- **Fingerprint Integration:** IP/hostname configurations for attendance machines are managed through the device configuration model/table (`hostNameFpModel`).
- **Contribution Workflow:** Create a new branch (`git checkout -b feature/feature-name`), make your changes, and submit a Pull Request to the `main` branch.

---

## 📄 License & Contact

The copyright and license for this project are managed by the internal development team of **SAR Surabaya**. For further technical inquiries, please contact the repository maintainer.