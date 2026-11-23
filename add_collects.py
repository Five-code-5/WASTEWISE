import os
import sqlite3

path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wastewise.db")
con = sqlite3.connect(path)
cols = [r[1] for r in con.execute("PRAGMA table_info(schedule)")]
if not cols:
    print("No schedule table found. Check the table name:",
          [r[0] for r in con.execute("select name from sqlite_master where type='table'")])
elif "collects" in cols:
    print("Already added.")
else:
    con.execute("ALTER TABLE schedule ADD COLUMN collects VARCHAR(300)")
    con.commit()
    print("Added 'collects' to schedule.")
con.close()