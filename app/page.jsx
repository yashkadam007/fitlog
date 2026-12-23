"use client";
import { useEffect, useRef, useState } from "react";
import ExerciseHistory from "./ExerciseHistory";

const date = (d) => new Date(d + "T00:00:00Z");
const fmt = (d, opts = { day: "numeric", month: "short" }) =>
  date(d).toLocaleDateString("en-GB", { ...opts, timeZone: "UTC" });
const shift = (d, n) =>
  new Date(+date(d) + n * 86400000).toISOString().slice(0, 10);
const monday = (d) => shift(d, -((date(d).getUTCDay() + 6) % 7));
const round = (n) => Number(n.toFixed(2));
const km = (list) => round(list.reduce((s, x) => s + (x.km || 0), 0));
const week = (items, start) =>
  items.filter((x) => x.date >= start && x.date < shift(start, 7));
const duration = (n) =>
  n ? `${Math.floor(Math.round(n) / 60)}h ${Math.round(n) % 60}m` : "—";
const pace = (e) => {
  if (!e.km || !e.minutes) return "";
  const sec = Math.round((e.minutes * 60) / e.km);
  return `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, "0")}/km`;
};
const source = (e) =>
  e.id.startsWith("strava:")
    ? "Strava"
    : e.id.startsWith("apple:")
    ? "Apple Health"
    : e.id.startsWith("hevy:")
      ? "Hevy"
      : e.device
        ? "Manual + device"
        : "Manual";
const latest = (list) =>
  [...list].sort((a, b) =>
    (b.date + (b.time || "")).localeCompare(a.date + (a.time || "")),
  );
const range = (day) =>
  `${fmt(day)} – ${fmt(shift(day, 6), { day: "numeric", month: "short", year: "numeric" })}`;
async function api(path = "/api/state", body) {
  const response = await fetch(
    path,
    body
      ? { method: "POST", headers: { "X-Fitlog": "1" }, body }
      : { cache: "no-store" },
  );
  if (!response.ok)
    throw Error(
      (await response.json().catch(() => null))?.error ||
        "Unable to reach Fitlog. Check your Tailscale connection.",
    );
  return response.json();
}
function Toggle({ choices, value, set }) {
  return (
    <div className="toggle">
      {choices.map((c) => (
        <button key={c} onClick={() => set(c)} aria-pressed={value === c}>
          {c}
        </button>
      ))}
    </div>
  );
}
function Tag({ kind }) {
  return (
    <span className={"tag " + kind}>{kind === "run" ? "Run" : "Gym"}</span>
  );
}
function Chart({ points, highlight = true }) {
  const max = Math.max(1, ...points.map((p) => p.value || 0));
  return (
    <div className="bars">
      {points.map(({ label, value, day }, i) => (
        <div
          className={highlight && i === points.length - 1 ? "bar last" : "bar"}
          key={day}
          title={`${day}: ${value ?? "—"}`}
        >
          <b>{value == null ? "–" : Number(value.toFixed(1))}</b>
          <i style={{ height: (112 * (value || 0)) / max + 2 + "px" }} />
          <small>{label}</small>
        </div>
      ))}
    </div>
  );
}
function Recovery({ data, compact = false }) {
  const [metric, setMetric] = useState("Sleep");
  const rows = latest(data.recovery),
    last = rows[0];
  if (!last)
    return (
      <section>
        No Watch readings yet. Import Apple Health to get started.
      </section>
    );
  const fields = {
    Sleep: ["sleep", "hours"],
    HRV: ["hrv", "ms"],
    Resting: ["rest", "bpm"],
  };
  const [key, unit] = fields[metric];
  const points = Array.from({ length: 7 }, (_, i) => {
    const day = shift(last.date, i - 6),
      v = rows.find((x) => x.date === day)?.[key];
    return {
      day,
      label: fmt(day, { weekday: "short" }),
      value: v == null ? null : key === "sleep" ? v / 60 : v,
    };
  });
  return (
    <section>
      <header>
        <h3>Recovery</h3>
        <small>
          Latest ·{" "}
          {fmt(last.date, { day: "numeric", month: "short", year: "numeric" })}
        </small>
      </header>
      <div className="stats">
        <div>
          <small>Sleep</small>
          <b>{duration(last.sleep)}</b>
        </div>
        <div>
          <small>HRV</small>
          <b>{last.hrv ?? "—"} ms</b>
        </div>
        <div>
          <small>Resting HR</small>
          <b>{last.rest ?? "—"} bpm</b>
        </div>
      </div>
      {!compact && (
        <>
          <header>
            <Toggle
              choices={Object.keys(fields)}
              value={metric}
              set={setMetric}
            />
            <small>{unit}</small>
          </header>
          <Chart points={points} />
          <p>
            Watch readings through {fmt(last.date)}. Sleep totals include
            recorded sleep stages. HRV is the median of samples during sleep.
            Missing readings are shown as dashes.
          </p>
          <div className="table">
            <table>
              <thead>
                <tr>
                  <th>Day</th>
                  <th>Sleep</th>
                  <th>HRV (ms)</th>
                  <th>Rest (bpm)</th>
                </tr>
              </thead>
              <tbody>
                {rows.slice(0, 28).map((x) => (
                  <tr key={x.date}>
                    <td>{fmt(x.date)}</td>
                    <td>{duration(x.sleep)}</td>
                    <td>{x.hrv ?? "—"}</td>
                    <td>{x.rest ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}
function Running({ data }) {
  const [mode, setMode] = useState("Monthly");
  const [year, setYear] = useState(data.today.slice(0, 4));
  const years = Object.keys(data.running);
  const monthly = mode === "Monthly";
  const selected = data.running[year];
  const totals = monthly ? [selected] : Object.values(data.running);
  const points = monthly ? selected.months.map((value, i) => {
    const day = `${year}-${String(i + 1).padStart(2, "0")}-01`;
    return { day, value, label: fmt(day, { month: "short" }) };
  }) : years.map(y => ({ day: y, value: data.running[y].km, label: y }));
  const previous = data.running[Number(year) - 1];
  const current = data.today.startsWith(year);
  const difference = previous && round(selected.km - (current ? previous.comparable : previous.km));
  return <div className="running">
    <header>
      <h3>Running distance</h3>
      <Toggle choices={["Monthly", "Yearly"]} value={mode} set={setMode} />
      {monthly && <select aria-label="Running year" value={year} onChange={e => setYear(e.target.value)}>
        {years.slice().reverse().map(y => <option key={y}>{y}</option>)}
      </select>}
    </header>
    <div className="stats">
      <div><small>Distance</small><b>{km(totals)} km</b></div>
      <div><small>Runs</small><b>{totals.reduce((n, y) => n + y.runs, 0)}</b></div>
      <div><small>Longest</small><b>{round(Math.max(...totals.map(y => y.longest))) || "–"} km</b></div>
    </div>
    <div className="running-chart"><Chart points={points} highlight={false} /></div>
    {monthly && previous && <p>{difference > 0 ? "+" : ""}{difference} km vs {Number(year) - 1}
      {current && ` through ${fmt(data.today)}`}.</p>}
  </div>;
}
function History({ data, open }) {
  const [type, setType] = useState("All"),
    [q, search] = useState(""),
    [limit, more] = useState(15);
  const list = latest(data.entries).filter(
    (x) =>
      (type === "All" || x.kind === (type === "Running" ? "run" : "gym")) &&
      [x.title, x.date, ...(x.sets || []).map((s) => s.exercise)]
        .join(" ")
        .toLowerCase()
        .includes(q.toLowerCase()),
  );
  return (
    <section>
      <header>
        <h3>{list.length} sessions</h3>
        <Toggle
          choices={["All", "Running", "Gym"]}
          value={type}
          set={setType}
        />
      </header>
      {type === "Running" ? <Running data={data} /> : <ExerciseHistory entries={data.entries} />}
      <input
        className="search"
        aria-label="Search workouts"
        placeholder="Search a session, lift or date (YYYY-MM-DD)"
        value={q}
        onChange={(e) => search(e.target.value)}
      />
      {list.slice(0, limit).map((e) => (
        <details key={e.id}>
          <summary>
            <Tag kind={e.kind} /> <b>{e.title}</b>{" "}
            {e.km ? `${round(e.km)} km` : ""}
            <small>
              {fmt(e.date, { day: "numeric", month: "short", year: "numeric" })}{" "}
              {e.time} · {source(e)}
            </small>
          </summary>
          <div className="pt-2">
            {[
              e.minutes ? duration(e.minutes) : "",
              pace(e),
              e.hr && `${e.hr} bpm`,
              e.sets && `${e.sets.length} sets`,
            ]
              .filter(Boolean)
              .join(" · ")}
          </div>
          {e.note && <p>{e.note}</p>}
          {e.deviceKm != null && (
            <p>Watch: {round(e.deviceKm)} km. Using the manual distance.</p>
          )}
          {e.review && (
            <p>Check for a duplicate import before counting this session.</p>
          )}
          {e.sets && (
            <div className="table">
              <table>
                <thead>
                  <tr>
                    <th>Exercise</th>
                    <th>Set</th>
                    <th>kg</th>
                    <th>Reps</th>
                  </tr>
                </thead>
                <tbody>
                  {e.sets.map((s, i) => (
                    <tr key={i}>
                      <td>{s.exercise}</td>
                      <td>{s.type}</td>
                      <td>{s.kg ?? "—"}</td>
                      <td>{s.reps ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {e.id.startsWith("manual:") && (
            <button className="link" onClick={() => open({ ...e, op: "log" })}>
              Edit check-in
            </button>
          )}
        </details>
      ))}
      {list.length > limit && (
        <button className="link" onClick={() => more(limit + 20)}>
          Show more
        </button>
      )}
    </section>
  );
}
function Editor({ item, today, close, save, busy, error }) {
  const ref = useRef(null);
  const [kind, set] = useState(item.kind || "run");
  const planned = item.op === "plan";
  useEffect(() => {
    ref.current.showModal();
  }, []);
  return (
    <dialog ref={ref} onCancel={close}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          save({
            ...Object.fromEntries(new FormData(e.currentTarget)),
            op: item.op,
            id: item.id,
            plan: item.plan,
            kind,
          });
        }}
      >
        <header>
          <h3>{planned ? "Plan a session" : "Log a workout"}</h3>
          <button type="button" onClick={close} aria-label="Close">
            ✕
          </button>
        </header>
        <label>
          Date
          <input
            name="date"
            type="date"
            required
            readOnly={!!item.plan}
            max={planned ? undefined : today}
            defaultValue={item.date}
          />
        </label>
        {!item.plan && <ToggleEditor kind={kind} set={set} />}
        <label>
          Session
          <input
            name="title"
            required
            maxLength="80"
            defaultValue={item.title}
            placeholder={kind === "gym" ? "Pull" : "Easy"}
          />
        </label>
        <div className="flex gap-3">
          {kind === "run" && (
            <label>
              Distance (km)
              <input
                name="km"
                type="number"
                required
                min="0.001"
                max="500"
                step="any"
                defaultValue={item.km}
              />
            </label>
          )}
          <label>
            Minutes
            <input
              name="minutes"
              type="number"
              min="0"
              max="1440"
              step="any"
              defaultValue={item.minutes || ""}
            />
          </label>
        </div>
        {planned && kind === "run" && (
          <label>
            Upper end of distance range (km, optional)
            <input
              name="maxKm"
              type="number"
              min="0.001"
              max="500"
              step="any"
              defaultValue={item.maxKm}
            />
          </label>
        )}
        <label>
          Notes
          <textarea
            name="note"
            rows="2"
            maxLength="300"
            defaultValue={item.note}
          />
        </label>
        {!planned && (
          <label className="inline">
            <input
              name="separate"
              type="checkbox"
              defaultChecked={item.separate}
            />{" "}
            Keep separate from same-day imports
          </label>
        )}
        {error && <p role="alert">{error}</p>}
        <header>
          {item.id && (
            <button
              type="button"
              className="danger"
              disabled={busy}
              onClick={() => {
                if (
                  confirm("Remove this entry? Imported records are preserved.")
                )
                  save({ op: "remove", id: item.id });
              }}
            >
              Remove
            </button>
          )}
          <button className="primary ml-auto" disabled={busy}>
            {busy ? "Saving…" : "Save session"}
          </button>
        </header>
      </form>
    </dialog>
  );
}
function ToggleEditor({ kind, set }) {
  return (
    <label>
      Activity
      <select value={kind} onChange={(e) => set(e.target.value)}>
        <option value="run">Run</option>
        <option value="gym">Gym</option>
      </select>
    </label>
  );
}
function Training({ data, offset, setOffset, open }) {
  const [filter, set] = useState("All");
  const start = shift(monday(data.today), 7 * offset),
    plans = week(data.plans, start),
    actual = week(data.entries, start).filter((e) => !e.review);
  const remaining = [...actual],
    matches = new Map();
  for (const p of plans) {
    let idx = remaining.findIndex((e) => e.plan === p.id);
    if (idx === -1)
      idx = remaining.findIndex(
        (e) => !e.plan && e.kind === p.kind && e.date === p.date,
      );
    if (idx !== -1) matches.set(p.id, remaining.splice(idx, 1)[0]);
  }
  const distance = km(actual),
    gym = (items) => items.filter((x) => x.kind === "gym").length;
  const max = km(plans);
  const upper = round(plans.reduce((n, p) => n + (p.maxKm || p.km || 0), 0));
  const goal = data.race;
  const race =
    goal && Math.round((date(goal.date) - date(data.today)) / 86400000);
  const points = Array.from({ length: 5 }, (_, i) => {
    const day = shift(start, 7 * (i - 4)),
      v = week(data.entries, day).filter((e) => !e.review);
    return { day, label: fmt(day), value: day > data.today ? null : km(v) };
  });
  const edit = (p) => open({ ...p, op: "plan" });
  return (
    <>
      <div className="hero">
        <div className="eyebrow">{goal ? "Race goal" : "Training journal"}</div>
        <h1>{goal?.name || "Your training week"}</h1>
        <div>
          {goal
            ? [
                fmt(goal.date, {
                  day: "numeric",
                  month: "long",
                  year: "numeric",
                }),
                goal.target,
              ]
                .filter(Boolean)
                .join(" · ")
            : range(start)}
        </div>
        <div className="countdown">
          {!goal
            ? `${distance} km logged`
            : race > 0
              ? `${race} days to go`
              : race === 0
                ? "Race day"
                : "Race date passed"}
        </div>
      </div>
      <header className="week">
        <div className="flex items-center gap-2">
          <button
            className="arrow"
            aria-label="Previous week"
            onClick={() => setOffset(offset - 1)}
          >
            ‹
          </button>
          <h2>{range(start)}</h2>
          <button
            className="arrow"
            aria-label="Next week"
            onClick={() => setOffset(offset + 1)}
          >
            ›
          </button>
          {offset !== 0 && (
            <button className="link" onClick={() => setOffset(0)}>
              Today
            </button>
          )}
        </div>
        <Toggle choices={["All", "Running", "Gym"]} value={filter} set={set} />
      </header>
      <div className="columns">
        <section>
          <header>
            <h3>Weekly plan</h3>
            <button
              className="link"
              onClick={() => edit({ date: offset ? start : data.today })}
            >
              + Plan session
            </button>
          </header>
          {Array.from({ length: 7 }, (_, i) => {
            const day = shift(start, i),
              today = day === data.today;
            const items = [...plans, ...remaining].filter(
              (x) =>
                x.date === day &&
                (filter === "All" || (filter === "Gym") === (x.kind === "gym")),
            );
            if (!items.length && filter !== "All") return null;
            return (
              <div key={day} className={"row " + (today ? "today" : "")}>
                <div className="day">
                  {fmt(day, { weekday: "short", day: "numeric" }).replace(
                    ",",
                    "",
                  )}
                  {today && <small>Today</small>}
                </div>
                <div className="space-y-2">
                  {!items.length && (
                    <button
                      className="empty"
                      onClick={() => edit({ date: day })}
                    >
                      No session planned
                    </button>
                  )}
                  {items.map((p) => {
                    const isPlan = p.id.startsWith("plan:"),
                      entry = isPlan ? matches.get(p.id) : p;
                    const log = () =>
                      open(
                        entry
                          ? { ...entry, op: "log" }
                          : {
                              date: day,
                              kind: p.kind,
                              title: p.title,
                              km: p.km,
                              minutes: p.minutes,
                              plan: p.id,
                              op: "log",
                            },
                      );
                    const manual = entry?.id.startsWith("manual:");
                    return (
                      <div className="session" key={p.id}>
                        <button
                          className={"tick " + (entry ? "done" : "")}
                          aria-label={`${entry ? "Completed" : "Log"} ${p.title} ${day}`}
                          onClick={log}
                          disabled={day > data.today || (!!entry && !manual)}
                        >
                          {entry ? "✓" : ""}
                        </button>
                        <Tag kind={p.kind} />
                        <button
                          className="desc"
                          onClick={
                            isPlan ? () => edit(p) : manual ? log : undefined
                          }
                          disabled={!isPlan && !manual}
                        >
                          <b>
                            {p.title}
                            {p.km
                              ? ` · ${round(p.km)}${p.maxKm > p.km ? "–" + round(p.maxKm) : ""} km`
                              : ""}
                          </b>
                          <small>
                            {entry
                              ? [
                                  entry.km && `${round(entry.km)} km`,
                                  entry.minutes ? duration(entry.minutes) : "",
                                  source(entry),
                                ]
                                  .filter(Boolean)
                                  .join(" · ")
                              : p.note || "Planned"}
                          </small>
                        </button>
                      </div>
                    );
                  })}
                </div>
              </div>
            );
          })}
          <p className="hint">
            Tap a circle to log actuals. Tap a planned session to edit it.
          </p>
        </section>
        <aside className="space-y-4">
          <section>
            <header>
              <h3>{offset === 0 ? "Week so far" : "Week totals"}</h3>
              <small>
                {matches.size} of {plans.length} planned
              </small>
            </header>
            {[
              [distance, max, "Running", "km"],
              [gym(actual), gym(plans), "Gym", "sessions"],
            ].map(([v, t, label, unit]) => (
              <div key={label} className="meter">
                <header>
                  <b>{label}</b>
                  <span>
                    <strong>{v}</strong>
                    {t
                      ? " / " +
                        t +
                        (label === "Running" && upper > max ? "–" + upper : "")
                      : ""}{" "}
                    {unit}
                  </span>
                </header>
                {t > 0 && (
                  <progress aria-label={label} value={Math.min(v, t)} max={t} />
                )}
              </div>
            ))}
          </section>
          <section>
            <header>
              <h3>Weekly distance</h3>
              <small>km</small>
            </header>
            <Chart points={points} />
            <p>Recorded runs · Weeks start Monday</p>
          </section>
          <Recovery data={data} compact />
        </aside>
      </div>
    </>
  );
}
function Imports({ data, upload, busy, status }) {
  return (
    <section>
      <h3>Import training data</h3>
      <p>
        Choose an Apple Health ZIP or a Hevy workout CSV. Fitlog processes the
        file on your server, keeps the selected readings and workouts, then
        discards the upload. Up to 300 MB.
      </p>
      {["apple", "hevy"].map((src) => {
        const records = latest(
          data.entries.filter(
            (e) =>
              e.id.startsWith(src + ":") || e.device?.startsWith(src + ":"),
          ),
        );
        return (
          <div key={src} className="row upload">
            <div>
              <b>{src === "apple" ? "Apple Health · ZIP" : "Hevy · CSV"}</b>
              <p>
                {records.length} sessions · Last workout{" "}
                {records[0]?.date || "—"}
              </p>
            </div>
            <input
              type="file"
              accept={src === "apple" ? ".zip" : ".csv"}
              aria-label={"Upload " + src}
              disabled={busy}
              onChange={(e) => {
                if (e.target.files[0]) upload(src, e.target.files[0]);
                e.target.value = "";
              }}
            />
          </div>
        );
      })}
      <p role="status">{busy ? "Processing…" : status}</p>
      <p className="hint">
        Repeat imports update the same start times. Check History for possible
        duplicates. Only upload your own exports.
      </p>
    </section>
  );
}
export default function Page() {
  const [data, setData] = useState(),
    [tab, setTab] = useState("Training"),
    [offset, setOffset] = useState(0);
  const [item, open] = useState(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [status, setStatus] = useState("");
  const refresh = async () => setData(await api());
  useEffect(() => {
    const load = () =>
      refresh().catch(() =>
        setError("Unable to reach Fitlog. Check Tailscale and reload."),
      );
    load();
    window.addEventListener("focus", load);
    return () => window.removeEventListener("focus", load);
  }, []);
  async function submit(path, body) {
    setError("");
    setBusy(true);
    setStatus("");
    try {
      const result = await api("/api/" + path, body);
      if (path !== "edit")
        setStatus(
          `Processed ${result.sessions} sessions and ${result.days} recovery days.`,
        );
      open(null);
      await refresh();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  if (!data) return <main className="py-14">{error || "Opening Fitlog…"}</main>;
  const log = () => open({ date: data.today, op: "log" });
  return (
    <main>
      <nav>
        <div className="brand">
          <img src="/mark.svg" width="36" height="36" alt="" />
          fitlog.
        </div>
        <Toggle
          choices={["Training", "History", "Recovery", "Import"]}
          value={tab}
          set={(t) => {
            setTab(t);
            setError("");
          }}
        />
        <button className="primary" onClick={log}>
          + Log workout
        </button>
      </nav>
      {!item && error && <section role="alert">{error}</section>}
      {data.entries.some((x) => x.review) && (
        <p className="warn">
          Possible duplicate check-in excluded from totals. Open History and
          edit the manual record to remove it or mark it separate.
        </p>
      )}
      {tab === "Training" && (
        <Training {...{ data, offset, setOffset, open }} />
      )}
      {tab === "History" && <History {...{ data, open }} />}
      {tab === "Recovery" && <Recovery data={data} />}
      {tab === "Import" && (
        <Imports {...{ data, busy, status }} upload={submit} />
      )}
      {item && (
        <Editor
          {...{ item, busy, error }}
          today={data.today}
          save={(x) => submit("edit", JSON.stringify(x))}
          close={() => {
            open(null);
            setError("");
          }}
        />
      )}
      <footer>Fitlog · India Standard Time · Manual imports</footer>
    </main>
  );
}
