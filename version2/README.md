# Nimithi version 2: stricter tests

These scripts read the version 1 code and data. They do not change the version 1 models, results or web app.

    python version2/year_test.py       about 15 minutes, open version2/results/year_test.html
    python version2/date_check.py      about 5 minutes, open version2/results/date_check.html
    python version2/learning_curves.py about 3 minutes, draws the training curves while it trains
    python version2/landslide_settings.py  about 9 minutes, tests rounds and simpler trees for landslides
    python version2/get_terrain.py     once, downloads height and slope (internet needed)
    python version2/terrain_test.py    about 4 minutes, tests if height and slope help landslides

Run them from the main project folder. The results folder already holds one finished run.

- `common2.py`: year-based split, PR-AUC, Brier score, alert-level scores and 95% ranges
- `year_test.py`: tests the version 1 model on years it was not trained on
- `date_check.py`: checks if disaster dates were recorded a day late

To test another change, edit the inputs or the model in `year_test.py`, and compare the year-block results. Use the 2023-2026 result only at the end, so that it stays a fair test.
