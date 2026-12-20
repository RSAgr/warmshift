# WarmShift: team notes

## The idea

Guards work long winter nights outdoors. A supervisor enters guards, posts and rest rules.
WarmShift makes the night's rota, and when someone leaves it repairs the rota and says
honestly what can no longer be done.

## Where we are

Done: solver, repair, screen, forecast, fairness across nights, tests, Lambda package.

Not done:
1. Deploy to AWS Lambda (steps in `README.md`). **Required to win a prize.**
2. Public GitHub repo. Its history must match the event dates.
3. Talk to two or three guards and a supervisor.
4. Video, writeup, submission.

## Winter Hacks rules that matter

Check these yourself: https://www.wemakedevs.org/aws/winter/rules

- Submissions close at midnight IST on Sunday 20 December 2026. Aim for the evening.
- Teams of 1 to 4, one submission. Each member registers and verifies on AWS Builder Center.
- Submit: public repo, video up to 3 minutes on YouTube (public or unlisted), short writeup.
- The video must show AWS in use.
- The writeup must list AI coding tools used. So far: Claude Code. Add any others.
- Judged on idea and impact, AWS use, design and usability, execution, and the video.

## Questions for guards

1. How long is your night shift, and can you leave your post?
2. Who covers when you take a break or someone is absent?
3. Which post is the coldest, and who usually gets it?
4. Who makes the rota, and would they change it?

Use only what they actually say. If nobody can ever relieve a guard, tell the rest of the team.

## Video outline (under 3 minutes)

1. The problem, with anything real a guard told us.
2. The rota: posts, rest, temperature slider (say it is simulated).
3. A guard leaves. Show the red warning: someone misses rest.
4. Tick "leave the last post empty". Show the trade-off and how few duties changed.
5. "Show a week" for fairness.
6. The Lambda function and its URL in the AWS console.

## Do not claim

- That it prevents illness.
- That it moves the fewest possible guards.
- That guards asked for it, unless they did.
