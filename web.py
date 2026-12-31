import datetime as dt, secrets, requests
import numpy as np
import pandas as pd
import streamlit as st
from sqlalchemy import create_engine, text

st.set_page_config(page_title="LeetCode Tracker", page_icon="📊")
st.markdown("""<style>
.hero {background:linear-gradient(135deg,#1e3a8a,#2563eb); color:white;
 padding:24px; border-radius:16px; text-align:center; margin-bottom:16px}
.hero h1 {color:white; font-size:1.7rem; padding:0}
</style><div class="hero"><h1>📊 LeetCode Progress Tracker</h1>
Practise, improve, repeat</div>""", unsafe_allow_html=True)

engine = create_engine(st.secrets["DB_URL"], pool_pre_ping=True)
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
TOPICS = ["array", "string", "hash-table", "two-pointers", "binary-search",
          "stack", "linked-list", "tree", "graph", "dynamic-programming"]

def today():
    return dt.datetime.now(IST).date()

def read(sql, **p):
    with engine.connect() as con:
        return pd.read_sql(text(sql), con, params=p)

def run(sql, **p):
    with engine.begin() as con:
        con.execute(text(sql), p)

def fetch(user, fields):
    q = "query($u:String!){matchedUser(username:$u){%s}}" % fields
    r = requests.post("https://leetcode.com/graphql", timeout=10,
                      json={"query": q, "variables": {"u": user}})
    return r.json()["data"]["matchedUser"]

def save(roll, name, user):
    try:
        data = fetch(user, "submitStatsGlobal{acSubmissionNum{difficulty count}}")
        c = {x["difficulty"]: x["count"]
             for x in data["submitStatsGlobal"]["acSubmissionNum"]}
    except Exception:
        return False
    run("""insert into progress values (:d,:r,:n,:u,:e,:m,:h)
        on conflict (date, roll_no) do update set easy=:e, medium=:m, hard=:h""",
        d=today(), r=roll, n=name, u=user,
        e=c["Easy"], m=c["Medium"], h=c["Hard"])
    return True

def summary():
    df = read("select * from progress order by roll_no, date")
    df["total"] = df.easy + df.medium + df.hard
    rows = []
    for roll, g in df.groupby("roll_no"):
        last = g.iloc[-1]
        old = g[g.date <= today() - dt.timedelta(days=7)]
        base = old.iloc[-1] if len(old) else g.iloc[0]
        rows.append(dict(roll_no=roll, name=last["name"], easy=last.easy,
            medium=last.medium, hard=last.hard, total=last.total,
            week=last.total - base.total))
    return df, pd.DataFrame(rows)

def streak(g):
    gain = g.total.diff()
    active = {d for d, x in zip(g.date, gain) if x > 0}
    day = today() if today() in active else today() - dt.timedelta(days=1)
    n = 0
    while day in active:
        n, day = n + 1, day - dt.timedelta(days=1)
    return n

def groups(s):
    X = s[["easy", "medium", "hard", "week"]].to_numpy(float)
    X = (X - X.mean(0)) / np.where(X.std(0) == 0, 1, X.std(0))
    centres = X[X.sum(1).argsort()[[0, len(X) // 2, -1]]]
    for _ in range(100):
        lab = ((X[:, None] - centres) ** 2).sum(2).argmin(1)
        centres = np.array([X[lab == i].mean(0) if (lab == i).any()
                            else centres[i] for i in range(3)])
    order = np.argsort(centres.sum(1))
    names = dict(zip(order, ["Needs support", "Progressing", "Doing well"]))
    return [names[i] for i in lab]

page = st.radio("Menu", ["My Progress", "Leaderboard", "Teacher"], horizontal=True)

if page == "My Progress":
    if "roll" not in st.session_state:
        with st.form("login"):
            roll = st.text_input("Roll number").strip().upper()
            code = st.text_input("Login code", type="password").strip()
            ok = st.form_submit_button("Log in")
        if ok:
            if len(read("select * from students where roll_no=:r and code=:c",
                        r=roll, c=code)):
                st.session_state.roll = roll
                st.rerun()
            st.error("Wrong roll number or code.")
        st.stop()
    roll = st.session_state.roll
    if st.button("Log out"):
        st.session_state.clear()
        st.rerun()
    sql = "select * from progress where roll_no=:r order by date"
    g = read(sql, r=roll)
    if g.empty:
        name = st.text_input("Name").strip()
        user = st.text_input("LeetCode username").strip()
        if st.button("Register (I agree to be tracked)") and name and user:
            if save(roll, name, user):
                st.rerun()
            st.error("Couldn't fetch that username.")
        st.stop()
    name, user = g.name.iloc[-1], g.username.iloc[-1]
    if not save(roll, name, user):
        st.warning("Live fetch failed. Showing saved data.")
    g = read(sql, r=roll)
    g["total"] = g.easy + g.medium + g.hard
    old = g[g.date <= today() - dt.timedelta(days=7)]
    week = int(g.total.iloc[-1] - (old.total.iloc[-1] if len(old) else g.total.iloc[0]))
    a, b, c = st.columns(3)
    a.metric("Total solved", int(g.total.iloc[-1]))
    b.metric("Last 7 days", week)
    c.metric("Streak (days)", streak(g))
    goal = st.slider("Weekly goal", 3, 30, 10)
    st.progress(min(max(week / goal, 0.0), 1.0), f"{week} of {goal}")
    st.line_chart(g, x="date", y="total")
    st.subheader("Topics to practise")
    try:
        d = fetch(user, """tagProblemCounts{
            fundamental{tagSlug problemsSolved}
            intermediate{tagSlug problemsSolved}
            advanced{tagSlug problemsSolved}}""")["tagProblemCounts"]
        solved = {x["tagSlug"]: x["problemsSolved"] for lv in d.values() for x in lv}
        topics = pd.DataFrame({"topic": TOPICS,
                               "solved": [solved.get(t, 0) for t in TOPICS]})
        for t in topics.nsmallest(3, "solved").topic:
            st.info(f"Practise [{t}](https://leetcode.com/tag/{t}/)")
        st.bar_chart(topics, x="topic", y="solved")
    except Exception:
        st.warning("Topic data is unavailable right now.")
    shown = bool(read("select show_name from students where roll_no=:r",
                      r=roll).show_name.iloc[0])
    choice = st.checkbox("Show my name on the leaderboard", shown)
    if choice != shown:
        run("update students set show_name=:s where roll_no=:r", s=choice, r=roll)

elif page == "Leaderboard":
    df, s = summary()
    if s.empty:
        st.info("No students yet.")
    else:
        ok = set(read("select roll_no from students where show_name").roll_no)
        s["student"] = [n if r in ok else "Anonymous"
                        for r, n in zip(s.roll_no, s["name"])]
        top = s.sort_values(["week", "total"], ascending=False)
        top.insert(0, "rank", range(1, len(top) + 1))
        st.dataframe(top[["rank", "student", "week", "total"]], hide_index=True)

else:
    if st.text_input("Password", type="password") != st.secrets["PASSWORD"]:
        st.stop()
    rolls = st.text_area("Add roll numbers (one per line)")
    if st.button("Create login codes"):
        for r in rolls.upper().split():
            run("""insert into students (roll_no, code) values (:r,:c)
                on conflict (roll_no) do nothing""", r=r, c=secrets.token_hex(4))
    codes = read("select roll_no, code from students order by roll_no")
    st.download_button("Download login codes", codes.to_csv(index=False), "codes.csv")
    df, s = summary()
    if s.empty:
        st.stop()
    a, b, c = st.columns(3)
    a.metric("Students", len(s))
    b.metric("Average solved", round(s.total.mean(), 1))
    c.metric("Inactive (7 days)", int((s.week <= 0).sum()))
    st.line_chart(df.groupby("date").total.mean())
    if len(s) >= 3:
        s["group"] = groups(s)
    st.dataframe(s, hide_index=True)
    st.download_button("Download report", df.to_csv(index=False), "report.csv")
