from flask import Flask, render_template, request, redirect, url_for, flash
import csv, os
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

EMAIL_ADDRESS = "jayashree13579g@gmail.com"  # Replace with your email
EMAIL_PASSWORD = "abcd ghji kmjh ikjh"      # Replace with app password

# Create CSVs if not exist
for file, headers in [(INVIGILATOR_FILE, ['ID','Name','Department','Email']),
                      (DUTY_FILE, ['ID','Invigilator','Exam','Date','Time','Notification','Message'])]:
    if not os.path.exists(file):
        with open(file,'w',newline='') as f:
            writer = csv.writer(f)
            writer.writerow(headers)

# -------------------- Helpers --------------------
def read_csv(file):
    with open(file,'r') as f:
        return list(csv.DictReader(f))

def write_csv(file, data, headers):
    with open(file,'w',newline='') as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        writer.writeheader()
        writer.writerows(data)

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
    except Exception as e:
        print(f"Email Error ({to_email}):", e)

# -------------------- Timing Parser --------------------
def parse_timing_railway(raw):
    """
    Converts 'HH:MM-HH:MM' to start/end time.
    Returns:
        (start_time, end_time) if valid
        None if NA/BUSY
        'after4' if end_time > 16:00
        'invalid' if wrong format
    """
    raw = str(raw).strip().lower()
    if raw in ["na","busy","none","nan",""]:
        return None
    try:
        start_str, end_str = raw.split("-")
        start_time = datetime.strptime(start_str.strip(), "%H:%M").time()
        end_time = datetime.strptime(end_str.strip(), "%H:%M").time()
        if end_time.hour > 16 or (end_time.hour == 16 and end_time.minute > 0):
            return "after4"
        return (start_time, end_time)
    except:
        return "invalid"

def generate_duties(df):
    duties = []
    day_columns = {"Monday":"mon","Tuesday":"tues","Wednesday":"wed",
                   "Thursday":"thurs","Friday":"fri","Saturday":"sat"}

    for _, row in df.iterrows():
        faculty = str(row.get("name","")).strip()
        for day, col in day_columns.items():
            timing = row.get(col,"")
            parsed = parse_timing_railway(timing)
            if parsed == "after4":
                raise ValueError(f"{faculty} has a timing ending after 16:00 on {day}.")
            elif parsed == "invalid":
                raise ValueError(f"{faculty} has invalid timing format on {day}.")
            elif parsed is None:
                duties.append({"faculty": faculty, "day": day, "assign_time": "Before 16:00"})
            else:
                duties.append({"faculty": faculty, "day": day,
                               "assign_time": f"{parsed[0].strftime('%H:%M')}-{parsed[1].strftime('%H:%M')}"})
    return duties

# -------------------- Routes --------------------
@app.route('/')
def index():
    return render_template("index.html")

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method=="POST":
        if request.form['username']=="admin" and request.form['password']=="admin":
            return redirect(url_for('dashboard'))
        flash("Invalid credentials","error")
        return redirect(url_for('login'))
    return render_template("login.html")

@app.route('/logout')
def logout():
    flash("Logged out","info")
    return redirect(url_for('login'))

@app.route('/dashboard')
def dashboard():
    return render_template(
        "dashboard.html",
        invigilators=read_csv(INVIGILATOR_FILE),
        duties=read_csv(DUTY_FILE)
    )

# -------------------- Add/Delete Invigilator --------------------
@app.route('/add_invigilator', methods=['GET','POST'])
def add_invigilator():
    if request.method=="POST":
        name = request.form['name']
        dept = request.form['department']
        email = request.form['email']

        data = read_csv(INVIGILATOR_FILE)
        new_id = str(len(data)+1)
        data.append({"ID": new_id,"Name": name,"Department": dept,"Email": email})
        write_csv(INVIGILATOR_FILE,data,['ID','Name','Department','Email'])
        flash("Invigilator added","success")
        return redirect(url_for('dashboard'))
    return render_template("add_invigilator.html")

@app.route('/delete_invigilator/<id>')
def delete_invigilator(id):
    data = read_csv(INVIGILATOR_FILE)
    data = [d for d in data if d['ID']!=id]
    write_csv(INVIGILATOR_FILE,data,['ID','Name','Department','Email'])
    flash("Deleted","info")
    return redirect(url_for('dashboard'))

@app.route('/delete_duty/<id>')
def delete_duty(id):
    data = read_csv(DUTY_FILE)
    data = [d for d in data if d['ID']!=id]
    write_csv(DUTY_FILE,data,['ID','Invigilator','Exam','Date','Time','Notification','Message'])
    flash("Duty deleted","info")
    return redirect(url_for('dashboard'))

# -------------------- Manual Duty --------------------
@app.route('/assign_duty', methods=['GET','POST'])
def assign_duty():
    inv = read_csv(INVIGILATOR_FILE)
    if request.method=="POST":
        inv_id = request.form['invigilator']
        exam = request.form['exam']
        date = request.form['date']
        time = request.form['time']

        duties = read_csv(DUTY_FILE)
        new_id = str(len(duties)+1)
        faculty = next((i for i in inv if i["ID"]==inv_id), None)

        if faculty:
            send_email(faculty['Email'],
                       "New Invigilation Duty",
                       f"Hello {faculty['Name']},\n\nYou are assigned for {exam} on {date} at {time}.\n\nRegards,\nAdmin")
            duties.append({
                "ID": new_id,
                "Invigilator": faculty["Name"],
                "Exam": exam,
                "Date": date,
                "Time": time,
                "Notification": "sent",
                "Message": "done"
            })
            write_csv(DUTY_FILE,duties,
                      ['ID','Invigilator','Exam','Date','Time','Notification','Message'])
            flash("Duty assigned","success")
        else:
            flash("Invigilator not found","error")
        return redirect(url_for('dashboard'))

    return render_template("assign_duty.html", invigilators=inv)

# -------------------- Upload Timetable --------------------
@app.route('/upload_timetable', methods=['GET','POST'])
def upload_timetable():
    if request.method=="POST":
        file = request.files.get('file')
        if not file or file.filename=="":
            flash("Select a file","error")
            return redirect(request.url)

        filepath = os.path.join(app.config['UPLOAD_FOLDER'], file.filename)
        file.save(filepath)
        df = pd.read_excel(filepath)
        df.columns = [c.strip().lower() for c in df.columns]

        required_cols = {"sl.no","name","desg","phno","email",
                         "mon","tues","wed","thurs","fri","sat"}
        if not required_cols.issubset(set(df.columns)):
            flash("Invalid Excel format! Required: "+", ".join(required_cols),"error")
            return redirect(request.url)

        # Add invigilators
        existing_inv = read_csv(INVIGILATOR_FILE)
        existing_emails = [i['Email'] for i in existing_inv]
        next_id = len(existing_inv)+1
        for _, row in df.iterrows():
            email = str(row.get("email","")).strip()
            if email and email not in existing_emails:
                existing_inv.append({
                    "ID": str(next_id),
                    "Name": str(row.get("name","")).strip(),
                    "Department": str(row.get("desg","")).strip(),
                    "Email": email
                })
                next_id += 1
        write_csv(INVIGILATOR_FILE,existing_inv,['ID','Name','Department','Email'])

        # Generate duties
        try:
            duties_generated = generate_duties(df)
        except ValueError as e:
            flash(str(e),"error")
            return redirect(request.url)

        existing_duties = read_csv(DUTY_FILE)
        next_id = len(existing_duties)+1
        for d in duties_generated:
            entry = {
                "ID": str(next_id),
                "Invigilator": d["faculty"],
                "Exam": "AUTO-EXAM",
                "Date": d["day"],
                "Time": d["assign_time"],
                "Notification": "sent",
                "Message": "auto-generated"
            }
            existing_duties.append(entry)
            next_id += 1

            inv = next((i for i in existing_inv if i["Name"]==d["faculty"]), None)
            if inv:
                send_email(inv["Email"],
                           "New Invigilation Duty Assigned",
                           f"Hello {d['faculty']},\n\nYou have been assigned for AUTO-EXAM on {d['day']} at {d['assign_time']}.\n\nRegards,\nAdmin")

        write_csv(DUTY_FILE,existing_duties,
                  ['ID','Invigilator','Exam','Date','Time','Notification','Message'])

        flash("Invigilators added, duties generated, and emails sent!","success")
        return redirect(url_for('dashboard'))

    return render_template("upload_timetable.html")

# -------------------- Run Server --------------------
if __name__=="__main__":
    app.run(debug=True)
