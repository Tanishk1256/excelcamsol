from flask import Flask, render_template, request, redirect, url_for, flash, send_from_directory
import sqlite3, os, json, math, uuid
from datetime import datetime, date, timedelta
from werkzeug.utils import secure_filename

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "smart_route.db")
UPLOAD_DIR = os.path.join(BASE, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)
ALLOWED = {"pdf", "png", "jpg", "jpeg"}
app = Flask(__name__)
app.secret_key = "change-this-secret-key-before-deployment"
app.config["MAX_CONTENT_LENGTH"] = 12 * 1024 * 1024

def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    con = db()
    con.executescript("""
    CREATE TABLE IF NOT EXISTS machines(
      id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE, machine_type TEXT,
      available_hours REAL, setup_rate REAL, hourly_rate REAL, enabled INTEGER DEFAULT 1
    );
    CREATE TABLE IF NOT EXISTS holidays(day TEXT PRIMARY KEY, note TEXT);
    CREATE TABLE IF NOT EXISTS jobs(
      id INTEGER PRIMARY KEY AUTOINCREMENT, job_no TEXT, product_name TEXT, material TEXT,
      length REAL, width REAL, thickness REAL, quantity INTEGER, tolerance TEXT,
      features TEXT, drawing_file TEXT, created_at TEXT, due_date TEXT,
      total_hours REAL, estimated_cost REAL, status TEXT DEFAULT 'Planned'
    );
    CREATE TABLE IF NOT EXISTS operations(
      id INTEGER PRIMARY KEY AUTOINCREMENT, job_id INTEGER, op_no INTEGER, operation TEXT,
      machine_id INTEGER, setup_min REAL, cycle_min REAL, batch_hours REAL,
      start_date TEXT, finish_date TEXT, notes TEXT,
      FOREIGN KEY(job_id) REFERENCES jobs(id), FOREIGN KEY(machine_id) REFERENCES machines(id)
    );
    """)
    count=con.execute("SELECT COUNT(*) FROM machines").fetchone()[0]
    if count == 0:
        # Demonstration values only. Replace with verified company machine data.
        demo=[
          ("CNC Milling 01","CNC Milling",8,30,900),
          ("CNC Milling 02","CNC Milling",8,30,850),
          ("CNC Drilling 01","CNC Drilling",8,20,700)
        ]
        con.executemany("INSERT INTO machines(name,machine_type,available_hours,setup_rate,hourly_rate) VALUES(?,?,?,?,?)",demo)
    con.commit(); con.close()

def workday(d):
    return d.weekday() < 6

def next_workday(d):
    while not workday(d):
        d += timedelta(days=1)
    return d

def add_working_hours(start, hours, daily_hours, holidays):
    """Capacity-based single-machine scheduling, Monday-Saturday; holidays excluded."""
    cur=next_workday(start)
    remaining=max(0.0, float(hours))
    while remaining > 1e-8:
        if cur.isoformat() in holidays or not workday(cur):
            cur += timedelta(days=1); cur=next_workday(cur); continue
        remaining -= daily_hours
        if remaining > 1e-8:
            cur += timedelta(days=1); cur=next_workday(cur)
    return cur

def route_for(features, material, thickness, quantity):
    """Transparent starter rules; planner must review and approve every route."""
    ops=[]
    # Raw stock preparation is included as an external operation, not CNC.
    ops.append(("Raw material preparation","CNC Milling",8,2.0,"Confirm stock size and allowance."))
    if features.get("face"):
        ops.append(("Facing / datum preparation","CNC Milling",5,1.2,"Establish reference face and datum."))
    if features.get("pocket"):
        ops.append(("Pocket milling","CNC Milling",12,3.0,"Verify pocket length, width and depth; select toolpath."))
    if features.get("holes"):
        ops.append(("Hole drilling / boring as required","CNC Drilling",8,1.0,"Confirm hole diameter, position and tolerance."))
    if features.get("profile"):
        ops.append(("Profile / contour milling","CNC Milling",10,2.0,"Verify profile and clamping method."))
    if features.get("threads"):
        ops.append(("Thread machining","CNC Drilling",8,1.0,"Confirm thread specification and tool."))
    ops.append(("Deburring and edge finishing","CNC Milling",3,0.5,"Manual finishing; machine assignment is indicative."))
    ops.append(("Dimensional inspection","CNC Milling",5,0.6,"Inspect critical dimensions using approved gauges."))
    return ops

def schedule_route(route, quantity, start, machines, holidays):
    """Simple sequential schedule; each operation is assigned to an enabled matching machine."""
    rows=[]; cursor=start; total_cost=0; total_hours=0
    for idx,(op,mtype,setup_min,cycle_min,note) in enumerate(route, start=10):
        candidates=[m for m in machines if m["machine_type"]==mtype and m["enabled"]]
        if not candidates:
            candidates=[m for m in machines if m["enabled"]]
        if not candidates:
            raise ValueError("No enabled machines configured. Add machines in Settings.")
        # Pick lowest hourly rate as a basic rule; real selection should include capability and load.
        machine=sorted(candidates,key=lambda m:m["hourly_rate"])[0]
        batch_hours=(setup_min + cycle_min*quantity)/60.0
        start_day=next_workday(cursor)
        finish=add_working_hours(start_day,batch_hours,machine["available_hours"],holidays)
        cost=batch_hours*machine["hourly_rate"]
        rows.append({"op_no":idx,"operation":op,"machine":machine["name"],"machine_id":machine["id"],
                     "setup_min":setup_min,"cycle_min":cycle_min,"batch_hours":round(batch_hours,2),
                     "start":start_day.isoformat(),"finish":finish.isoformat(),"notes":note,
                     "cost":round(cost,2)})
        total_hours += batch_hours; total_cost += cost
        cursor=finish + timedelta(days=1)
    return rows, round(total_hours,2), round(total_cost,2), rows[-1]["finish"] if rows else start.isoformat()

@app.route("/")
def index():
    con=db()
    jobs=con.execute("SELECT * FROM jobs ORDER BY id DESC LIMIT 8").fetchall()
    machines=con.execute("SELECT * FROM machines ORDER BY id").fetchall()
    con.close()
    return render_template("index.html",jobs=jobs,machines=machines)

@app.route("/plan", methods=["GET","POST"])
def plan():
    if request.method=="GET":
        con=db(); machines=con.execute("SELECT * FROM machines WHERE enabled=1").fetchall(); con.close()
        return render_template("plan.html",machines=machines)
    try:
        product=request.form.get("product_name","Unnamed part").strip()
        material=request.form.get("material","Unknown")
        length=float(request.form.get("length",0)); width=float(request.form.get("width",0)); thickness=float(request.form.get("thickness",0))
        qty=int(request.form.get("quantity",1))
        if min(length,width,thickness)<=0 or qty<1: raise ValueError("Dimensions and quantity must be greater than zero.")
        features={k:request.form.get(k)=="on" for k in ["face","pocket","holes","profile","threads"]}
        if not any(features.values()): raise ValueError("Select at least one manufacturing feature.")
        tolerance=request.form.get("tolerance","Not specified")
        start=date.fromisoformat(request.form.get("start_date") or date.today().isoformat())
        drawing=None
        f=request.files.get("drawing")
        if f and f.filename:
            ext=f.filename.rsplit(".",1)[-1].lower()
            if ext not in ALLOWED: raise ValueError("Drawing must be PDF, PNG or JPG.")
            drawing=uuid.uuid4().hex+"_"+secure_filename(f.filename)
            f.save(os.path.join(UPLOAD_DIR,drawing))
        con=db()
        machines=con.execute("SELECT * FROM machines WHERE enabled=1").fetchall()
        holidays={r["day"] for r in con.execute("SELECT day FROM holidays").fetchall()}
        route=route_for(features,material,thickness,qty)
        rows,total_hours,total_cost,due=schedule_route(route,qty,start,machines,holidays)
        job_no="SR-"+datetime.now().strftime("%y%m%d%H%M%S")
        cur=con.execute("""INSERT INTO jobs(job_no,product_name,material,length,width,thickness,quantity,tolerance,features,drawing_file,created_at,due_date,total_hours,estimated_cost)
          VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
          (job_no,product,material,length,width,thickness,qty,tolerance,json.dumps(features),drawing,datetime.now().isoformat(timespec="minutes"),due,total_hours,total_cost))
        job_id=cur.lastrowid
        for r in rows:
            con.execute("""INSERT INTO operations(job_id,op_no,operation,machine_id,setup_min,cycle_min,batch_hours,start_date,finish_date,notes)
              VALUES(?,?,?,?,?,?,?,?,?,?)""",(job_id,r["op_no"],r["operation"],r["machine_id"],r["setup_min"],r["cycle_min"],r["batch_hours"],r["start"],r["finish"],r["notes"]))
        con.commit(); con.close()
        return redirect(url_for("job_detail",job_id=job_id))
    except Exception as e:
        flash(str(e),"error")
        return redirect(url_for("plan"))

@app.route("/job/<int:job_id>")
def job_detail(job_id):
    con=db()
    job=con.execute("SELECT * FROM jobs WHERE id=?",(job_id,)).fetchone()
    if not job: con.close(); return "Job not found",404
    ops=con.execute("""SELECT o.*,m.name machine FROM operations o JOIN machines m ON o.machine_id=m.id
                       WHERE o.job_id=? ORDER BY o.op_no""",(job_id,)).fetchall()
    con.close()
    return render_template("job.html",job=job,ops=ops,features=json.loads(job["features"]))

@app.route("/machines", methods=["GET","POST"])
def machines():
    con=db()
    if request.method=="POST":
        try:
            con.execute("INSERT INTO machines(name,machine_type,available_hours,setup_rate,hourly_rate,enabled) VALUES(?,?,?,?,?,1)",
              (request.form["name"],request.form["machine_type"],float(request.form["available_hours"]),float(request.form["setup_rate"]),float(request.form["hourly_rate"])))
            con.commit(); flash("Machine added.","success")
        except Exception as e: flash("Could not add machine: "+str(e),"error")
        con.close(); return redirect(url_for("machines"))
    rows=con.execute("SELECT * FROM machines ORDER BY id").fetchall(); con.close()
    return render_template("machines.html",machines=rows)

@app.route("/machine/<int:machine_id>/toggle", methods=["POST"])
def toggle_machine(machine_id):
    con=db(); con.execute("UPDATE machines SET enabled=1-enabled WHERE id=?",(machine_id,)); con.commit(); con.close()
    return redirect(url_for("machines"))

@app.route("/holidays", methods=["GET","POST"])
def holidays():
    con=db()
    if request.method=="POST":
        con.execute("INSERT OR REPLACE INTO holidays(day,note) VALUES(?,?)",(request.form["day"],request.form.get("note","")))
        con.commit(); con.close(); return redirect(url_for("holidays"))
    rows=con.execute("SELECT * FROM holidays ORDER BY day").fetchall(); con.close()
    return render_template("holidays.html",holidays=rows)

@app.route("/uploads/<path:filename>")
def uploaded_file(filename):
    return send_from_directory(UPLOAD_DIR,filename)

@app.route("/health")
def health():
    return {"status":"ok","app":"SMART-ROUTE","version":"1.0"}

if __name__=="__main__":
    init_db()
    app.run(debug=True, host="127.0.0.1", port=5000)
