import streamlit as st
import mysql.connector
from datetime import datetime, timedelta
import matplotlib.pyplot as plt
import os
from dotenv import load_dotenv
from groq import Groq
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

# -----------------------------
# Load environment variables
# -----------------------------
load_dotenv()

api_key = os.getenv("Your groq id")          # Groq API key from .env
mysql_password = os.getenv("MYSQL_PASSWORD") # MySQL password from .env
email_user = os.getenv("Your mail")         # your email (e.g. Gmail) from .env
email_pass = os.getenv("Your Pass")         # your email app password from .env
signature_name = os.getenv("SIGNATURE_NAME", "Software Solutions")

# -----------------------------
# MySQL Connection
# -----------------------------
conn = mysql.connector.connect(
    host="localhost",
    user="root",
    password=mysql_password,
    database="chatbot_1"   # ✅ use chatbot_1
)

# -----------------------------
# Database Utility Functions
# -----------------------------
def add_task(conn, employee_id, employee_name, work_email, title, desc, deadline, priority):
    c = conn.cursor(dictionary=True)
    sql = """INSERT INTO tasks (employee_id, employee_name, work_email, task_title, task_description, deadline, priority, status) 
             VALUES (%s, %s, %s, %s, %s, %s, %s, %s)"""
    values = (employee_id, employee_name, work_email, title, desc, str(deadline), priority, "Pending")
    c.execute(sql, values)
    conn.commit()
    c.close()

def get_tasks(conn, status="Pending"):
    c = conn.cursor(dictionary=True)
    c.execute("SELECT * FROM tasks WHERE status=%s", (status,))
    tasks = c.fetchall()
    c.close()
    return tasks

def mark_complete(conn, task_id):
    c = conn.cursor()
    c.execute("UPDATE tasks SET status='Completed' WHERE task_id=%s", (task_id,))
    conn.commit()
    c.close()

def get_employees(conn):
    c = conn.cursor(dictionary=True)
    c.execute("""
    SELECT (@rownum := @rownum + 1) AS ordered_id, e.*
    FROM employees e, (SELECT @rownum := 0) r
    ORDER BY e.employee_id
    """)
    employees = c.fetchall()
    c.close()
    return employees

# -----------------------------
# Email Utility Function
# -----------------------------
def send_email(to_email, subject, body):
    msg = MIMEMultipart()
    msg['From'] = email_user
    msg['To'] = to_email
    msg['Subject'] = subject
    msg.attach(MIMEText(body, 'plain'))

    try:
        server = smtplib.SMTP('smtp.gmail.com', 587)  # Gmail SMTP
        server.starttls()
        server.login(email_user, email_pass)
        server.sendmail(email_user, to_email, msg.as_string())
        server.quit()
        return True
    except Exception as e:
        return f"Email failed: {e}"

# -----------------------------
# AI Follow-up Function
# -----------------------------
client = Groq(api_key=api_key)

def generate_followup(task_title, deadline, employee_name, employee_email=None):
    prompt = f"Write a polite reminder for employee {employee_name} about the pending task '{task_title}' with deadline {deadline}."
    ai_message = ""  # initialize

    try:
        response = client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=[{"role": "user", "content": prompt}]
        )
        ai_message = response.choices[0].message.content.strip()

        # ✅ Remove any existing signature line from AI message
        for line in ["Best regards,", "Regards,", "Sincerely,", "Kind regards,"]:
            if line in ai_message:
                ai_message = ai_message.split(line)[0].strip()

        # ✅ Append your clean signature
        ai_message += "\n\nBest regards,\nSoftware Solutions"

        # Send email if available
        if employee_email:
            subject = f"Reminder: Task '{task_title}' is due soon"
            send_email(employee_email, subject, ai_message)

        return ai_message
    except Exception as e:
        return f"(AI reminder unavailable: {e})"

# -----------------------------
# Streamlit UI
# -----------------------------
st.title("📝 Task & Follow-up BOT")

# Sidebar Navigation
menu = st.sidebar.radio("Navigation", ["Tasks", "Employees"])

# -----------------------------
# Tasks Page
# -----------------------------
if menu == "Tasks":
    st.subheader("➕ Add a New Task")
    employee_id = st.text_input("Employee ID ")
    employee_name = st.text_input("Employee Name")
    work_email = st.text_input("Work Email")
    title = st.text_input("Task Title")
    desc = st.text_area("Task Description")
    deadline = st.date_input("Deadline")
    priority = st.selectbox("Priority", ["High", "Medium", "Low"])

    if st.button("Add Task"):
        add_task(conn, employee_id, employee_name, work_email, title, desc, deadline, priority)
        st.success(f"Task '{title}' assigned to {employee_name} added with email {work_email}!")

    # Pending Tasks
    st.subheader("📋 Pending Tasks")
    pending_tasks = get_tasks(conn, "Pending")
    for task in pending_tasks:
        st.write(f"👤 {task['employee_name']} (ID: {task['employee_id']}) — 🔹 {task['task_title']} (Due: {task['deadline']}, Priority: {task['priority']}) — 📧 {task.get('work_email','Not set')}")
        if st.button(f"Mark Complete {task['task_id']}", key=f"complete_{task['task_id']}"):
            mark_complete(conn, task['task_id'])
            st.success(f"Task '{task['task_title']}' for {task['employee_name']} marked complete!")

    # Completed Tasks
    st.subheader("✅ Completed Tasks")
    completed_tasks = get_tasks(conn, "Completed")
    for task in completed_tasks:
        st.write(f"👤 {task['employee_name']} (ID: {task['employee_id']}) — ✅ {task['task_title']} (Completed)")

    # AI Follow-ups
    st.subheader("⏰ AI Follow-ups")
    today = datetime.now().date()
    for task in pending_tasks:
        deadline = task['deadline']
        if isinstance(deadline, str):
            deadline = datetime.fromisoformat(deadline).date()
        if deadline <= today + timedelta(days=1):
            ai_message = generate_followup(task['task_title'], deadline, task['employee_name'], task.get('work_email'))
            st.info(f"🤖 {ai_message} {'📧 Email sent!' if task.get('work_email') else ''}")

    # Reports
    st.subheader("📊 Task Report")
    stats = {"Completed": len(completed_tasks), "Pending": len(pending_tasks)}
    completed = stats["Completed"]
    pending = stats["Pending"]
    total = completed + pending

    if total > 0:
        progress = (completed / total) * 100
        st.write(f"✅ Completed: {completed}, ⏳ Pending: {pending}, 📊 Progress: {progress:.1f}%")

        fig, ax = plt.subplots()
        ax.bar(["Completed", "Pending"], [completed, pending], color=["green", "orange"])
        ax.set_ylabel("Number of Tasks")
        ax.set_title("Task Completion Report")
        st.pyplot(fig)

# -----------------------------
# Employees Page
# -----------------------------
elif menu == "Employees":
    st.subheader("👥 Employee Management")

    @st.cache_data
    def load_employees():
        conn = mysql.connector.connect(
            host="localhost",
            user="root",
            password=mysql_password,
            database="chatbot_1"
        )
        c = conn.cursor(dictionary=True)
        c.execute("""
            SELECT (@rownum := @rownum + 1) AS ordered_id, e.*
            FROM employees e, (SELECT @rownum := 0) r
            ORDER BY e.employee_id
        """)
        employees = c.fetchall()
        c.close()
        conn.close()
        return employees

    @st.cache_data
    def load_tasks():
        conn = mysql.connector.connect(
            host="localhost",
            user="root",
            password=mysql_password,
            database="chatbot_1"
        )
        c = conn.cursor(dictionary=True)
        c.execute("SELECT * FROM tasks")
        tasks = c.fetchall()
        c.close()
        conn.close()
        return tasks

    # 👇 Call the functions before looping
    employees = load_employees()
    tasks = load_tasks()

    # Group tasks by employee_id
    tasks_by_emp = {}
    for t in tasks:
        tasks_by_emp.setdefault(t['employee_id'], []).append(t)

    st.subheader("📋 Employee List")
    for emp in employees:
        st.write(
            f"🆔 {emp['ordered_id']} — 👤 {emp['employee_name']} "
            f"— 💼 {emp.get('designation','')} — 🏢 {emp.get('department','')} "
            f"— 📧 {emp.get('work_email','Not set')}"
        )

        emp_tasks = tasks_by_emp.get(emp['employee_id'], [])
        if emp_tasks:
            for t in emp_tasks:
                if t['status'] == "Completed":
                    st.write(f"   ✅ {t['task_title']} (Completed, Deadline: {t['deadline']})")
                else:
                    st.write(f"   ⏳ {t['task_title']} (Pending, Deadline: {t['deadline']}, Priority: {t.get('priority','N/A')})")
        else:
            st.write("   No tasks assigned.")