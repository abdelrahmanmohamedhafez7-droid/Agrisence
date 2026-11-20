"""Prints a summary of simulations 6 and 7.   Run: python3 run_simulations.py

Simulation results prove software behaviour inside the declared assumptions
only. The greenhouse and the pot must still be measured and calibrated after
installation (plan, page 7/8 "حد النتيجة").
"""
import sim_greenhouse as sg
import sim_irrigation as si
from dataclasses import replace


def greenhouse_table():
    print("\n== Simulation 6: greenhouse (rules vs simple thermostat) ==")
    print(f"{'scenario':20s}{'ctrl':11s}{'T ok%':>7s}{'RH ok%':>8s}{'T>hi deg.min':>14s}"
          f"{'fan sw':>8s}{'vent mv':>8s}{'kWh':>6s}{'DLI':>6s}{'lamp h':>7s}  alerts")
    for name, sc in sg.scenario_library().items():
        for ctl in ("thermostat", "rules"):
            if ctl == "thermostat" and sc.has_lamp:
                continue                      # the baseline has no lamp logic
            r = sg.run_scenario(sc, ctl, record_log=False)
            al = sorted({c.split(":")[-1] for _, c in r["alerts"]})
            print(f"{name:20s}{ctl:11s}{r['pct_in_temp_range']:7.1f}"
                  f"{r['pct_in_rh_range']:8.1f}{r['temp_above_degmin']:14.0f}"
                  f"{r['fan_switches']:8d}{r['vent_moves']:8d}"
                  f"{r['fan_kwh']:6.2f}{r['true_dli_mol']:6.1f}"
                  f"{r['lamp_hours']:7.1f}  {','.join(al)}")


def forecast_effect():
    print("\n== Does a forecast change the outcome? (stand-in forecaster) ==")
    sc = sg.scenario_library()["weather_change"]
    a = sg.run_scenario(sc, "rules")
    b = sg.run_scenario(sc, "rules", forecaster=sg.demo_forecaster())
    same = [e["applied"] for e in a["log"]] == [e["applied"] for e in b["log"]]
    print(f"commands identical: {same}; early warnings: {b['early_warnings']}; "
          f"excursions {b['excursions']}, warned in advance {b['warned_excursions']}")
    print("By design the forecast only adds early-warning reasons (Rule 3 never "
          "turns it into a command), so control quality cannot improve through it.")


def assumption_range():
    print("\n== Assumption range (hot_humid_day, rules): T above band, deg.min ==")
    sc = sg.scenario_library()["hot_humid_day"]
    for label, kw in (("par_per_wm2", "par_per_wm2"), ("tau_sol", "tau_sol"),
                      ("f_et", "f_et"), ("vent_flow_m3_s", "vent_flow_m3_s")):
        base = getattr(sc.params, kw)
        out = []
        for k in (0.8, 1.0, 1.2):
            r = sg.run_scenario(replace(sc, params=replace(sc.params, **{kw: base * k})),
                                "rules", record_log=False)
            out.append(f"{base * k:.3g}->{r['temp_above_degmin']:.0f}")
        print(f"  {label:15s} " + "  ".join(out))


def irrigation_table():
    print("\n== Simulation 7: pot irrigation ==")
    print(f"{'scenario':24s}{'pumped':>8s}{'to soil':>8s}{'doses':>6s}{'min%':>6s}"
          f"{'max%':>6s}{'<start min':>11s}{'recover min':>12s}  safety stops")
    for name, sc in si.scenario_library().items():
        r = si.run_scenario(sc)
        rec = ",".join("never" if x is None else f"{x/60:.0f}" for x in r["recovery_s"]) or "-"
        stops = ", ".join(f"{t/3600:.1f}h {c}" for t, c in r["alerts"][:3])
        print(f"{name:24s}{r['water_pumped_ml']:8.0f}{r['water_to_soil_ml']:8.0f}"
              f"{r['n_doses']:6d}{r['min_theta']:6.0f}{r['max_theta']:6.0f}"
              f"{r['below_start_min']:11.0f}{rec:>12s}  {stops}")


def setting_sensitivity():
    print("\n== Settings sensitivity: false 'no_response' alarms over 8 noise seeds ==")
    for name in ("nominal_day", "clogged_hose", "dense_medium", "dense_medium_short_wait"):
        sc = si.scenario_library()[name]
        n = sum(si.run_scenario(sc, seed=s)["latched"] for s in range(8))
        print(f"  {name:24s} latched in {n}/8 runs")


if __name__ == "__main__":
    greenhouse_table()
    forecast_effect()
    assumption_range()
    irrigation_table()
    setting_sensitivity()
