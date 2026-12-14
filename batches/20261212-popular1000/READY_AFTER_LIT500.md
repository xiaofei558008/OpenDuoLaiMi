# Popular 1000 — ready after literary 500 finishes

## Status
- Research summary: /workspace/music-pipeline-20261212-popular1000/popular_songs_summary.json and .csv
- Style distribution: style_distribution.json / style_distribution.md
- Draft jobs: jobs/jobs.popular1000.json (1000 songs)
- Generation of this batch has **NOT** started (literary 500 still running / must finish first).
- Hold flag must remain until literary 500 publish completes and operator decides next step.

## After literary 500 completes
1. Keep AutoDL westc machine if reusing the same GPU session (do not use westd).
2. Do **not** remove hold_shutdown.flag until popular1000 generate+publish plan is attached OR explicit shutdown is desired.
3. Point pipeline jobs file to jobs.popular1000.json and use a new generate out dir (e.g. out_popular1000).
4. Prepare bright covers for all 1000 ids before publish.
5. Ensure new ids (*_401+) do not collide with any late literary publishes (literary used *_201+; observed max <=314).
6. Start generation on the single GPU pipeline (encode-overlap OK); do not launch a second full model replica unless VRAM re-validated.
7. Publish to opendoremi + openduolaimi; stage-name credits only; no AI labels; Opus default.
8. When fully online, shut down only AutoDL and send one DingTalk message.

## Research shortfall note
Collected 1000 verified distinct popular songs (target 1000). Chinese platform public pages provided far fewer rows than Spotify/YouTube/Billboard; CN titles were prioritized when verified. No invented ranks/playcounts.
