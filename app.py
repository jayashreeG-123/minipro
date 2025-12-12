from flask import Flask, render_template, request, redirect, url_for, flash
import csv, os, re
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import pandas as pd
from datetime import datetime

app = Flask(__name__)
app.secret_key = "supersecretkey"

UPLOAD_FOLDER = 'uploads'
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

INVIGILATOR_FILE = 'add_invigilator.csv'
DUTY_FILE = 'assign_duty.csv'

EMAIL_ADDRESS = "example@gmail.com"
EMAIL_PASSWORD = "password"

# Create CSV files if not present
for file, headers in [
    (INVIGILATOR_FILE, ['ID','Name','Department','Email']),
    (DUTY_FILE, ['ID','Invigilator','Exam','Date','Time','Notification','Message'])
]:
    if not os.path.exists(file):
        with open(file,'w',newline='') as f:
            writer = csv.writer(f)
            writer.writerow(headers)


# ---------------- CSV UTILS ----------------
def read_csv(file):
    with open(file,'r') as f:
        return list(csv.DictReader(f))

def write_csv(file, data, headers):
    with open(file,'w',newline='') as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        writer.writeheader()
        writer.writerows(data)


# ---------------- EMAIL ----------------
def send_email(to_email, subject, body):
    try:
        msg = MIMEMultipart()
        msg["From"] = EMAIL_ADDRESS
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.attach(MIMEText(body, "plain"))

        server = smtplib.SMTP("smtp.gmail.com", 587)
        server.starttls()
        server.login(EMAIL_ADDRESS, EMAIL_PASSWORD)
        server.send_message(msg)
        server.quit()
    except:
        pass  # avoid crashing when email fails


# ---------------- UNIVERSAL TIME PARSER ----------------
def parse_timing_railway(raw):
    """
    Accepts ANY format like:
    10-12, 9-11, 10:00-12:00, 10.00-12.00, 10am-12pm, 10 to 12
    Returns:
        (start, end)  -> valid
        None          -> NA/BUSY
        "after4"      -> invalid (ends after 4 PM)
        "invalid"     -> invalid format
    """
    if raw is None:
        return None

    raw = str(raw).strip().lower()

    if raw in ["na", "busy", "none", "nan", ""]:
        return None

    # remove spaces
    raw = raw.replace(" ", "")

    # Replace variations
    raw = raw.replace("to", "-")
    raw = raw.replace(".", ":")
    raw = raw.replace("–", "-")

    # Convert 10am → 10:00
    raw = re.sub(r"(\d+)(am)", r"\1:00", raw)
    raw = re.sub(r"(\d+)(pm)", lambda m: f"{int(m.group(1))+12}:00", raw)

    # Handle Excel time like 10:00:00
    if ":" in raw and raw.count(":") == 2:
        parts = raw.split(":")
        raw = f"{parts[0]}:{parts[1]}"

    # If missing minutes: 10-12 → 10:00-12:00
    if "-" in raw:
        s, e = raw.split("-")
        if ":" not in s:
            s = f"{s}:00"
        if ":" not in e:
            e = f"{e}:00"
        raw = f"{s}-{e}"

    # FINAL strict conversion
    try:
        s, e = raw.split("-")
        start = datetime.strptime(s, "%H:%M").time()
        end = datetime.strptime(e, "%H:%M").time()

        # After 4 PM check
        if end.hour > 16 or (end.hour == 16 and end.minute > 0):
            return "after4"

        return (start, end)

    except:
        return "invalid"


# ---------------- TIME OVERLAP ----------------
def time_overlaps(a_start, a_end, b_start, b_end):
    return max(a_start, b_start) < min(a_end, b_end)


# ---------------- ROUTES ----------------
@app.route('/')
def index():
    return render_template("index.html")


@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == "POST":
        if request.form['username'] == "admin" and request.form['password'] == "admin":
            return redirect(url_for('dashboard'))
        flash("Invalid credentials", "error")
        return redirect(url_for('login'))
    return render_template("login.html")


@app.route('/logout')
def logout():
    flash("Logged out", "info")
    return redirect(url_for('login'))


@app.route('/dashboard')
def dashboard():
    return render_template(
        "dashboard.html",
        invigilators=read_csv(INVIGILATOR_FILE),
        duties=read_csv(DUTY_FILE)
    )


# ---------------- ADD INVIGILATOR ----------------
@app.route('/add_invigilator', methods=['GET','POST'])
def add_invigilator():
    if request.method == "POST":
        name = request.form['name']
        dept = request.form['department']
        email = request.form['email']

        data = read_csv(INVIGILATOR_FILE)
        new_id = str(len(data)+1)

        data.append({
            "ID": new_id,
            "Name": name,
            "Department": dept,
            "Email": email
        })

        write_csv(INVIGILATOR_FILE, data, ['ID','Name','Department','Email'])
        flash("Invigilator added successfully!", "success")
        return redirect(url_for('dashboard'))

    return render_template("add_invigilator.html")


# ---------------- DELETE INVIGILATOR ----------------
@app.route('/delete_invigilator/<id>')
def delete_invigilator(id):
    data = read_csv(INVIGILATOR_FILE)
    data = [d for d in data if d['ID'] != id]
    write_csv(INVIGILATOR_FILE, data, ['ID','Name','Department','Email'])
    flash("Invigilator deleted!", "info")
    return redirect(url_for('dashboard'))


@app.route('/delete_duty/<id>')
def delete_duty(id):
    data = read_csv(DUTY_FILE)
    data = [d for d in data if d['ID'] != id]
    write_csv(DUTY_FILE, data, ['ID','Invigilator','Exam','Date','Time','Notification','Message'])
    flash("Duty deleted!", "info")
    return redirect(url_for('dashboard'))


# ---------------- ASSIGN DUTY (FULLY FIXED) ----------------
@app.route('/assign_duty', methods=['GET','POST'])
def assign_duty():
    inv = read_csv(INVIGILATOR_FILE)

    if request.method == "POST":
        inv_id = request.form['invigilator']
        exam = request.form['exam']
        date = request.form['date']
        duty_time = request.form['time']

        # Parse duty time
        try:
            duty_s, duty_e = duty_time.split("-")
            duty_start = datetime.strptime(duty_s, "%H:%M").time()
            duty_end = datetime.strptime(duty_e, "%H:%M").time()
        except:
            flash("Invalid duty time format!", "error")
            return redirect(url_for('dashboard'))

        # After 4pm check
        if duty_end.hour > 16 or (duty_end.hour == 16 and duty_end.minute > 0):
            flash("Duty cannot be after 4 PM!", "error")
            return redirect(url_for('dashboard'))

        faculty = next((i for i in inv if i["ID"] == inv_id), None)
        if not faculty:
            flash("Invigilator not found!", "error")
            return redirect(url_for('dashboard'))

        # Load timetable
        timetable_path = "uploads/latest.xlsx"
        if not os.path.exists(timetable_path):
            flash("Upload timetable first!", "error")
            return redirect(url_for('dashboard'))

        df = pd.read_excel(timetable_path)
        df.columns = [c.strip().lower() for c in df.columns]

        frow = df[df['email'] == faculty['Email']]
        if frow.empty:
            flash("Faculty not found in timetable!", "error")
            return redirect(url_for('dashboard'))

        # Convert date → weekday
        weekday = datetime.strptime(date, "%Y-%m-%d").strftime("%A")

        colmap = {
            "Monday": "mon",
            "Tuesday": "tues",
            "Wednesday": "wed",
            "Thursday": "thurs",
            "Friday": "fri",
            "Saturday": "sat"
        }

        day_col = colmap.get(weekday)
        if not day_col:
            flash("Invalid day!", "error")
            return redirect(url_for('dashboard'))

        busy_raw = frow.iloc[0][day_col]
        busy_parsed = parse_timing_railway(busy_raw)

        # invalid timing in sheet
        if busy_parsed == "invalid":
            flash("Invalid timing format in timetable!", "error")
            return redirect(url_for('dashboard'))

        # busy ends after 4pm
        if busy_parsed == "after4":
            flash("Faculty has class after 4 PM!", "error")
            return redirect(url_for('dashboard'))

        # Faculty busy and overlaps
        if busy_parsed is not None:
            b_start, b_end = busy_parsed
            if time_overlaps(duty_start, duty_end, b_start, b_end):

                duties = read_csv(DUTY_FILE)
                new_id = str(len(duties)+1)

                duties.append({
                    "ID": new_id,
                    "Invigilator": faculty["Name"],
                    "Exam": exam,
                    "Date": date,
                    "Time": duty_time,
                    "Notification": "notsent",
                    "Message": "busy"
                })

                write_csv(DUTY_FILE, duties,
                          ['ID','Invigilator','Exam','Date','Time','Notification','Message'])

                flash(f"Faculty is BUSY from {b_start}-{b_end}. Duty NOT assigned!", "error")
                return redirect(url_for('dashboard'))

        # ---------------- SAFE: ASSIGN DUTY ----------------
        duties = read_csv(DUTY_FILE)
        new_id = str(len(duties)+1)

        send_email(
            faculty['Email'],
            "New Invigilation Duty",
            f"Hello {faculty['Name']},\n\nYou are assigned for {exam} on {date} at {duty_time}.\n\nRegards,\nAdmin"
        )

        duties.append({
            "ID": new_id,
            "Invigilator": faculty["Name"],
            "Exam": exam,
            "Date": date,
            "Time": duty_time,
            "Notification": "sent",
            "Message": "done"
        })

        write_csv(DUTY_FILE, duties,
                  ['ID','Invigilator','Exam','Date','Time','Notification','Message'])

        flash("Duty assigned successfully!", "success")
        return redirect(url_for('dashboard'))

    return render_template("assign_duty.html", invigilators=inv)


# ---------------- UPLOAD TIMETABLE ----------------
@app.route('/upload_timetable', methods=['GET','POST'])
def upload_timetable():
    if request.method == "POST":
        file = request.files.get('file')

        if not file:
            flash("No file selected!", "error")
            return redirect(request.url)

        path = os.path.join(app.config['UPLOAD_FOLDER'], "latest.xlsx")
        file.save(path)

        df = pd.read_excel(path)
        df.columns = [c.strip().lower() for c in df.columns]

        needed = {"sl.no","name","desg","phno","email","mon","tues","wed","thurs","fri","sat"}

        if not needed.issubset(df.columns):
            flash("Incorrect Excel format!", "error")
            return redirect(request.url)

        inv = read_csv(INVIGILATOR_FILE)
        emails = [i['Email'] for i in inv]
        next_id = len(inv)+1

        for _, r in df.iterrows():
            email = str(r['email']).strip()
            if email and email not in emails:
                inv.append({
                    "ID": str(next_id),
                    "Name": r['name'],
                    "Department": r['desg'],
                    "Email": email
                })
                next_id += 1

        write_csv(INVIGILATOR_FILE, inv, ['ID','Name','Department','Email'])

        flash("Timetable uploaded successfully!", "success")
        return redirect(url_for('dashboard'))

    return render_template("upload_timetable.html")


# ---------------- RUN ----------------
if __name__ == "__main__":
    app.run(debug=True)
