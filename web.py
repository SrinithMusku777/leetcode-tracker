import datetime, time, requests
import pandas as pd
import streamlit as st
from sqlalchemy import create_engine, text

st.set_page_config(page_title="LeetCode Tracker", page_icon="📊")
st.markdown("""<style>
.hero {background: linear-gradient(135deg,#1e3a8a,#2563eb); color: white;
  padding: 24px; border-radius: 16px; text-align: center; margin-bottom: 20px;}
.hero h1 {color: white; margin: 0; padding: 0; font-size: 1.8rem;}
.stButton button, .stFormSubmitButton button, .stDownloadButton button {
  background: #2563eb; color: white; border-radius: 10px; width: 100%;}
</style>
<div class="hero"><h1>📊 LeetCode Progress Tracker</h1>
<p>Track your DSA practice, one day at a time</p></div>""",
    unsafe_allow_html=True)

engine = create_engine(st.secrets["DB_URL"], pool_pre_ping=True)
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
QUERY = """query ($u: String!) { matchedUser(username: $u) {
  submitStatsGlobal { acSubmissionNum { difficulty count } } } }"""

def read(sql, **p):
    with engine.connect() as con:
        df = pd.read_sql(text(sql), con, params=p)
    if "easy" in df:
        df["total"] = df.easy + df.medium + df.hard
        df["new_solved"] = df.groupby("roll_no").total.diff()
    return df

def save(roll, name, user):
    try:
        r = requests.post("https://leetcode.com/graphql", timeout=10,
            json={"query": QUERY, "variables": {"u": user}})
        stats = r.json()["data"]["matchedUser"]["submitStatsGlobal"]["acSubmissionNum"]
        c = {x["difficulty"]: x["count"] for x in stats}
    except Exception:
        return False
    with engine.begin() as con:
        con.execute(text("""insert into progress
            values (:d, :r, :n, :u, :e, :m, :h)
            on conflict (date, roll_no) do update
            set easy=:e, medium=:m, hard=:h"""),
            dict(d=datetime.datetime.now(IST).date(), r=roll, n=name, u=user,
                 e=c["Easy"], m=c["Medium"], h=c["Hard"]))
    return True

page = st.radio("Menu", ["Register", "My Progress", "Teacher"], horizontal=True)

if page == "Register":
    with st.form("register"):
        roll = st.text_input("Roll number").strip().upper()
        name = st.text_input("Name").strip()
        user = st.text_input("LeetCode username").strip()
        agree = st.checkbox("I agree to have my LeetCode progress tracked")
        submit = st.form_submit_button("Submit")
    if submit:
        if not (roll and name and user and agree):
            st.error("Fill in all fields and tick the box.")
        elif len(read("select * from progress where roll_no=:r", r=roll)):
            st.error("This roll number is already registered.")
        elif save(roll, name, user):
            st.success("Registered successfully.")
        else:
            st.error("Couldn't fetch this username. Please check it.")

elif page == "My Progress":
    roll = st.text_input("Roll number").strip().upper()
    user = st.text_input("LeetCode username").strip()
    if st.button("Show"):
        sql = "select * from progress where roll_no=:r and username=:u order by date"
        df = read(sql, r=roll, u=user)
        if df.empty:
            st.error("No match. Check your details or register first.")
        else:
            if not save(roll, df.name.iloc[-1], user):
                st.warning("Live fetch failed. Showing saved data.")
            df = read(sql, r=roll, u=user)
            now = datetime.datetime.now(IST)
            st.write("Checked on", now.strftime("%d-%m-%Y %I:%M %p"))
            st.dataframe(df, hide_index=True)
            st.line_chart(df, x="date", y="total")

else:
    if st.text_input("Password", type="password") == st.secrets["PASSWORD"]:
        df = read("select * from progress order by roll_no, date")
        latest = df.drop_duplicates("roll_no", keep="last")
        st.subheader(f"Latest counts ({len(latest)} students)")
        st.dataframe(latest, hide_index=True)
        st.subheader("History by date")
        st.dataframe(df, hide_index=True)
        st.download_button("Download CSV", df.to_csv(index=False), "report.csv")
