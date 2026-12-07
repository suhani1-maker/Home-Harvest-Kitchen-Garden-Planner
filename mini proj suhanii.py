import os
import sqlite3
import tkinter as tk
from tkinter import ttk, messagebox, colorchooser
from datetime import date, datetime, timedelta

DB_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "home_harvest.db")
CELL = 50 
DEFAULT_PLANTS = [
    ("Tomato", "#e74c3c", 75, "Summer", "Full sun", "Regular", 45),
    ("Chilli", "#c0392b", 80, "Summer", "Full sun", "Moderate", 40),
    ("Brinjal", "#8e44ad", 85, "Summer", "Full sun", "Regular", 50),
    ("Okra", "#27ae60", 55, "Summer/Rainy", "Full sun", "Regular", 30),
    ("Cucumber", "#2ecc71", 60, "Summer", "Full sun", "High", 60),
    ("Spinach", "#1e8449", 40, "Winter", "Partial shade", "Regular", 15),
    ("Carrot", "#e67e22", 75, "Winter", "Full sun", "Moderate", 8),
    ("Radish", "#ec7063", 28, "Winter", "Full sun", "Regular", 5),
    ("Cabbage", "#a9dfbf", 90, "Winter", "Full sun", "Regular", 45),
    ("Cauliflower", "#f7dc6f", 95, "Winter", "Full sun", "Regular", 45),
    ("Potato", "#d2b48c", 100, "Winter", "Full sun", "Moderate", 30),
    ("Onion", "#d98880", 120, "Winter", "Full sun", "Moderate", 10),
    ("Coriander", "#58d68d", 40, "All year", "Partial shade", "Regular", 10),
    ("Mint", "#17a589", 60, "All year", "Partial shade", "High", 30),
    ("Basil", "#52be80", 50, "Summer", "Full sun", "Regular", 20),
    ("Pumpkin", "#f39c12", 110, "Rainy", "Full sun", "Regular", 100),
]
class Database:
    """All SQLite work lives here. The GUI never writes SQL itself."""

    def __init__(self, path=DB_FILE):
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._create_tables()
        self._seed_plants()

    def _create_tables(self):
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS plants (
                name   TEXT PRIMARY KEY,
                color  TEXT NOT NULL,
                days   INTEGER NOT NULL,
                season TEXT,
                sun    TEXT,
                water  TEXT,
                space  INTEGER
            );
            CREATE TABLE IF NOT EXISTS settings (
                key   TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS bed_cells (
                row   INTEGER,
                col   INTEGER,
                plant TEXT NOT NULL REFERENCES plants(name),
                PRIMARY KEY (row, col)
            );
            CREATE TABLE IF NOT EXISTS schedule (
                id       INTEGER PRIMARY KEY AUTOINCREMENT,
                plant    TEXT NOT NULL REFERENCES plants(name),
                sow_date TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS harvests (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                plant        TEXT NOT NULL REFERENCES plants(name),
                qty          REAL NOT NULL,
                harvest_date TEXT NOT NULL,
                note         TEXT
            );
        """)
        self.conn.commit()

    def _seed_plants(self):
        if self.conn.execute("SELECT COUNT(*) FROM plants").fetchone()[0] == 0:
            self.conn.executemany(
                "INSERT INTO plants VALUES (?,?,?,?,?,?,?)", DEFAULT_PLANTS)
            self.conn.commit()
    def get_plants(self):
        rows = self.conn.execute("SELECT * FROM plants ORDER BY name").fetchall()
        return {r["name"]: dict(r) for r in rows}

    def add_plant(self, name, color, days, season, sun, water, space):
        self.conn.execute("INSERT INTO plants VALUES (?,?,?,?,?,?,?)",
                          (name, color, days, season, sun, water, space))
        self.conn.commit()
    def get_size(self):
        def read(key, default):
            r = self.conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
            return int(r["value"]) if r else default
        return read("rows", 8), read("cols", 10)

    def set_size(self, rows, cols):
        for key, val in (("rows", rows), ("cols", cols)):
            self.conn.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (key, str(val)))
        # remove cells that fall outside the new bed size
        self.conn.execute("DELETE FROM bed_cells WHERE row >= ? OR col >= ?", (rows, cols))
        self.conn.commit()

    def get_cells(self):
        return {(r["row"], r["col"]): r["plant"]
                for r in self.conn.execute("SELECT * FROM bed_cells")}

    def set_cell(self, row, col, plant):
        self.conn.execute("INSERT OR REPLACE INTO bed_cells VALUES (?,?,?)", (row, col, plant))
        self.conn.commit()

    def clear_cell(self, row, col):
        self.conn.execute("DELETE FROM bed_cells WHERE row=? AND col=?", (row, col))
        self.conn.commit()

    def clear_cells(self):
        self.conn.execute("DELETE FROM bed_cells")
        self.conn.commit()

    # ---- schedule
    def add_schedule(self, plant, sow_date):
        self.conn.execute("INSERT INTO schedule (plant, sow_date) VALUES (?,?)", (plant, sow_date))
        self.conn.commit()

    def get_schedule(self):
        return self.conn.execute(
            "SELECT * FROM schedule ORDER BY sow_date, id").fetchall()

    def delete_schedule(self, row_id):
        self.conn.execute("DELETE FROM schedule WHERE id=?", (row_id,))
        self.conn.commit()

    # ---- harvests
    def add_harvest(self, plant, qty, harvest_date, note):
        self.conn.execute(
            "INSERT INTO harvests (plant, qty, harvest_date, note) VALUES (?,?,?,?)",
            (plant, qty, harvest_date, note))
        self.conn.commit()

    def get_harvests(self):
        return self.conn.execute(
            "SELECT * FROM harvests ORDER BY harvest_date DESC, id DESC").fetchall()

    def delete_harvest(self, row_id):
        self.conn.execute("DELETE FROM harvests WHERE id=?", (row_id,))
        self.conn.commit()

    def harvest_total(self):
        return self.conn.execute("SELECT COALESCE(SUM(qty),0) FROM harvests").fetchone()[0]

    def harvest_by_plant(self):
        return self.conn.execute(
            "SELECT plant, SUM(qty) AS total FROM harvests GROUP BY plant ORDER BY total DESC"
        ).fetchall()

    # ---- reset
    def reset_garden(self):
        """Clear bed, schedule and harvest log (keeps the plant guide)."""
        for table in ("bed_cells", "schedule", "harvests", "settings"):
            self.conn.execute(f"DELETE FROM {table}")
        self.conn.commit()

    def close(self):
        self.conn.close()
class GardenPlanner(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Home Harvest - Kitchen Garden Planner (SQLite)")
        self.geometry("1000x660")
        self.minsize(920, 620)
        self.configure(bg="#f3f8ee")

        self.db = Database()
        self.plants = self.db.get_plants()
        self.rows, self.cols = self.db.get_size()
        self.cells = self.db.get_cells()      # {(row, col): plant_name}
        self.plant_boxes = []                 # comboboxes to refresh when a plant is added
        self.new_color = "#4caf50"

        self._style()
        self._menu()
        self._header()

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.tab_layout = ttk.Frame(nb)
        self.tab_schedule = ttk.Frame(nb)
        self.tab_guide = ttk.Frame(nb)
        self.tab_harvest = ttk.Frame(nb)
        nb.add(self.tab_layout, text="  Garden Layout  ")
        nb.add(self.tab_schedule, text="  Planting Schedule  ")
        nb.add(self.tab_guide, text="  Plant Guide  ")
        nb.add(self.tab_harvest, text="  Harvest Log  ")

        self._build_layout()
        self._build_schedule()
        self._build_guide()
        self._build_harvest()

        self.status = tk.Label(self, text=f"Database: {DB_FILE}   |   all changes save automatically",
                               anchor="w", bg="#e8f5e9", fg="#2e7d32", font=("Segoe UI", 9))
        self.status.pack(fill="x", side="bottom")
        self.protocol("WM_DELETE_WINDOW", self.on_close)
    def _style(self):
        s = ttk.Style(self)
        try:
            s.theme_use("clam")
        except tk.TclError:
            pass
        s.configure("TNotebook.Tab", padding=(10, 6), font=("Segoe UI", 10, "bold"))
        s.configure("Treeview", rowheight=26, font=("Segoe UI", 10))
        s.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"))
        s.configure("Green.TButton", background="#2e7d32", foreground="white",
                    font=("Segoe UI", 10, "bold"), padding=6)
        s.map("Green.TButton", background=[("active", "#1b5e20")])

    def _header(self):
        f = tk.Frame(self, bg="#2e7d32")
        f.pack(fill="x", padx=10, pady=10)
        tk.Label(f, text="\U0001F331 Home Harvest", bg="#2e7d32", fg="white",
                 font=("Georgia", 22, "bold")).pack(side="left", padx=14, pady=8)
        tk.Label(f, text="Kitchen Garden Planner", bg="#2e7d32", fg="#c8e6c9",
                 font=("Georgia", 13, "italic")).pack(side="left", pady=8)

    def _menu(self):
        m = tk.Menu(self)
        fm = tk.Menu(m, tearoff=0)
        fm.add_command(label="New garden (clear data)", command=self.new_garden)
        fm.add_separator()
        fm.add_command(label="Exit", command=self.on_close)
        m.add_cascade(label="File", menu=fm)
        self.config(menu=m)

    def plant_combo(self, parent, var, width=14):
        cb = ttk.Combobox(parent, textvariable=var, values=sorted(self.plants),
                          state="readonly", width=width)
        self.plant_boxes.append(cb)
        return cb
    def _build_layout(self):
        left = ttk.Frame(self.tab_layout)
        left.pack(side="left", fill="y", padx=10, pady=10)

        ttk.Label(left, text="Bed size (squares)", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        size = ttk.Frame(left)
        size.pack(anchor="w", pady=4)
        self.rows_var = tk.IntVar(value=self.rows)
        self.cols_var = tk.IntVar(value=self.cols)
        ttk.Label(size, text="Rows").grid(row=0, column=0)
        ttk.Spinbox(size, from_=2, to=14, width=4, textvariable=self.rows_var).grid(row=0, column=1, padx=4)
        ttk.Label(size, text="Cols").grid(row=0, column=2)
        ttk.Spinbox(size, from_=2, to=16, width=4, textvariable=self.cols_var).grid(row=0, column=3, padx=4)
        ttk.Button(size, text="Apply", command=self.resize_grid).grid(row=0, column=4, padx=4)

        ttk.Label(left, text="Brush plant", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(12, 0))
        self.brush = tk.StringVar(value=sorted(self.plants)[0])
        self.plant_combo(left, self.brush, 20).pack(anchor="w", pady=4)

        tip = ("Left-click / drag: plant\nRight-click: clear square\n"
               "Each square is about 0.5 m x 0.5 m")
        ttk.Label(left, text=tip, foreground="#555").pack(anchor="w", pady=8)
        ttk.Button(left, text="Clear whole bed", command=self.clear_grid).pack(anchor="w", pady=4)

        ttk.Label(left, text="Plant count", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(14, 2))
        self.count_box = tk.Text(left, width=24, height=14, state="disabled",
                                 bg="#f3f8ee", relief="flat", font=("Segoe UI", 10))
        self.count_box.pack(anchor="w")

        right = ttk.Frame(self.tab_layout)
        right.pack(side="left", fill="both", expand=True, padx=10, pady=10)
        self.canvas = tk.Canvas(right, bg="#8d6e63", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Button-1>", self.paint)
        self.canvas.bind("<B1-Motion>", self.paint)
        self.canvas.bind("<Button-3>", self.erase)
        self.canvas.bind("<B3-Motion>", self.erase)
        self.draw_grid()

    def draw_grid(self):
        self.canvas.delete("all")
        for r in range(self.rows):
            for c in range(self.cols):
                x, y = c * CELL + 6, r * CELL + 6
                plant = self.cells.get((r, c))
                fill = self.plants[plant]["color"] if plant else "#a1887f"
                self.canvas.create_rectangle(x, y, x + CELL, y + CELL, fill=fill, outline="#5d4037")
                if plant:
                    self.canvas.create_text(x + CELL / 2, y + CELL / 2, text=plant[:4],
                                            font=("Segoe UI", 9, "bold"), fill="white")
        self.update_counts()

    def cell_at(self, event):
        c, r = (event.x - 6) // CELL, (event.y - 6) // CELL
        if event.x >= 6 and event.y >= 6 and 0 <= r < self.rows and 0 <= c < self.cols:
            return r, c
        return None

    def paint(self, event):
        pos = self.cell_at(event)
        if pos and self.cells.get(pos) != self.brush.get():
            self.cells[pos] = self.brush.get()
            self.db.set_cell(pos[0], pos[1], self.brush.get())
            self.draw_grid()

    def erase(self, event):
        pos = self.cell_at(event)
        if pos and pos in self.cells:
            del self.cells[pos]
            self.db.clear_cell(*pos)
            self.draw_grid()

    def resize_grid(self):
        try:
            nr, nc = int(self.rows_var.get()), int(self.cols_var.get())
        except (tk.TclError, ValueError):
            messagebox.showerror("Invalid size", "Rows and columns must be numbers.")
            return
        self.rows, self.cols = nr, nc
        self.db.set_size(nr, nc)
        self.cells = self.db.get_cells()
        self.draw_grid()

    def clear_grid(self):
        if messagebox.askyesno("Clear bed", "Remove all plants from the bed?"):
            self.db.clear_cells()
            self.cells = {}
            self.draw_grid()

    def update_counts(self):
        counts = {}
        for p in self.cells.values():
            counts[p] = counts.get(p, 0) + 1
        self.count_box.config(state="normal")
        self.count_box.delete("1.0", "end")
        if counts:
            for p, n in sorted(counts.items()):
                self.count_box.insert("end", f"{p}: {n} square(s)\n")
            self.count_box.insert("end", f"\nTotal: {sum(counts.values())} / {self.rows * self.cols}")
        else:
            self.count_box.insert("end", "Bed is empty.")
        self.count_box.config(state="disabled")
    def _build_schedule(self):
        top = ttk.Frame(self.tab_schedule)
        top.pack(fill="x", padx=10, pady=10)
        self.s_plant = tk.StringVar(value=sorted(self.plants)[0])
        self.s_date = tk.StringVar(value=date.today().isoformat())
        ttk.Label(top, text="Plant").pack(side="left")
        self.plant_combo(top, self.s_plant).pack(side="left", padx=6)
        ttk.Label(top, text="Sow date (YYYY-MM-DD)").pack(side="left", padx=(10, 0))
        ttk.Entry(top, textvariable=self.s_date, width=12).pack(side="left", padx=6)
        ttk.Button(top, text="Add to schedule", style="Green.TButton",
                   command=self.add_schedule).pack(side="left", padx=10)
        ttk.Button(top, text="Delete selected", command=self.del_schedule).pack(side="left")

        cols = ("plant", "sow", "harvest", "left", "status")
        self.sched = ttk.Treeview(self.tab_schedule, columns=cols, show="headings")
        for c, t, w in zip(cols, ("Plant", "Sow date", "Expected harvest", "Days left", "Status"),
                           (140, 120, 140, 100, 160)):
            self.sched.heading(c, text=t)
            self.sched.column(c, width=w, anchor="center")
        self.sched.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.sched.tag_configure("ready", background="#c8e6c9")
        self.sched.tag_configure("growing", background="#fff9c4")
        self.sched.tag_configure("future", background="#e3f2fd")
        self.refresh_schedule()

    def add_schedule(self):
        try:
            sow = datetime.strptime(self.s_date.get().strip(), "%Y-%m-%d").date()
        except ValueError:
            messagebox.showerror("Invalid date", "Please enter the date as YYYY-MM-DD.")
            return
        self.db.add_schedule(self.s_plant.get(), sow.isoformat())
        self.refresh_schedule()

    def del_schedule(self):
        for iid in self.sched.selection():
            self.db.delete_schedule(int(iid))
        self.refresh_schedule()

    def refresh_schedule(self):
        self.sched.delete(*self.sched.get_children())
        today = date.today()
        for row in self.db.get_schedule():
            sow = date.fromisoformat(row["sow_date"])
            harvest = sow + timedelta(days=self.plants[row["plant"]]["days"])
            left = (harvest - today).days
            if sow > today:
                status, tag = "Not sown yet", "future"
            elif left <= 0:
                status, tag = "Ready to harvest!", "ready"
            else:
                status, tag = "Growing", "growing"
            self.sched.insert("", "end", iid=str(row["id"]), tags=(tag,),
                              values=(row["plant"], row["sow_date"], harvest.isoformat(),
                                      max(left, 0), status))
    def _build_guide(self):
        cols = ("plant", "season", "days", "sun", "water", "space")
        self.guide = ttk.Treeview(self.tab_guide, columns=cols, show="headings", height=12)
        for c, t, w in zip(cols, ("Plant", "Best season", "Days to harvest", "Sunlight",
                                  "Watering", "Spacing (cm)"), (130, 120, 120, 120, 100, 100)):
            self.guide.heading(c, text=t)
            self.guide.column(c, width=w, anchor="center")
        self.guide.pack(fill="both", expand=True, padx=10, pady=(10, 5))

        form = ttk.LabelFrame(self.tab_guide, text="Add your own plant to the database")
        form.pack(fill="x", padx=10, pady=(0, 10))
        self.g_vars = {k: tk.StringVar() for k in ("name", "season", "days", "sun", "water", "space")}
        self.g_vars["sun"].set("Full sun")
        self.g_vars["water"].set("Regular")
        fields = [("Name", "name", 12), ("Season", "season", 12), ("Days", "days", 6),
                  ("Spacing cm", "space", 6)]
        for i, (lbl, key, w) in enumerate(fields):
            ttk.Label(form, text=lbl).grid(row=0, column=i * 2, padx=(8, 2), pady=8)
            ttk.Entry(form, textvariable=self.g_vars[key], width=w).grid(row=0, column=i * 2 + 1)
        ttk.Combobox(form, textvariable=self.g_vars["sun"], width=12, state="readonly",
                     values=["Full sun", "Partial shade", "Shade"]).grid(row=0, column=8, padx=6)
        ttk.Combobox(form, textvariable=self.g_vars["water"], width=9, state="readonly",
                     values=["Low", "Moderate", "Regular", "High"]).grid(row=0, column=9, padx=6)
        self.color_btn = tk.Button(form, text="Colour", bg=self.new_color, fg="white",
                                   command=self.pick_color, width=7)
        self.color_btn.grid(row=0, column=10, padx=6)
        ttk.Button(form, text="Add plant", style="Green.TButton",
                   command=self.add_plant).grid(row=0, column=11, padx=8)
        self.refresh_guide()

    def pick_color(self):
        c = colorchooser.askcolor(color=self.new_color, title="Choose plant colour")[1]
        if c:
            self.new_color = c
            self.color_btn.config(bg=c)

    def add_plant(self):
        v = {k: x.get().strip() for k, x in self.g_vars.items()}
        try:
            days, space = int(v["days"]), int(v["space"])
            if not v["name"] or days <= 0 or space <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Invalid input",
                                 "Enter a name, and positive numbers for days and spacing.")
            return
        try:
            self.db.add_plant(v["name"].title(), self.new_color, days,
                              v["season"] or "All year", v["sun"], v["water"], space)
        except sqlite3.IntegrityError:
            messagebox.showerror("Duplicate", f"'{v['name']}' is already in the database.")
            return
        self.plants = self.db.get_plants()
        for cb in self.plant_boxes:
            cb["values"] = sorted(self.plants)
        self.refresh_guide()
        for k in ("name", "season", "days", "space"):
            self.g_vars[k].set("")

    def refresh_guide(self):
        self.guide.delete(*self.guide.get_children())
        for name, p in sorted(self.plants.items()):
            self.guide.insert("", "end", values=(name, p["season"], p["days"],
                                                 p["sun"], p["water"], p["space"]))
    def _build_harvest(self):
        top = ttk.Frame(self.tab_harvest)
        top.pack(fill="x", padx=10, pady=10)
        self.h_plant = tk.StringVar(value=sorted(self.plants)[0])
        self.h_qty = tk.StringVar()
        self.h_date = tk.StringVar(value=date.today().isoformat())
        self.h_note = tk.StringVar()
        ttk.Label(top, text="Plant").pack(side="left")
        self.plant_combo(top, self.h_plant, 12).pack(side="left", padx=4)
        ttk.Label(top, text="Qty (kg)").pack(side="left", padx=(8, 0))
        ttk.Entry(top, textvariable=self.h_qty, width=7).pack(side="left", padx=4)
        ttk.Label(top, text="Date").pack(side="left", padx=(8, 0))
        ttk.Entry(top, textvariable=self.h_date, width=11).pack(side="left", padx=4)
        ttk.Label(top, text="Note").pack(side="left", padx=(8, 0))
        ttk.Entry(top, textvariable=self.h_note, width=20).pack(side="left", padx=4)
        ttk.Button(top, text="Log harvest", style="Green.TButton",
                   command=self.add_harvest).pack(side="left", padx=8)
        ttk.Button(top, text="Delete selected", command=self.del_harvest).pack(side="left")

        cols = ("date", "plant", "qty", "note")
        self.hlog = ttk.Treeview(self.tab_harvest, columns=cols, show="headings")
        for c, t, w in zip(cols, ("Date", "Plant", "Quantity (kg)", "Note"), (120, 140, 120, 300)):
            self.hlog.heading(c, text=t)
            self.hlog.column(c, width=w, anchor="center")
        self.hlog.pack(fill="both", expand=True, padx=10)

        self.total_lbl = ttk.Label(self.tab_harvest, text="", font=("Segoe UI", 11, "bold"))
        self.total_lbl.pack(anchor="e", padx=14, pady=(8, 0))
        self.best_lbl = ttk.Label(self.tab_harvest, text="", foreground="#555")
        self.best_lbl.pack(anchor="e", padx=14, pady=(0, 8))
        self.refresh_harvest()

    def add_harvest(self):
        try:
            qty = float(self.h_qty.get())
            d = datetime.strptime(self.h_date.get().strip(), "%Y-%m-%d").date()
            if qty <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Invalid input",
                                 "Quantity must be a positive number and date must be YYYY-MM-DD.")
            return
        self.db.add_harvest(self.h_plant.get(), qty, d.isoformat(), self.h_note.get().strip())
        self.h_qty.set("")
        self.h_note.set("")
        self.refresh_harvest()

    def del_harvest(self):
        for iid in self.hlog.selection():
            self.db.delete_harvest(int(iid))
        self.refresh_harvest()

    def refresh_harvest(self):
        self.hlog.delete(*self.hlog.get_children())
        for h in self.db.get_harvests():
            self.hlog.insert("", "end", iid=str(h["id"]),
                             values=(h["harvest_date"], h["plant"], f"{h['qty']:.2f}", h["note"] or ""))
        self.total_lbl.config(text=f"Total harvested: {self.db.harvest_total():.2f} kg")
        best = self.db.harvest_by_plant()
        self.best_lbl.config(text=("Top crop: " + f"{best[0]['plant']} ({best[0]['total']:.2f} kg)")
                             if best else "No harvests logged yet.")
    def new_garden(self):
        if messagebox.askyesno("New garden",
                               "Delete the bed layout, schedule and harvest log?\n"
                               "(The plant guide is kept.)"):
            self.db.reset_garden()
            self.rows, self.cols = self.db.get_size()
            self.rows_var.set(self.rows)
            self.cols_var.set(self.cols)
            self.cells = {}
            self.draw_grid()
            self.refresh_schedule()
            self.refresh_harvest()

    def on_close(self):
        self.db.close()
        self.destroy()


if __name__ == "__main__":
    GardenPlanner().mainloop()