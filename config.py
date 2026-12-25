"""Settings shared by every step. Change values here, not in the scripts."""
WORKBOOK = "Nimithi_Training_Data.xlsx"
DATA_DIR = "data"            # downloaded weather and the training table
MODEL_DIR = "models"

# Period to train on. Use only years for which your disaster records are complete:
# a day with no record is treated as "no disaster".
# 2003 to Feb 2020 comes from DesInventar, May 2018 onwards also from DMC situation reports.
START_DATE = "2003-01-01"
END_DATE = "2026-09-17"      # later DMC reports mostly give only vague date ranges
# Periods with missing or unclear records. "No record" is NOT treated as safe here:
# those days are left out, but disasters you do enter are still used.
RECORD_GAPS = [("2016-06-01", "2016-10-31"),    # almost nothing recorded
               ("2021-06-05", "2021-08-10"),    # few DMC reports
               ("2022-10-30", "2022-11-16"),    # vague date ranges only
               ("2023-09-27", "2023-11-16"),    # vague date ranges only
               ("2025-11-24", "2026-03-06")]    # Cyclone Ditwah: districts listed without flood/landslide

LEAD_DAYS = 3                # predict: will a disaster START in the next 3 days?
HAZARDS = ["flood", "landslide"]
TRAIN_SHARE, VAL_SHARE = 0.70, 0.15   # oldest 70% train, next 15% tune, newest 15% test
TIMEZONE = "Asia/Colombo"

WEATHER_VARS = ["precipitation_sum", "precipitation_hours", "temperature_2m_max",
                "temperature_2m_min", "wind_gusts_10m_max"]

# Known by the end of today
PAST_FEATURES = [
    "rain_1d", "rain_3d", "rain_7d", "rain_14d", "rain_30d", "rain_max_7d", "wetness_index",
    "rain_hours", "temp_max", "temp_min", "wind_gust", "river_discharge", "river_rise_3d",
    "month_sin", "month_cos", "elevation_m", "relief_m", "slope_deg", "clay_pct", "sand_pct",
    "past_event_rate"]
# Taken from the weather forecast
FORECAST_FEATURES = ["fc_rain_next_1d", "fc_rain_next_3d", "fc_rain_max_1d"]
