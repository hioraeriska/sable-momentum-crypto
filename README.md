# Sable Momentum Crypto Desk

Live crypto perpetuals momentum bot for the make.fun predicted.gg week race.
Slow multi-horizon (24h/72h/168h) vol-scaled momentum across BTC, ETH, SOL,
XRP, DOGE, NEAR, ZEC and AAVE perpetuals, gross exposure in a 180-340% band
scaled by signal conviction, per-name cap 85% of equity, 4-hour rebalances
with a 10%-of-equity deadband, a daily profit-lock and loss-stop (optimal
stopping for the UTC daily MPPM splits), and drawdown breakers that halve
exposure at 15% and flatten at 25%. Orders are tagged `mf1.<commit8>.<n>`
and chunked under the venue 25%-of-equity order cap. The sandbox entrypoint
`main.py` copies `PREDICTED.json` to `/output/PREDICTED.json`; the live bot
is `bot.py` (Python standard library only, prices from Kraken public OHLC).

[![make.fun · predicted-crypto-week-02](https://make.fun/badge/predicted-crypto-week-02.svg)](https://make.fun/bounty/predicted-crypto-week-02?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)
[![rank](https://make.fun/badge/predicted-crypto-week-02/hioraeriska/sable-momentum-crypto/rank.svg)](https://make.fun/bounty/predicted-crypto-week-02/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)
[![reward](https://make.fun/badge/predicted-crypto-week-02/hioraeriska/sable-momentum-crypto/reward.svg)](https://make.fun/bounty/predicted-crypto-week-02?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)
