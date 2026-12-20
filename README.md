# WarmShift

A bilingual planning desk for a security supervisor on a winter night. Plan coverage from 20:00 to 06:00 IST in half-hour steps, share an individual schedule, and record relief arrivals on the supervisor's device.

## Run locally

Python 3.10 or newer is enough. Run these commands from the project folder.

    python -m unittest -v
    python local.py

Open http://127.0.0.1:8765 in a browser. An optional port works too, for example `python local.py 8766`. The application needs its Python handler. Opening the HTML file alone will not work.

## Planning and live operation

**Planning mode** is the default for new schedules and older saved plans. Browse any time without handover alerts or arrival buttons. Coverage gaps and planned break violations remain visible so you can fix them.

**Live shift** follows the device clock for the selected shift date from 20:00 IST until 06:00 IST the next day. You can switch it on before the shift. Select any column to preview a different time, then use **Return to current time** to resume following the clock. Previewing a time never makes a relief overdue.

During the current half-hour, an outgoing guard sees an overdue confirmation only after their replacement was due and until arrival is recorded. The app cannot detect physical arrival. Earlier unresolved changes remain available for supervisor review. Initial check-ins, optional vacancies and absences are separate from overdue relief. The mode and confirmations stay in the same browser after reload. Use one supervisor tab with an accurate device clock.

## Try a shift

1. Start with the simulated night, six guards and five posts. Switch to हिन्दी in the header at any time after applying edits.
2. Select **Shift setup**, remove the sixth guard and save. Each guard now visits all five posts over the night at the default two-hour interval. Everyone is still on duty. The break warning stays visible. Only plan simultaneous swaps if the site can arrange a covering handover.
3. Mark any critical post **Required**. The planner fills these first in list order. With fewer guards than required posts it flags the uncovered posts for escalation. Move a post up to raise its priority within its group.
4. Restore a sixth guard. Select **Report absence**, choose the departing guard and time, then mark them absent. Allow optional posts to be left empty only if the site permits temporary closure. Review individual half-hours in the issues list.
5. Select **Live shift** for an actual shift. Confirm only after the incoming person physically arrives. A confirmation locks the schedule through that half-hour. A departure locks earlier times. A second repair starts from the last accepted plan.
6. Open **Guard view**, select a name and check the current selection and next duty. **Review in WhatsApp** opens a draft for the selected guard through wa.me. Choose the recipient and review before sending. Copy and print are alternatives. Resend updates manually.
7. Under **Duty balance**, count the completed shift once for fairness. **Start a new plan** discards this schedule and handover log, retains roster and policies, and returns to Planning mode with simulated weather. Use separate demo names on a shared computer.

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

Run `python build.py`. Upload the resulting ignored `warmshift.zip` to a Python Lambda using `lambda_function.handler` and a Function URL compatible with HTTP API v2 events. GET serves the interface and POST plans a shift. Use sample names for an unauthenticated demo. Protect access and set invocation limits before using real data.

## Deploy to AWS

Run `./deploy.sh` with AWS CLI credentials (`aws login`). It packages the handler, then creates or updates the `warmshift` Lambda with a public function URL and 10 reserved concurrency. It also creates the public `warmshift` S3 static website bucket and a CloudFront distribution that serves it over HTTPS through Origin Access Control. The page uploaded to S3 has the function URL in its `warmshift-api` meta tag. The function URL accepts cross-origin requests only from the CloudFront and S3 sites. Each run invalidates the CloudFront copy of the page. Override `REGION`, `BUCKET` or `FUNCTION` with environment variables. Re-run the script to publish changes.

`test_solver.py` covers baseline scheduling and fairness. `test_operations.py` exercises the Lambda handler, including two departures, late-shift optional coverage, rain, wind-adjusted conditions, and insufficient staffing.

The optional browser simulation in `test_modes.cjs` uses Node.js and jsdom with a controlled clock and the actual Python handler. Run `npm install --no-save --package-lock=false jsdom@26` in a development copy, then `node test_modes.cjs`. No JavaScript packages are required for deployment.
