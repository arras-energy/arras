"""Make the players that replace gridlabd schedules in the ported autotests

`arras` does not evaluate GLM schedules (#29), so the autotests that use
them play the schedule's values instead. This script writes, from the
schedules of `test_parking.glm` and `test_ceus.glm`:

- `parking_load.player`: `parking_load*10` (the parking's
  `charger_active`) for 2020;
- `tou_prices.player`: `tou_prices` (the tariff's `energy_price`) for
  2018.

Each line is a change of value, at local time with the zone abbreviation.
The parking's changes are written a second early: `parking` reads
`charger_active` at precommit, before the player's sync at the same time,
whereas gridlabd's schedule transform has set it by then.
A cron entry `MINUTE HOUR DAY MONTH WEEKDAY VALUE` matches the hours,
days of the month, and weekdays of its ranges (a range `a-b` with `a > b` wraps around); the
first matching entry gives the value, else it is 0, as in gridlabd.

Run it in this folder: `python3 make_players.py`.
"""

import datetime
import zoneinfo

ZONE = zoneinfo.ZoneInfo("America/Los_Angeles")

PARKING = [((21, 4), (1, 5), 0.1), ((5, 5), (1, 5), 0.2), ((6, 6), (1, 5), 0.5), ((7, 7), (1, 5), 0.8),
    ((8, 17), (1, 5), 0.9), ((18, 18), (1, 5), 0.8), ((19, 19), (1, 5), 0.5), ((20, 20), (1, 5), 0.2),
    ((17, 6), (6, 0), 0.1), ((7, 16), (6, 0), 0.2)]
"""`parking_load` entries: hours, weekdays (0 Sunday), value"""

TOU = [((8, 17), None, 0.25, (1, 5)), ((18, 7), None, 0.15, (6, 0))]
"""`tou_prices` entries: hours, no weekdays, value, days of the month (the
schedule's third field, which `test_ceus.glm` uses; `6-0` wraps from the
6th to the end of the month)"""

def _within(x:int, span:tuple[int,int], size:int) -> bool:
    start, stop = span
    return start <= x <= stop if start <= stop else (x >= start or x <= stop) and x < size

def value(entries:list, when:datetime.datetime) -> float:
    """Value of a schedule at a local time"""
    day = (when.weekday() + 1) % 7
    for hours, days, result, *dom in entries:
        if not _within(when.hour, hours, 24):
            continue
        if days is not None and not _within(day, days, 7):
            continue
        if dom and not _within(when.day, dom[0], 32):
            continue
        return result
    return 0.0

def write(file:str, entries:list, year:int, scale:float, lead:int=0) -> None:
    """Write the changes of a schedule over a year, `lead` seconds early
    (the first value is written at the start of the year)"""
    t = datetime.datetime(year, 1, 1, tzinfo=ZONE).astimezone(datetime.timezone.utc)
    stop = datetime.datetime(year + 1, 1, 1, 1, tzinfo=ZONE).astimezone(datetime.timezone.utc)
    last = None
    with open(file, "w", encoding="utf-8") as fh:
        while t <= stop:
            local = t.astimezone(ZONE)
            x = round(value(entries, local)*scale, 6)
            if x != last:
                when = local if last is None else (t - datetime.timedelta(seconds=lead)).astimezone(ZONE)
                fh.write(f"{when.strftime('%Y-%m-%d %H:%M:%S %Z')},{x:g}\n")
                last = x
            t += datetime.timedelta(hours=1)

if __name__ == "__main__":
    write("parking_load.player", PARKING, 2020, 10, lead=1)
    write("tou_prices.player", TOU, 2018, 1)
