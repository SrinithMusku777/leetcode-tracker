import os, time, datetime, requests
from sqlalchemy import create_engine, text

engine = create_engine(os.environ["DB_URL"])
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
QUERY = """query ($u: String!) { matchedUser(username: $u) {
  submitStatsGlobal { acSubmissionNum { difficulty count } } } }"""

with engine.connect() as con:
    students = con.execute(text(
        "select distinct on (roll_no) roll_no, name, username "
        "from progress order by roll_no, date desc")).fetchall()

for roll, name, user in students:
    try:
        r = requests.post("https://leetcode.com/graphql", timeout=10,
            json={"query": QUERY, "variables": {"u": user}})
        stats = r.json()["data"]["matchedUser"]["submitStatsGlobal"]["acSubmissionNum"]
        c = {x["difficulty"]: x["count"] for x in stats}
        with engine.begin() as con:
            con.execute(text("""insert into progress
                values (:d, :r, :n, :u, :e, :m, :h)
                on conflict (date, roll_no) do update
                set easy=:e, medium=:m, hard=:h"""),
                dict(d=datetime.datetime.now(IST).date(), r=roll, n=name,
                     u=user, e=c["Easy"], m=c["Medium"], h=c["Hard"]))
    except Exception as e:
        print("Failed:", roll, type(e).__name__)
    time.sleep(3)
