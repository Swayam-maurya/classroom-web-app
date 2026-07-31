# Share-it: Advanced Academic Hub

A comprehensive, Flask-based classroom management and academic platform designed to streamline study material distribution, communication, and scheduling[cite: 6].

## 🌟 Key Features
*   **Role-Based Authentication:** Secure, tailored access for Admins, Teachers, Students, and Parents[cite: 6].
*   **Advanced Notes Repository:** Subject-wise organization beautifully split by Theory (Modules) and Practical (Experiments)[cite: 6].
*   **Smart File Uploads:** Direct integration with **Cloudflare R2** object storage. Features automatic **Image-to-PDF stitching** (converts multiple mobile photos into a single, print-ready A4 PDF).
*   **Integrated Syllabus Metadata:** View Course Codes, Marking Schemes, and Course Outcomes (COs) via interactive modals directly on the subject pages.
*   **WhatsApp-Style Chat:** Rich messaging complete with file attachments, live voice recording, emoji reactions, and true read-receipts[cite: 6].
*   **Interactive Academic Planner:** A unified, color-coded FullCalendar interface managing global classroom events, exams, and personal tasks[cite: 6].

## 🛠️ Tech Stack
*   **Backend:** Python, Flask, SQLAlchemy (PostgreSQL)[cite: 6]
*   **Storage & Processing:** Cloudflare R2, Pillow (Image Processing), fpdf2 (PDF Generation)
*   **Frontend:** HTML5, CSS3, Vanilla JavaScript, Bootstrap, FullCalendar[cite: 6]
*   **Production Server:** Gunicorn (Deployed via Render)

## 🚀 How to Run Locally

**1. Clone and Setup Virtual Environment:**
```bash
python -m venv .venv

# On Windows use: 
.venv\Scripts\activate

# On Mac/Linux use: 
source .venv/bin/activate

**2. Install Dependencies:**
```bash
pip install -r requirements.txt

3. Configure Environment Variables:
```bash
Create a .env file in the root directory and add your credentials:
DATABASE_URL=postgresql://username:password@localhost/shareit
CLOUDFLARE_ENDPOINT_URL=[https://your-endpoint.r2.cloudflarestorage.com](https://your-endpoint.r2.cloudflarestorage.com)
# Add your specific AWS/R2 Access Keys here

4. Initialize the Database:
flask db upgrade

5. Run the Application:
python run.py

# OR use Flask's built-in server:
flask run
