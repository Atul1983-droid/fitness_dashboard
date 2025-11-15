# -------------------------------------------------
# app.py  –  Personal Fitness Dashboard (colorful + workouts)
# -------------------------------------------------
import streamlit as st
import pandas as pd
import matplotlib.pyplot as plt
import xml.etree.ElementTree as ET
import requests
import json
import time
import datetime
from io import BytesIO
import os

# ---------- 0. Files ----------
CONFIG_FILE   = "config.json"
WORKOUTS_FILE = "workouts.json"

def load_json(path, default):
    if os.path.exists(path):
        with open(path, "r") as f:
            return json.load(f)
    return default

def save_json(path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2)

config   = load_json(CONFIG_FILE,   {"weight": 85, "age": 41, "strava_token": ""})
workouts = load_json(WORKOUTS_FILE, {})

# ---------- 0. MET values ----------
MET = {
    "Outdoor Walk": 3.8,
    "Outdoor Cycling": 8.0,
    "Indoor Run": 10.0,
    "Swim": 7.0,
    "Other": 5.0
}

# ---------- 1. Apple Health parser ----------
def parse_apple_health_xml(file):
    try:
        tree = ET.parse(BytesIO(file.getvalue()))
        root = tree.getroot()
        rows = []
        for rec in root.findall('Record'):
            rtype = rec.get('type')
            if rtype in [
                'HKQuantityTypeIdentifierStepCount',
                'HKQuantityTypeIdentifierDistanceWalkingRunning',
                'HKQuantityTypeIdentifierActiveEnergyBurned',
                'HKQuantityTypeIdentifierHeartRate'
            ]:
                rows.append({
                    'type': rtype.split('Identifier')[-1],
                    'startDate': rec.get('startDate'),
                    'value': rec.get('value'),
                    'unit': rec.get('unit')
                })
        return pd.DataFrame(rows)
    except Exception as e:
        st.error(f"XML error: {e}")
        return pd.DataFrame()

# ---------- 2. Strava ----------
def fetch_strava(token):
    if not token: return []
    headers = {'Authorization': f'Bearer {token}'}
    r = requests.get('https://www.strava.com/api/v3/athlete/activities',
                     headers=headers, params={'per_page': 30})
    return r.json() if r.status_code == 200 else []

# ---------- 3. Calorie / HR ----------
def calc_calories(met, weight, duration_min):
    return round(met * weight * (duration_min / 60))

def calc_hr(duration_min, age):
    max_hr = 220 - age
    avg_hr = round(0.7 * max_hr)
    return avg_hr, avg_hr * duration_min

# ---------- 4. UI ----------
st.set_page_config(page_title="Fitness Pro", layout="wide")

# ---- Custom CSS (colorful) ----
st.markdown("""
<style>
    .main {background: linear-gradient(135deg, #e0f7fa, #fff3e0);}
    .stButton>button {background:#ff6f61; color:white; border-radius:12px;}
    .stTextInput>div>input {border-radius:8px;}
    .stSelectbox>div>div {border-radius:8px;}
    h1, h2, h3 {color:#d32f2f;}
    .metric-card {background:#fff; padding:15px; border-radius:12px; box-shadow:0 4px 8px rgba(0,0,0,0.1);}
</style>
""", unsafe_allow_html=True)

st.title("Fitness Pro – Your Colorful Tracker")

# ---- Sidebar (persistent) ----
with st.sidebar:
    st.header("User Settings")
    weight = st.number_input("Weight (kg)", 40, 150, config["weight"])
    age    = st.number_input("Age", 18, 100, config["age"])
    token  = st.text_input("Strava Token", value=config["strava_token"], type="password")

    if weight != config["weight"] or age != config["age"] or token != config["strava_token"]:
        config.update({"weight": weight, "age": age, "strava_token": token})
        save_json(CONFIG_FILE, config)

# ---- 1. Apple Health ----
st.header("1. Apple Health Import")
health_file = st.file_uploader("Upload **export.xml**", type="xml")
health_df = pd.DataFrame()
if health_file:
    health_df = parse_apple_health_xml(health_file)
    st.session_state.health_df = health_df
    st.success("Loaded!")
elif "health_df" in st.session_state:
    health_df = st.session_state.health_df
if not health_df.empty:
    st.dataframe(health_df.head())

# ---- 2. Strava ----
st.header("2. Strava Sync")
if st.button("Pull Activities"):
    acts = fetch_strava(token)
    if acts:
        df = pd.json_normalize(acts)
        st.session_state.strava_df = df
        st.success(f"{len(acts)} activities")
    else:
        st.error("Check token")
if "strava_df" in st.session_state:
    st.dataframe(st.session_state.strava_df[['name','distance','moving_time','type']].head())

# ---- 3. Workout Entry (colorful) ----
st.header("3. Log Workout")
activity = st.selectbox("Activity", list(MET.keys()))
col1, col2 = st.columns(2)

if activity in ["Outdoor Walk", "Indoor Run"]:
    dist = col1.number_input("Distance (km)", 0.0, value=5.0)
    steps = col2.number_input("Steps", 0, value=10000)
    dur = st.number_input("Duration (min)", 0, value=30)
else:  # Cycling, Swim, Other
    dist = col1.number_input("Distance (km)", 0.0, value=10.0)
    speed = col2.number_input("Avg Speed (km/h)", 0.0, value=20.0)
    dur = round(dist / speed * 60, 1) if speed else 0
    st.info(f"Estimated duration: **{dur} min**")

if st.button("Log Workout"):
    met = MET[activity]
    cal = calc_calories(met, weight, dur)
    hr, beats = calc_hr(dur, age)
    entry = {
        "activity": activity,
        "distance_km": dist,
        "duration_min": dur,
        "calories": cal,
        "avg_hr": hr,
        "total_beats": beats,
        "timestamp": datetime.datetime.now().isoformat()
    }
    workouts[entry["timestamp"]] = entry
    save_json(WORKOUTS_FILE, workouts)
    st.success("Saved!")

# ---- 4. History (with delete) ----
if workouts:
    st.subheader("Workout History")
    hist = pd.DataFrame.from_dict(workouts, orient='index')
    hist = hist.sort_index(ascending=False)
    for idx, row in hist.iterrows():
        with st.expander(f"{row['activity']} – {row['timestamp'][:16]}"):
            st.write(f"**Distance:** {row['distance_km']} km | **Duration:** {row['duration_min']} min")
            st.write(f"**Calories:** {row['calories']} kcal | **Avg HR:** {row['avg_hr']} bpm")
            if st.button("Delete", key=idx):
                del workouts[idx]
                save_json(WORKOUTS_FILE, workouts)
                st.experimental_rerun()

# ---- 5. Live Dashboard ----
st.header("Live Summary (refreshes every 30s)")
placeholder = st.empty()
while True:
    with placeholder.container():
        cols = st.columns(3)
        with cols[0]:
            st.markdown("<div class='metric-card'>", unsafe_allow_html=True)
            st.metric("Total Workouts", len(workouts))
            st.markdown("</div>", unsafe_allow_html=True)
        with cols[1]:
            st.markdown("<div class='metric-card'>", unsafe_allow_html=True)
            total_cal = sum(w['calories'] for w in workouts.values())
            st.metric("Calories Burned", f"{total_cal:,}")
            st.markdown("</div>", unsafe_allow_html=True)
        with cols[2]:
            st.markdown("<div class='metric-card'>", unsafe_allow_html=True)
            total_dist = sum(w['distance_km'] for w in workouts.values())
            st.metric("Total Distance (km)", f"{total_dist:,.1f}")
            st.markdown("</div>", unsafe_allow_html=True)

        if not health_df.empty:
            steps = health_df[health_df['type']=='StepCount']['value'].astype(float).sum()
            st.metric("Apple Steps", f"{steps:,.0f}")

        # Demo chart
        fig, ax = plt.subplots()
        dates = [datetime.datetime.now().strftime("%a")] * 4
        values = [10, 20, 15, 25]
        ax.bar(dates, values, color="#ff6f61")
        ax.set_title("Weekly Mileage")
        st.pyplot(fig)

    time.sleep(30)