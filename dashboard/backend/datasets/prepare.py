"""Build the bundled demo datasets from the original public downloads."""
import csv
import gzip
import json
from collections import defaultdict
from datetime import date, datetime, timedelta
from io import TextIOWrapper
from math import isfinite
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
SOURCES = HERE.parent / "data" / "sources"
SOILING_SOURCE = "https://zenodo.org/records/22960421"
# Sharp NU-U235F2 datasheet, NIST Technical Note 1896 Appendix B.
POWER_COEFFICIENT = -0.00485


def number(row, name):
    try:
        value = float(row[name])
    except ValueError:
        return None
    return value if isfinite(value) and value > -7999 else None


def meter_rows(source, array, meter, capacity_kw, start, end):
    with ZipFile(source) as archive:
        for day_offset in range((end.date() - start.date()).days + 1):
            day = start.date() + timedelta(days=day_offset)
            path = f"{day:%Y/%m}/onemin-{array}-{day}.csv"
            with archive.open(path) as member, TextIOWrapper(member, encoding="utf-8-sig", newline="") as stream:
                reader = csv.DictReader(stream)
                power_columns = [name for name in reader.fieldnames if name.startswith("ShuntPDC_kW_Avg_")]
                current_columns = [name for name in reader.fieldnames if name.startswith("ShuntCurrent_A_Avg_")]
                temp_columns = [name for name in reader.fieldnames if name.startswith("RTD_C_Avg_") and name != "RTD_C_Avg_10"]
                irr_columns = ["RefCell1_Wm2_Avg", "RefCell2_Wm2_Avg"] if array == "Canopy" else ["RefCell1_Wm2_Avg"]
                if not power_columns or len(power_columns) != len(current_columns):
                    raise ValueError(f"Unexpected combiner circuits in {path}")
                for row in reader:
                    timestamp = datetime.fromisoformat(row["TIMESTAMP"])
                    if not start <= timestamp <= end:
                        continue
                    powers = [number(row, name) for name in power_columns]
                    amps = [number(row, name) for name in current_columns]
                    irradiances = [number(row, name) for name in irr_columns]
                    temperatures = [value for name in temp_columns if (value := number(row, name)) is not None and -40 <= value <= 90]
                    voltage = number(row, "InvVDVoltage_V_Avg")
                    ambient = number(row, "AmbTemp_C_Avg")
                    if None in (*powers, *amps, *irradiances, voltage, ambient) or not any(temperatures):
                        continue
                    irradiance = mean(irradiances)
                    temperature = mean(temperatures)
                    expected = (capacity_kw * irradiance / 1000 * (1 + POWER_COEFFICIENT * (temperature - 25))
                                if irradiance >= 20 else 0)
                    yield (
                        meter, timestamp.isoformat(), round(sum(powers), 3), round(expected, 3),
                        round(voltage, 2), round(sum(amps), 2), round(temperature, 2),
                        round(ambient, 2), round(irradiance, 2),
                        round(wind * 3.6, 2) if (wind := number(row, "WindSpeedAve_ms")) is not None and wind >= 0 else None,
                    )


def prepare_nist(registry, output):
    recording = registry["recording"]
    start, end = (datetime.fromisoformat(recording[key]) for key in ("start", "end"))
    sites = {site["id"]: site for site in registry["sites"]}
    columns = ("device", "timestamp", "powerKw", "expectedPowerKw", "voltage", "current",
               "panelTempC", "ambientTempC", "irradianceWm2", "windKph")
    with output.open("wb") as file, gzip.GzipFile(fileobj=file, mode="wb", filename="", mtime=0) as compressed:
        with TextIOWrapper(compressed, encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(columns)
            for meter in recording["meters"]:
                site = sites[meter["siteId"]]
                array = site["shortName"]
                source = SOURCES / f"onemin-{array}-{start.year}.zip"
                rows = list(meter_rows(source, array, meter["id"], site["capacityMw"] * 1000, start, end))
                if not rows or rows[-1][1] != end.isoformat():
                    raise ValueError(f"{meter['id']} is missing its final observation")
                writer.writerows(rows)
                print(meter["id"], len(rows), rows[0][1], rows[-1][1])


def prepare_soiling(output):
    start, end = date(2020, 10, 28), date(2020, 11, 3)
    columns = {
        "untreatedWh": "P_dc_pvm_01_avg (no cleaning)",
        "seasonalWh": "P_dc_pvm_02_avg (seasonal cleaning)",
        "dailyCleanedWh": "P_dc_pvm_03_avg (daily cleaning)",
    }
    daily = defaultdict(lambda: dict.fromkeys(columns, 0.0))
    samples = 0
    with (SOURCES / "soiling_testbed_data.csv").open(newline="", encoding="utf-8-sig") as source:
        for row in csv.DictReader(source):
            day = datetime.strptime(row["time_stamp"].split()[0], "%d/%m/%Y").date()
            if not start <= day <= end:
                continue
            irradiance = number(row, "Global POA Irradiance (Wm2(")
            power = {key: number(row, field) for key, field in columns.items()}
            if irradiance is None or irradiance < 300 or any(value is None or value <= 0 for value in power.values()):
                continue
            for key, value in power.items():
                daily[day][key] += value * 0.25
            samples += 1
    untreated = sum(values["untreatedWh"] for values in daily.values())
    cleaned = sum(values["dailyCleanedWh"] for values in daily.values())
    result = {
        "sourceUrl": SOILING_SOURCE,
        "samples": samples,
        "lossPct": round(100 * (1 - untreated / cleaned), 2),
        "daily": [{"date": str(day), **{key: round(value, 2) for key, value in values.items()}}
                  for day, values in sorted(daily.items())],
    }
    output.write_text(json.dumps(result, indent=2) + "\n")
    print("Soiling study", samples, "paired intervals", result["lossPct"], "%")


if __name__ == "__main__":
    registry = json.loads((HERE.parent / "demo.json").read_text())
    with TemporaryDirectory(dir=HERE) as temp:
        nist = Path(temp) / registry["recording"]["file"]
        soiling = Path(temp) / registry["recording"]["soilingStudy"]
        prepare_nist(registry, nist)
        prepare_soiling(soiling)
        for artifact in (nist, soiling):
            artifact.replace(HERE / artifact.name)
