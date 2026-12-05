# Demo data sources

The default demo loads the two prepared files in this directory. It runs offline after the app image has been built. The four original downloads are tracked byte-for-byte in [backend/data/sources](../data/sources).

## Solar generation and weather

Boyd, M., Chen, T., and Dougherty, B. (2017). *NIST Campus Photovoltaic (PV) Arrays and Weather Station Data Sets*. National Institute of Standards and Technology. [Dataset DOI](https://doi.org/10.18434/M3S67G) · [NIST data license](https://www.nist.gov/open/license)

| Original download | NIST location |
| --- | --- |
| `onemin-Canopy-2016.zip` | Parking Lot Canopy Array |
| `onemin-Ground-2016.zip` | Ground Mount Array |
| `onemin-Roof-2016.zip` | Tilted Roof Array |

To get the same archives, select **Canopy**, **Ground**, or **Roof**, choose a date in 2016, set **Downloads** to **1-min avg.**, and select **Bulk Download**. The ZIP files contain an original CSV for each available day at the location. [NIST PV Data portal](https://pvdata.nist.gov/)

`nist-campus-pv-2016-07.csv.gz` contains **127,262** one-minute array records from July 1 through July 30, 2016. The final day ends at noon in the source time zone so the dashboard opens on a recorded daytime observation. Source timestamps use fixed Eastern Standard Time (UTC−05:00). The dashboard displays them in the selected dashboard time zone. Incomplete sensor rows and two all-zero backsheet temperature readings are excluded. Energy totals cover the available sample intervals. [NIST data paper](https://doi.org/10.6028/jres.122.040)

- DC power and DC current sum the measured combiner-circuit shunts. DC voltage comes from the measured array busbar. Panel temperature is the mean of available module backsheet sensors, ambient temperature is measured at each array, and wind speed is converted from m/s to km/h.
- Plane-of-array irradiance uses the array's reference cell. The canopy value averages the east and west reference cells.
- Expected DC power uses array nameplate capacity, measured irradiance, and backsheet temperature as an approximation of cell temperature. The model uses the module datasheet coefficient of −0.485% per °C relative to 25 °C, with expected output set to zero below 20 W/m². Estimated loss measures shortfall against this model. [NIST instrumentation and module datasheet](https://doi.org/10.6028/NIST.TN.1896)
- Weather shows the archived ambient temperature, wind speed, and irradiance. Robot cycles and alerts come from the local C++ demo rig and use current timestamps.

## Cleaning comparison

Makrides, G. (2026). *PV Soiling Monitoring and Assessment Testbed*, version 1. University of Cyprus, Zenodo, CC BY 4.0. [Source record](https://zenodo.org/records/22960421) · [CC BY 4.0 license](https://creativecommons.org/licenses/by/4.0/)

The original `soiling_testbed_data.csv` contains a year of 15-minute readings for uncleaned, seasonally cleaned, and daily-cleaned modules, plus environmental measurements. [Original CSV](https://zenodo.org/records/22960421/files/soiling_testbed_data.csv?download=1)

`cyprus-soiling-comparison.json` uses 201 intervals from October 28 through November 3, 2020, with plane-of-array irradiance of at least 300 W/m² and a positive measurement for all three modules. Each average DC power reading is multiplied by 0.25 hours and summed by date. Over these intervals the uncleaned module produced 7.35% less energy than the daily-cleaned module.

## Rebuild from the source files

Run from the project root with Python 3.12 or newer.

```bash
python3 backend/datasets/prepare.py
```

Compare the original downloads against these SHA-256 checksums.

| File | SHA-256 |
| --- | --- |
| `onemin-Canopy-2016.zip` | `c6042e9da4864a29b6506e138e13d72b959445b22e5f3db91ab0ec0dd54231c4` |
| `onemin-Ground-2016.zip` | `f12498294ad3bec41150a9263ac28344563bc24896d907a8b05576d18ae1abf8` |
| `onemin-Roof-2016.zip` | `fb0aa0d3edcf2102a697a1e642903dc5d61816f7c5fcbf4dda55452d9981355f` |
| `soiling_testbed_data.csv` | `6ef1d5050de10df5fc86797af2ca1e4699dae20b005b4b69dc4ac287291cd0d4` |
