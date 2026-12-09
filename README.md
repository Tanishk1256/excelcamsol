# SMART-ROUTE v1.0 — CNC CAPP & Delivery Estimator

A local Flask + SQLite prototype for a college IEM mini-project.

## Features
- Manual product dimensions and feature input
- PDF/JPG/PNG engineering drawing upload as a reference attachment
- Rule-based proposed CNC routing
- Editable CNC machine master data
- Operation setup/cycle-time estimates
- Sequential capacity-based completion estimate
- Estimated machine processing cost
- Printable route sheet
- Holiday calendar

## Important limitations
This is a planning prototype, not a validated production system.
- Drawing uploads are stored as references; dimensions/features must be manually confirmed.
- The included operation rules, machine records, cycle times, setup times and rates are demonstration values only.
- The estimator assumes a Monday–Saturday working calendar, one shift represented by each machine's available hours, sequential operations, and no live queue or breakdown data.
- It does not automatically interpret CAD geometry, generate CNC toolpaths, validate cutting parameters, or guarantee delivery.
- A manufacturing engineer/planner must review and approve every route, machine assignment, tolerance, time estimate and delivery promise.
- Do not enter confidential customer drawings until the company approves the data-handling arrangement.

## Run locally
1. Install Python 3.10 or newer.
2. Open a terminal in this folder.
3. Create and activate a virtual environment:
   - Windows: `py -m venv .venv` then `.venv\\Scripts\\activate`
   - macOS/Linux: `python3 -m venv .venv` then `source .venv/bin/activate`
4. Install dependencies: `pip install -r requirements.txt`
5. Start: `python app.py`
6. Open `http://127.0.0.1:5000`

The SQLite database `smart_route.db` is created automatically on first run.

## Before company use
1. Replace demo machine names/types/capacity/rates in **Machines**.
2. Replace illustrative operation rules and time standards in `route_for()` in `app.py`.
3. Confirm machine capabilities, tooling, fixtures, material constraints and inspection requirements with Excel Cam's planner.
4. Add actual shift calendars, machine downtime, existing job queue, material lead times and dispatch/transport buffers.
5. Validate estimates against completed jobs; record forecast error.
6. Change `app.secret_key`, disable debug mode, add authentication/authorization, backups and secure file handling before deployment.

## Project validation metrics
- Route approval rate
- Process-planning time per part
- Estimated vs actual operation time error
- Estimated vs actual delivery-date error
- Machine utilisation
- Rework/rejection caused by planning omissions

## Data model
- `machines`: machine type, available hours/day, setup and hourly rates
- `jobs`: product data, features, uploaded drawing reference, due date, estimate
- `operations`: generated route and scheduled operation windows
- `holidays`: non-working dates

## Suggested next development steps
- Add operation-specific machine capability (travel, spindle, tooling, work envelope)
- Add feature-level dimensions (hole count/diameter/depth, pocket L/W/depth, slots, threads)
- Add finite-capacity scheduling with parallel machines and existing job queues
- Add drawing parsing as an assisted feature, followed by mandatory human verification
- Add route revision/approval workflow and downloadable PDF/Excel route sheets
