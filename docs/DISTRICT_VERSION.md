# District version (older)

Nimithi first worked on 25 districts. The final version works on 330 divisions and is described in the [main README](../README.md). This guide is kept for anyone who wants to run the district version. Run every command from the main project folder.

To test your computer first, run `python demo.py`. It uses invented data and takes about a minute. If it ends with "Demo finished", your computer is ready. Ignore its scores.

## 1. Fill in the Excel workbook
Open `Nimithi_Training_Data.xlsx`.

1. `disaster_events` is already filled with DesInventar (2003 to 2019) and DMC situation reports (May 2018 onwards, without repeats). The `quality` column says how each row is used: `good` and `date approximate` rows train the model; `uncertain` rows are left out, neither disaster nor safe. Records in one district up to 3 days apart are merged into one disaster.
2. To refresh the DMC part later, install Git and run `python step0b_import_dmc_reports.py`. It downloads about 1 GB, reads the tables in the PDFs, and replaces only the rows it added before. Then run `python step0c_clean_events.py`. To check any row, see `data/dmc_records.csv`: it lists the report, area and original text for each one.
3. To reload DesInventar, run `python step0_import_desinventar.py FILE`. It empties the sheet first, so run step0b and step0c afterwards.
4. The biggest gaps are Cyclone Ditwah (November 2025 to March 2026) and June to October 2016. Add disasters as one row per disaster per place: `location_id`, `hazard`, `start_date`. The other columns are optional.
   After adding rows by hand, run `python step0c_clean_events.py` to join overlaps and sort.
5. Look at the `checks` sheet. Both PROBLEM lines should say OK.
6. In `config.py`, `START_DATE` and `END_DATE` set the training period, and `RECORD_GAPS` lists periods where records are missing or have vague dates. In a gap, a day without a record is left out instead of being called safe. When you fill a gap, delete its line.

Aim for 100 or more events per hazard. More years and more accurate dates help more than any change to the model. The oldest 70% of the period trains the model, the next 15% tunes it and the newest 15% tests it, so events must be spread over all the years.

## 2. Download the weather

**Already done: skip this step.** `data/weather_daily.csv` holds daily weather for all 25 districts to 17 September 2026, and `data/training_data.csv` is ready for step 4. The values are Open-Meteo ERA5 data (CC BY 4.0, credit Open-Meteo), copied from https://github.com/X-355/lanka-weather (MIT licence). River flow, relief, slope and soil are not included. Run the command below only if you add places or want river flow; it replaces the weather file.

    python step1_download_weather.py

Close the workbook in Excel first. The free service has a daily limit, so 25 places and about 24 years may take several days. When it stops at the limit, run it again the next day; it continues where it stopped. For a faster first try, use a later `START_DATE`.

## 3. Build the training table

    python step2_build_dataset.py            (add --excel to also get an .xlsx copy)

## 4. Train and test

    python step3_train.py

| Number | Meaning | Better |
|---|---|---|
| events_warned | Real disasters that had a warning in the 3 days before | higher |
| false_alarm_ratio | Share of warnings with no disaster | lower |
| csi | Hits, divided by hits + misses + false alarms | higher |
| pr_auc | Overall ranking quality for rare events | higher |

- **Do not report accuracy.** Disasters are rare, so a model that always says "safe" can score 99%.
- **Compare `model` with `simple_rule`.** The simple rule is only a rain limit. If the AI does not beat it, get better data before changing the model.
- `past_only` uses no forecast. `with_forecast` was tested with the rain that really fell, so it is a best case. Expect live results between the two.

## 5. Predict today's risk

    python step4_predict.py

This writes `risk_today.csv` and `risk_today.geojson`. The dashboard can load the GeoJSON straight onto a Leaflet or Mapbox map. Run it every few hours with Task Scheduler or cron.

Yellow is set to catch about 90% of positive days in the tuning period, amber balances misses and false alarms, and red is set where about half or more of the warnings were right. If the tuning data cannot support that, red falls back to the highest score seen. These are Nimithi's levels, not official NBRO or DMC levels.

## What to improve, in order
1. More complete and more exact disaster dates.
2. Real rain gauge data from the Department of Meteorology. ERA5 averages rain over a wide area and often misses the heaviest local rain.
3. Smaller areas. Add rows to `locations` for divisional secretariats or towns, and use those names in `disaster_events`.
4. Slope and soil columns, mainly for landslides.
5. Test with archived forecasts instead of actual rain.
6. Measured river levels from the Irrigation Department.

## Before anyone relies on it
- The two sources were recorded differently, and DMC records were read from PDFs automatically. Expect some mistakes, and spot-check before relying on them.
- One point per district is a first version. It cannot say which village or slope is at risk.
- Run it silently through at least one monsoon season and compare it with what happened.
- Show official DMC, NBRO and Department of Meteorology warnings above Nimithi's own, and agree with DMC before sending public alerts. A green result must never read as "safe".
- Open-Meteo's free service is for non-commercial use, and the page must credit Open-Meteo.
