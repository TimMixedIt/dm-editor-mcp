"""The settings of the roundtrip file m283 (library) / m284 (re-saved by DM Editor 2.0.0), shared by test_eq_rest."""

SLOTS = [{"slot": 1, "module": "8BandPEQ"}, {"slot": 2, "module": "Flex15GEQ"}, {"slot": 3, "module": "31BandGEQ"}]
CHANNEL = [{"kind": "hpf", "channel": 1, "on": True, "freq_hz": 100.0, "slope_db_oct": 24},
           {"kind": "lpf", "channel": 1, "on": True, "freq_hz": 12500.0, "slope_db_oct": 6},
           {"kind": "hpf", "channel": 1, "bank": "B", "on": True, "freq_hz": 120.0, "slope_db_oct": 18},
           {"kind": "hpf", "channel": 3, "on": True, "freq_hz": 90.0, "slope_db_oct": 6}]
BUS = {"bus": [{"kind": "hpf", "bus": 1, "on": True, "freq_hz": 70.0, "slope_db_oct": 18},
               {"kind": "lpf", "bus": 1, "on": True, "freq_hz": 9000.0, "slope_db_oct": 6}],
       "matrix": [{"kind": "hpf", "matrix": 1, "on": True, "freq_hz": 60.0, "slope_db_oct": 24}],
       "stereo": [{"kind": "lpf", "stereo": 1, "on": True, "freq_hz": 15000.0, "slope_db_oct": 6}]}
RACK = [{"slot": 1, "kind": "peq_notch", "notch": "A", "on": True, "freq_hz": 125.0, "q": 20.0},
        {"slot": 1, "kind": "peq_notch", "notch": "D", "on": True, "freq_hz": 4000.0, "q": 63.0},
        {"slot": 1, "kind": "peq_shelf", "shelf": "low", "on": True, "q": 0.7},
        {"slot": 1, "kind": "peq_shelf", "shelf": "high", "on": True, "q": 10.0},
        {"slot": 1, "kind": "hpf", "on": True, "freq_hz": 80.0, "slope_db_oct": 24},
        {"slot": 1, "kind": "lpf", "on": True, "freq_hz": 14000.0, "slope_db_oct": 6},
        {"slot": 1, "side": "B", "kind": "hpf", "on": True, "freq_hz": 50.0, "slope_db_oct": 18},
        {"slot": 2, "kind": "geq_limit", "limit_db": 12},
        *[{"slot": 2, "kind": "geq_band", "band": band, "gain_db": -12.0 if band % 2 else 12.0} for band in range(1, 16)],
        {"slot": 2, "side": "B", "kind": "geq_limit", "limit_db": -24},
        {"slot": 2, "side": "B", "kind": "geq_band", "band": 5, "gain_db": -24.0},
        {"slot": 2, "side": "B", "kind": "geq_band", "band": 31, "gain_db": -3.0},
        {"slot": 3, "kind": "geq_limit", "limit_db": 6},
        {"slot": 3, "kind": "geq_band", "band": 1, "gain_db": 6.0},
        {"slot": 3, "kind": "geq_band", "band": 17, "gain_db": -6.0}]
