"use client";

import { useState } from "react";

function bestSet(sets) {
  return sets.reduce((best, set) => {
    const weight = set.kg ?? -1;
    const previous = best?.kg ?? -1;
    if (
      !best ||
      weight > previous ||
      (weight === previous && (set.reps ?? -1) > (best.reps ?? -1))
    ) {
      return set;
    }
    return best;
  }, null);
}

export default function ExerciseHistory({ entries = [] }) {
  const [selected, setSelected] = useState("");
  const workouts = entries.filter(
    (e) => e.kind === "gym" && !e.review && e.sets?.length,
  );
  const names = new Set();
  for (const workout of workouts) {
    for (const set of workout.sets) {
      if (set.exercise) names.add(set.exercise);
    }
  }
  const exercises = [...names].sort((a, b) => a.localeCompare(b, "en"));
  const exercise = names.has(selected) ? selected : exercises[0];
  const rows = [];
  for (const workout of workouts) {
    const sets = workout.sets.filter((s) => s.exercise === exercise);
    if (!sets.length) continue;
    const working = sets.filter((s) => !/^warm[\s-]?up$/i.test(s.type?.trim()));
    rows.push({ workout, count: working.length, best: bestSet(working) });
  }
  rows.sort(({ workout: a }, { workout: b }) =>
    (b.date + (b.time || "")).localeCompare(a.date + (a.time || "")),
  );

  return (
    <details id="exercise-history">
      <summary>
        <b>Exercise history</b>
      </summary>
      {!exercise ? (
        <p>No exercises yet. Import a Hevy workout to see your lifts here.</p>
      ) : (
        <>
          <label>
            Exercise
            <select
              value={exercise}
              onChange={(event) => setSelected(event.target.value)}
            >
              {exercises.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </select>
          </label>
          <p className="hint">
            Best working set per workout: highest weight, then most reps.
            Warmups are excluded. Dashes indicate missing values.
          </p>
          <div
            className="table"
            role="region"
            aria-label="Workout comparison"
            tabIndex={0}
          >
            <table>
              <caption>
                {exercise} · {rows.length}{" "}
                {rows.length === 1 ? "workout" : "workouts"}
              </caption>
              <thead>
                <tr>
                  <th scope="col">Workout</th>
                  <th scope="col">Working sets</th>
                  <th scope="col">kg</th>
                  <th scope="col">Reps</th>
                </tr>
              </thead>
              <tbody>
                {rows.map(({ workout, count, best }) => (
                  <tr key={workout.id}>
                    <th scope="row">
                      <time dateTime={workout.date}>{workout.date}</time>{" "}
                      {workout.time}
                      <small>{workout.title}</small>
                    </th>
                    <td>{count}</td>
                    {best ? (
                      <>
                        <td>{best.kg ?? "—"}</td>
                        <td>{best.reps ?? "—"}</td>
                      </>
                    ) : (
                      <td colSpan={2}>Warmups only</td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </details>
  );
}
