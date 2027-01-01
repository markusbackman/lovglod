"""Lägena testerna går igenom, med det matchljus varje läge ska ritas med."""

# läge → #mood <ledning> <intensitet> <tryck> innan det ritas
MODES = {
    "boot": None, "portal": None, "portal_retry": None, "connecting": None,
    "working": None, "standby": None, "live": "0 0 0", "goal": None, "victory": None,
    "updating": None, "error": None, "intermission": "0 0 0", "overtime": "0 0 40",
    "dance": None, "walkon_blocks": None, "walkon_line": None, "countdown": None,
    "welcome": None,
}
# Slutspurtens tre varianter, som egna fall.
LIVE_VARIANTS = {"live_lika": "0 230 0", "live_leder": "1 230 30", "live_under": "-1 230 -30"}

ALL = {**{m: (m, mood) for m, mood in MODES.items()},
       **{k: ("live", mood) for k, mood in LIVE_VARIANTS.items()}}

# Lägen som får vara helt svarta en stund (andas, pulsar eller fylls upp).
MAY_BE_DARK = {"boot", "error", "portal", "portal_retry", "intermission", "welcome"}
