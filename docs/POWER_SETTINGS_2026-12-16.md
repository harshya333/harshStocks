# Laptop power settings changed 16 Dec 2026 (owner: "Change it for me")

Why: the Windows System log shows the laptop entering Modern Standby on every weekday 25 Nov - 16 Dec, which stops the
recorder and the forward tests. Event 506 reasons: 15 = lid closed (the daily 14:13-14:39 gaps, usually right after the
charger was unplugged), 12 = idle timeout on the lock screen (16 Dec 04:25 -> asleep until 10:47; the market start was lost).

| Setting (Balanced scheme) | Before | After |
|---|---|---|
| Lid close action (LIDACTION), plugged in / battery | 1 = Sleep / 1 = Sleep | 0 = Do nothing / 0 = Do nothing |
| Turn off display when locked (VIDEOCONLOCK), plugged in / battery | 30 s / 30 s | 0 = never / never |
| Sleep after, display off after | never (already, since 24 Nov) | unchanged |

Restore the old values (PowerShell):
    powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 1
    powercfg /setdcvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 1
    powercfg /setacvalueindex SCHEME_CURRENT SUB_VIDEO VIDEOCONLOCK 30
    powercfg /setdcvalueindex SCHEME_CURRENT SUB_VIDEO VIDEOCONLOCK 30
    powercfg /setactive SCHEME_CURRENT

Care: with the lid closed the laptop now keeps running; do not put it in a bag while it runs (heat), and on battery it
drains faster. Recording also needs Wi-Fi / internet: if the laptop is carried away, data still stops.
