import io
import unittest
import zipfile

from imports import apple, hevy


def health_export(records):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr("apple_health_export/export.xml", f"<HealthData>{records}</HealthData>")
    stream.seek(0)
    return apple(stream)


def run(distance="", stats=""):
    return f"""<Workout workoutActivityType="HKWorkoutActivityTypeRunning"
        startDate="2024-01-01T20:00:00+00:00" duration="1800" durationUnit="s"
        {distance}>{stats}</Workout>"""


class AppleTests(unittest.TestCase):
    def test_run_distance_units_and_local_start(self):
        for value, unit, km in [(3, "mi", 4.828), (5250, "m", 5.25), (6, "km", 6)]:
            with self.subTest(unit=unit):
                runs, _ = health_export(run(f'totalDistance="{value}" totalDistanceUnit="{unit}"'))
                activity, = runs
                self.assertEqual(activity["km"], km)
                self.assertEqual((activity["date"], activity["time"]), ("2024-01-02", "01:30"))
                self.assertEqual(activity["minutes"], 30)

    def test_distance_statistics_supply_or_override_total(self):
        stats = '<WorkoutStatistics type="HKQuantityTypeIdentifierDistanceWalkingRunning" sum="5100" unit="m"/>'
        for total in ("", 'totalDistance="4" totalDistanceUnit="km"'):
            with self.subTest(total=total):
                runs, _ = health_export(run(total, stats))
                self.assertEqual([r["km"] for r in runs], [5.1])
        self.assertEqual(health_export(run()), ([], []))

    def test_duplicate_workout_has_one_local_id(self):
        workout = run('totalDistance="5" totalDistanceUnit="km"')
        runs, _ = health_export(workout * 2)
        self.assertEqual([r["id"] for r in runs], ["apple:2024-01-02T01:30:00+05:30"])

    def test_sleep_union_and_hrv_only_during_sleep(self):
        def sleep(start, end):
            return f"""<Record sourceName="Watch" type="HKCategoryTypeIdentifierSleepAnalysis"
                value="HKCategoryValueSleepAnalysisAsleepCore"
                startDate="2024-01-{start}:00+05:30" endDate="2024-01-{end}:00+05:30"/>"""

        def hrv(time, value):
            return f"""<Record sourceName="Watch" type="HKQuantityTypeIdentifierHeartRateVariabilitySDNN"
                startDate="2024-01-{time}:00+05:30" unit="ms" value="{value}"/>"""

        _, recovery = health_export(
            sleep("02T00:30", "02T02:00") + sleep("01T23:00", "02T01:00")
            + sleep("02T03:00", "02T04:00")
            + hrv("01T23:00", 40) + hrv("02T00:45", 60)
            + hrv("02T02:00", 100) + hrv("02T02:30", 120)
        )
        self.assertEqual(recovery, [{"date": "2024-01-02", "sleep": 240, "hrv": 50, "rest": None}])


class HevyTests(unittest.TestCase):
    def test_interleaved_sets_group_by_workout_start(self):
        csv = b"""title,start_time,end_time,exercise_title,weight_kg,reps,set_type
Lift,"02 Jan 2024, 07:00","02 Jan 2024, 07:45",Squat,20,8,warmup
Lift,"02 Jan 2024, 18:00","02 Jan 2024, 18:30",Press,25,6,normal
Lift,"02 Jan 2024, 07:00","02 Jan 2024, 07:45",Squat,62.5,5,normal
"""
        workouts, recovery = hevy(io.BytesIO(csv))
        self.assertEqual(recovery, [])
        self.assertEqual(len(workouts), 2)
        morning, evening = sorted(workouts, key=lambda w: w["time"])
        self.assertNotEqual(morning["id"], evening["id"])
        self.assertEqual((morning["minutes"], evening["minutes"]), (45, 30))
        self.assertEqual(morning["sets"], [
            {"exercise": "Squat", "kg": 20, "reps": 8, "type": "warmup"},
            {"exercise": "Squat", "kg": 62.5, "reps": 5, "type": "normal"},
        ])
        self.assertEqual(evening["sets"], [
            {"exercise": "Press", "kg": 25, "reps": 6, "type": "normal"},
        ])
