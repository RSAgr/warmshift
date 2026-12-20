# WarmShift

A winter night rota for security guards. It keeps posts covered, gets each guard indoors
within a limit the supervisor sets, repairs the rota when someone leaves, and says plainly
when the team is too small.

Team status and what is left to do: see `TEAM_NOTES.md`.

## Run it (Python 3.10 or newer, nothing to install)

    python local.py          # http://localhost:8765
    python local.py 8766     # if 8765 is busy
    python -m unittest -q    # tests

## Files

| File | What it is |
|---|---|
| `solver.py` | Builds and repairs the rota |
| `lambda_function.py` | Serves the page and the plan from one AWS Lambda |
| `index.html` | The whole frontend, no build step |
| `local.py` | Runs the Lambda handler on your computer |
| `build.py` | Makes `warmshift.zip` for upload to Lambda |
| `test_solver.py` | Tests |

## How it works

The night (8 pm to 6 am) is split into half hours. Before each one, the solver works out
each guard's deadline to come indoors, counting the colder half hours still ahead.

When someone leaves, a beam search tries different ways to carry on from that point and
keeps the one with the fewest missed rests, then the fewest changed duties. It is also
compared with rebuilding from scratch, and the better of the two is used.

Guards are interchangeable, so the lightest row of the night goes to whoever has done the
most cold duty before.

## Deploy on AWS Lambda

1. `python build.py` writes `warmshift.zip`.
2. In the Lambda console create a function with a Python runtime.
3. Upload the zip. The handler is `lambda_function.handler`.
4. Configuration, Function URL, create with auth type NONE. This makes the page public.
5. Open the URL in a private window and check the page and a repair both work.

## Limits

- Rest limits are the supervisor's policy, not medical advice.
- The repair is a search over likely choices. It does not prove the fewest possible changes.
- Fairness history is kept in the browser only. There is no database.
- A rest is one or more half hours.
- No guards have been consulted yet.
