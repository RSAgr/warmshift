# WarmShift

A bilingual planning desk for a security supervisor on a winter night. Plan coverage from 20:00 to 06:00 IST in half-hour steps, share an individual schedule, and record relief arrivals on the supervisor's device.

## Run locally

Python 3.10 or newer is enough. Run these commands from the project folder.

    python -m unittest -v
    python local.py

Open http://127.0.0.1:8765 in a browser. An optional port works too, for example `python local.py 8766`. The application needs its Python handler. Opening the HTML file alone will not work.

## Try a shift

1. Start with the simulated night, six guards and five posts. Switch to हिन्दी in the header at any time after applying edits.
2. Select **Setup**, remove the sixth guard and apply. Each guard now visits all five posts over the night at the default two-hour interval. Everyone is still on duty. The break warning stays visible. Only plan simultaneous swaps if the site can arrange a covering handover.
3. Mark any critical post **Required**. The planner fills these first in list order. With fewer guards than required posts it flags the uncovered posts for escalation. Move a post up to raise its priority within its group.
4. Restore a sixth guard. Select midnight, choose a departing guard and mark them away. Compare the coverage and break alerts. Choose **Allow optional gaps** only if the site permits temporary closure. Review individual half-hours in the issues list.
5. At a handover, confirm only after the incoming person physically arrives. A confirmation locks the schedule through that half-hour. A departure locks earlier times. A second repair starts from the last accepted plan. Moving the time selector alone is a preview.
6. Open **Guard view**, select a name and check the current selection and next duty. **Review in WhatsApp** opens a draft for the selected guard through wa.me. Choose the recipient and review before sending. Copy and print are alternatives. Resend updates manually.
7. Count the completed shift once for fairness. **Start a new plan** discards this schedule and handover log, retains roster and policies, and returns to simulation. Use separate demo names on a shared computer.

## Weather and site policy

- Simulations include a low temperature, an optional feels-like adjustment and rain. The adjustment is a scenario input.
- **Use forecast** requests the chosen city's hourly data from [Open-Meteo](https://open-meteo.com/en/docs). Temperatures and 10 m wind are sampled hourly. Feels-like includes wind chill, humidity and solar radiation. Rain plus showers use the total ending at the next hour. The same conditions apply to both half-hours. A failed request leaves the existing plan in place.
- The lower of air and feels-like temperature triggers cold rules below the configured threshold. Wet conditions also trigger them when enabled. The defaults are demonstration values. Use site-approved limits and make actual warm relief available.
- Every assignment, including sheltered duty, contributes to continuous work. Only a genuine indoor break resets the timer for an active guard. The system assumes a warm room is available. It cannot verify actual rest, travel time, physical presence, post qualifications or safety.

## How it works

`solver.py` staggers available relief, prioritizing the longest continuous duties. If everyone is needed, the supervisor can enable timed swaps between posts of different exposure. A bounded search compares repairs by half-hours over the limit, uncovered posts and changed duties. It also considers a regular rotation from the same locked history. This is a heuristic, with no optimality guarantee.

Each assigned half-hour counts 1–3 exposure points, doubled under cold rules. Higher prior loads receive lighter planned rows where possible. The weekly preview assumes identical weather, full attendance and an empty starting history.

`index.html` contains the responsive desk and guard view. Plans, names, confirmations and fairness history are stored in this browser on this origin. Use one supervisor tab. There are no accounts, cross-device synchronization or automatic notifications. The guard view is a display filter, not access control. The handler receives the roster and duties on each planning request. The weather service receives city coordinates. WhatsApp receives the selected schedule when its link is opened.

## Package for Lambda

Run `python build.py`. Upload the resulting ignored `warmshift.zip` to a Python Lambda using `lambda_function.handler` and a Function URL compatible with HTTP API v2 events. GET serves the interface and POST plans a shift. Use sample names for an unauthenticated demo. Protect access and set invocation limits before using real data. Deployment is separate from building the package.

`test_solver.py` covers baseline scheduling and fairness. `test_operations.py` exercises the Lambda handler, including two departures, late-shift optional coverage, rain, wind-adjusted conditions, and insufficient staffing.
