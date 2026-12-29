# Nimithi: early signs of floods and landslides in Sri Lanka

Nimithi (නිමිති, "early signs") is an AI system that asks one question for each of 330 divisions of Sri Lanka, every day: **will a flood or landslide start here in the next three days?** It learns from past disasters and daily weather, and shows the result on a map.

![The web app on 23 May 2017, with yellow and amber flood alerts in the south-west](docs/images/web_map_2017.png)

> **This is a student project, not an official warning.** Most of its alerts are false alarms, and "no alert" does not mean safe. In danger, follow the Disaster Management Centre (call 117) and the NBRO.

**Contents:** [Results](#results-at-a-glance) · [Quick start](#quick-start) · [Web interface](#web-interface) · [How it works](#how-it-works) · [Data](#data) · [Model training](#model-training) · [Learning curves](#learning-curves) · [Test results](#test-results) · [Files](#project-files) · [Limits](#limits) · [Credits](#data-sources-and-credits)

## Results at a glance

| Question | Flood model | Landslide model |
| --- | --- | --- |
| Finds more than a simple rain rule? | Yes, 62% against 40% | Yes, 46% against 30% |
| Works on years it never saw? | Yes, 52% against 39% | Weaker, 36% against 21% |
| Memorises the training data? (AUC gap) | Very little, 0.011 | A little, 0.044 |
| Amber alerts that are right | 14% | 3% |
| **Decision** | **Useful as an early sign** | **Experimental only** |

The first two rows show the share of disaster days found in the riskiest 5% of cases.

## Quick start

You need Python 3.11 or newer. Open a terminal in this folder:

```
python -m pip install -r requirements.txt
python web_app.py
```

Your browser opens `http://127.0.0.1:5000`. The trained models are already in `models_divisions/`, so you can use the app without training. They were saved with scikit-learn 1.9.1. If your version cannot open them, run `python train_divisions.py` once.

| Command | What it does | Time |
| --- | --- | --- |
| `python web_app.py` | Opens the web app | a few seconds |
| `python train_divisions.py` | Trains and tests the final models | about 2 minutes |
| `python train_divisions.py --live` | The same, and draws the learning curves while it trains | about 2 minutes |
| `python predict_divisions.py` | Saves today's risk as CSV and GeoJSON | about 1 minute |
| `python predict_divisions.py --date 2017-05-23` | Replays a past day | a few seconds |
| `python check_data.py` | Checks the disaster and weather data | a few seconds |
| `python data_plots.py` | Draws the data pictures below | a few seconds |
| `python experiments.py` | Runs all experiments and draws the result plots | about 20 minutes |
| `python version2/year_test.py` | Tests the models on years they never saw | about 15 minutes |

## Web interface

The web app has three pages: a **risk map**, a **division dashboard** and the **model results**. It runs on your own computer. Pointing at a division on the map makes it grow and shows its weather and risk.

The pictures below are from the earlier design.

**Replay a past day.** Colours show the alert level, and white dots show where a disaster really started. The page counts how many alerts were right, and says if the model had already learned from that month. Past days work without the internet.

**See today's risk.** The *Today* button downloads the live forecast from Open-Meteo and makes a new prediction. This picture is from 28 December 2026.

![Live prediction for 28 December 2026, with red and amber flood alerts in the east](docs/images/web_today.png)

**Open a division.** Click the map or search for a name (English, Sinhala or Tamil) to see its flood and landslide risk, live weather, 7-day forecast, nearest river gauge, official landslide warning, daily rain and past disasters.

![Details for Ratnapura: amber alert, a 10.7% chance and a chart of daily rain](docs/images/web_division.png)

**Check the model.** The *Model results* page shows the test scores of the models in use.

![The model results page](docs/images/web_results.png)

How it is built:

- `web_app.py` is a small Flask server. It loads the trained models, prepares the 21 inputs and sends the results to the page.
- `frontend/` holds the source of the page: React and TypeScript, built with Vite. It uses Motion for animation, Recharts for the charts and D3 for moving the map.
- `web/ui/` is the built page that the server opens, so you do not need Node.js to run the app. `web/` also holds the division boundaries and the older plain page, which opens only if `web/ui/` is missing.
- To change the page, keep `python web_app.py` running, then in `frontend/` run `npm install` once and `npm run dev`. It opens at `http://localhost:5173`. Run `npm run build` when you are done.
- `live_sources.py` reads the live weather, the river gauges and the official landslide bulletin. These are only shown on the page; the model does not use them.
- The live forecast is kept for 3 hours. If the connection is lost, the app can use it for up to a day.
- After new training, refresh the page and the app uses the new models.
- The server is made for one computer. Do not put it on the public internet as it is.

## How it works

![System overview: training on past data, then daily use with the live forecast](docs/images/system.png)

Nimithi does not forecast the weather. It takes the forecast of national weather centres and learns what that weather meant for each place in the past.

## Data

| Data | Source | Used for |
| --- | --- | --- |
| Past disasters | DesInventar Sri Lanka, and situation reports of the Disaster Management Centre | 4,793 floods and 1,042 landslides, 2003 to 2026 |
| Daily weather | Open-Meteo ERA5 | Rain, hours of rain, temperature and wind at 66 points |
| Division boundaries | Survey Department of Sri Lanka and OCHA | 330 divisions |

A flood that hits 20 divisions is counted 20 times, once for each division.

![Flood and landslide records for each year from 2003 to 2026](results/disasters_per_year.png)

The number of records also depends on how carefully each year was recorded. Records up to 2017 come from DesInventar, 2018 and 2019 use both sources, and later years come from the Disaster Management Centre. Five periods with missing or unclear records are left out of training, including Cyclone Ditwah in late 2025.

![Maps of flood records, landslide records and weather points](results/data_maps.png)

Floods are recorded in every division, most often on the west coast, in the south-west and in the east. Landslides are recorded mainly in the central hills, so the landslide model covers only 14 districts. Each division takes a weighted average of its four nearest weather points. Ten recently created divisions are joined with older ones, so that records match across the years.

**The 21 inputs**

| Group | Number | Inputs |
| --- | --- | --- |
| Past rain | 8 | Rain over 1, 3, 7, 14 and 30 days, wettest day in 7 days, hours of rain, wetness index |
| Expected rain | 3 | Next day, next three days, wettest of those days |
| Temperature and wind | 3 | Highest and lowest temperature, wind gust |
| Season | 2 | Month, written as two circular values |
| Place | 3 | Latitude, longitude, area |
| Past disasters | 2 | Earlier disasters per year in the division and in its district |

To add a disaster, add a row to `data_divisions/division_events.csv`. Copy the `division_id` from `divisions.csv` and set the quality to `good`. Then run `python check_data.py` and train again.

## Model training

There are two models, one for floods and one for landslides. Both use **gradient boosting** (`HistGradientBoostingClassifier` from scikit-learn): 250 small decision trees, where each tree corrects the mistakes of the ones before it.

One row of training data is one division on one day. The answer is 1 if a disaster starts there within the next three days, and 0 if not.

| | Floods | Landslides |
| --- | --- | --- |
| Training rows just before a disaster | 10,005 | 2,020 |
| Tuning rows just before a disaster | 1,756 | 609 |
| Test rows just before a disaster | 1,761 | 363 |

**How the data is divided.** Whole months are chosen at random: 192 to train, 43 to tune and 43 to test. Days of the same flood therefore stay together. Change `SPLIT` in `divisions_common.py` to try another way.

**Settings** (`PARAMS` in `train_divisions.py`)

| Setting | Value | Why |
| --- | --- | --- |
| Trees | 250 | Enough rounds to learn the pattern |
| Learning rate | 0.05 | Each tree makes only a small correction |
| Leaves per tree | 6 | Keeps every tree simple |
| Rows per leaf | at least 800 | Stops the model learning from a few unusual days |
| L2 regularisation | 50 | Makes extreme predictions less likely |
| Inputs tried per split | 40% | Stops a few inputs from controlling every tree |

**Steps in one training run**

1. Prepare the inputs and answers for every division and day.
2. Give the rare disaster rows more weight.
3. Train the trees. More rain or more past disasters can never lower the risk.
4. Correct the chances on the tuning months (calibration).
5. Set the alert levels on the tuning months: yellow for the riskiest 5%, amber for 1% and red for 0.2%. Landslides have no red level, because it was not reliable.
6. Test on the 43 test months and save everything in `models_divisions/`.

Training takes about 2 minutes on a normal laptop and needs about 1.6 GB of memory. If your computer has less, set `SAFE_SHARE = 0.1` in `divisions_common.py`.

`*_with_forecast.joblib` models use all 21 inputs, and the web app uses these. `*_past_only.joblib` models leave out the expected rain.

## Learning curves

| Floods | Landslides |
| --- | --- |
| ![Flood learning curve](results/learning_curve_flood.png) | ![Landslide learning curve](results/learning_curve_landslide.png) |

The grey line is the error on the training months, and the blue line is the error on months that the model does not learn from. Both fall and then stay level. If the blue line went up again, the model would be memorising. The scale of the two charts is different.

Smaller trees fixed the overfitting of the first version. The gap is the training AUC minus the test AUC.

| Model | First version | Final version |
| --- | --- | --- |
| Floods | 0.048 | 0.011 |
| Landslides | 0.103 | 0.044 |

## Test results

All results come from the 43 test months, unless the table says something else.

| Measure | Floods | Landslides |
| --- | --- | --- |
| Found in the riskiest 5%: our model / rain rule | 62% / 40% | 46% / 30% |
| PR-AUC: our model / rain rule | 0.092 / 0.041 | 0.016 / 0.012 |
| AUC: training / test | 0.927 / 0.916 | 0.924 / 0.880 |
| MAE / RMSE | 0.008 / 0.068 | 0.004 / 0.040 |
| R² | 0.048 | −0.010 |

Do not use accuracy here. The flood model is 98.9% accurate, but always saying "safe" would give 99.5% and warn nobody.

**Alert levels for floods**

| Level or higher | Alerts that were right | Flood days caught |
| --- | --- | --- |
| Yellow | 7% | 51% |
| Amber | 14% | 24% |
| Red | 17% | 9% |

The shares are set in `ALERT_SHARE` in `divisions_common.py`. A stricter level gives fewer false alarms but misses more floods. The pictures show the same flood results in more detail.

| Confusion matrix, amber level | Precision-recall curve |
| --- | --- |
| ![Confusion matrix](results/confusion_matrix.png) | ![Precision-recall curve](results/precision_recall.png) |

**Which inputs matter most?** Expected rain comes first. Without it, the flood model finds 45% of flood days in place of 62%.

<img src="results/input_importance.png" alt="Bar chart of the six most useful inputs for floods" width="560">

**Other AI methods, floods**

| Method | Found in the riskiest 5% | PR-AUC | AUC: training / test |
| --- | --- | --- | --- |
| Rain rule (no AI) | 40% | 0.041 | |
| Logistic regression | 54% | 0.063 | 0.886 / 0.900 |
| Random forest | 57% | 0.080 | 0.977 / 0.908 |
| **Gradient boosting (used)** | **62%** | **0.092** | **0.927 / 0.916** |

**A stricter test: years the model never saw** (`version2/`)

| Test | Our model (95% range) | Rain rule |
| --- | --- | --- |
| Floods, trained to 2020 and tested on 2023 to 2026 | 59% (46% to 73%) | 44% |
| Floods, each block of years in turn | 52% (47% to 57%) | 39% |
| Landslides, trained to 2020 and tested on 2023 to 2026 | 62% (49% to 76%), only 117 landslide days | 42% |
| Landslides, each block of years in turn | 36% (28% to 43%) | 21% |

**What did not help the landslide model:** fewer rounds, simpler trees, five-day rain, height and slope, and moving the recorded dates. It needs exact landslide places and more records.

All numbers are also in the notebook [`Nimithi_Results.ipynb`](Nimithi_Results.ipynb).

## Project files

| File or folder | Purpose |
| --- | --- |
| `web_app.py`, `live_sources.py`, `web/` | The web app server and the built page |
| `frontend/` | React source code of the page |
| `train_divisions.py`, `divisions_common.py` | Training, inputs, answers and data split |
| `live_curves.py` | Learning curves while training |
| `predict_divisions.py` | Predictions as files |
| `models_divisions/` | The trained models and their test results |
| `data_divisions/` | Disasters, divisions and weather |
| `check_data.py`, `data_plots.py` | Data checks and data pictures |
| `experiments.py`, `results/` | Experiments and plots |
| `evaluate_divisions.py` | Makes `training_report.html`, a longer training report |
| `version2/` | Tests on years the model never saw, and terrain tests |
| `Nimithi_Results.ipynb` | All results in one notebook |
| `docs/DISTRICT_VERSION.md` | Guide to the older version for 25 districts (`step0` to `step4`, `demo.py`) |

`training_data_divisions.csv` is not needed for training. It is a table for use in other tools, and `python train_divisions.py --csv` makes it again. It holds every disaster day and 1 in 10 safe days, so use its `weight` column as the sample weight.

## Limits

- The tests use rain that really fell in place of a forecast, so live results will be lower.
- Most alerts are false alarms, even at the red level.
- The weather points are about 28 km apart and can miss heavy local rain.
- There are no river levels, and no exact landslide places.
- Some disasters were never recorded, or have unclear dates.
- Landslide chances above about 2% cannot be trusted, so the app shows them only as "over 2%".

**Next steps:** rain gauges, river levels, exact landslide places from the NBRO, a test with saved forecasts, and a silent trial through one monsoon season.

## Data sources and credits

- Disasters: [DesInventar](https://www.desinventar.net), and Disaster Management Centre reports through [nuuuwan/lk_dmc](https://github.com/nuuuwan/lk_dmc)
- Weather: [Open-Meteo](https://open-meteo.com) (CC BY 4.0), with past data through [X-355/lanka-weather](https://github.com/X-355/lanka-weather) (MIT). The free Open-Meteo service is for non-commercial use.
- Shown live in the web app: river levels from the Irrigation Department and landslide warnings from the Disaster Management Centre
- Boundaries: Survey Department of Sri Lanka and OCHA (CC BY-IGO)
- Height and slope, tested only: [Terrain Tiles](https://registry.opendata.aws/terrain-tiles)
- Web page: [React](https://react.dev), [Motion](https://motion.dev), [Recharts](https://recharts.org) (MIT), [D3](https://d3js.org) and [Lucide](https://lucide.dev) icons (ISC). The older page uses [Leaflet](https://leafletjs.com) (BSD-2)

An AI assistant, Claude, helped with the code, the data preparation, the tests, the web app and this guide.
