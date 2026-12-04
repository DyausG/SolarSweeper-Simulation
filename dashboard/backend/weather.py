import json
import logging
from urllib.parse import urlencode
from urllib.request import urlopen

from . import config

log = logging.getLogger(__name__)


def forecasts(previous):
    if not config.WEATHER_KEY:
        return config.REGISTRY.get("weather", []) if config.DEMO else []

    result = {item["siteId"]: item for item in previous}
    for site in config.SITES.values():
        location = site.get("weatherQuery", site["location"])
        query = urlencode({"key": config.WEATHER_KEY, "q": location, "days": 3})
        try:
            with urlopen(f"https://api.weatherapi.com/v1/forecast.json?{query}", timeout=6) as response:
                data = json.load(response)
            result[site["id"]] = map_forecast(site, data)
        except (OSError, KeyError, ValueError, TypeError):
            log.warning("Weather lookup failed for %s", site["id"])
            result.pop(site["id"], None)
    return list(result.values())


def map_forecast(site, data):
    current = data["current"]
    days = []
    for forecast in data["forecast"]["forecastday"]:
        day = forecast["day"]
        hours = forecast.get("hour", [])
        daylight = [hour["short_rad"] for hour in hours if "short_rad" in hour]
        days.append({
            "day": forecast["date"], "condition": day["condition"]["text"], "highC": day["maxtemp_c"],
            "lowC": day["mintemp_c"], "cloudCoverPct": round(sum(hour["cloud"] for hour in hours) / len(hours)) if hours else None,
            "precipitationChancePct": day["daily_chance_of_rain"], "irradianceWm2": max(daylight, default=None),
        })
    rain = days[0]["precipitationChancePct"] if days else None
    recommendation = "Rain or high winds are forecast. Review conditions before scheduling cleaning." if (
        (rain is not None and rain >= 50) or current["wind_kph"] >= 30
    ) else "Review site conditions and equipment limits before scheduling cleaning."
    return {
        "siteId": site["id"], "site": site["name"], "temperatureC": current["temp_c"], "humidityPct": current["humidity"],
        "condition": current["condition"]["text"], "cloudCoverPct": current["cloud"], "windKph": current["wind_kph"],
        "precipitationChancePct": rain, "irradianceWm2": current.get("short_rad"), "recommendation": recommendation,
        "forecast": days,
    }
