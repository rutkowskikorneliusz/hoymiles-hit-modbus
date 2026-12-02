#!/usr/bin/env python3
"""
Strefy i cena poboru dla taryf G11, G12, G12w i G13.

Strefy:
  * G11   jedna strefa całodobowa
  * G12   strefa nocna (tańsza) w godzinach `offpeak_hours`, reszta doby to dzienna;
          domyślnie 13-15 i 22-6 (Enea Operator), godziny różnią się między OSD
  * G12w  dni robocze: strefa pozaszczytowa w godzinach `offpeak_hours` (domyślnie
          21-6, Enea Operator), reszta szczyt; soboty, niedziele i święta ustawowe
          w całości pozaszczytowe
  * G13   szczyt przedpołudniowy  dni robocze 7:00-13:00, cały rok
          szczyt popołudniowy     dni robocze 19:00-22:00 (1 IV - 30 IX)
                                  dni robocze 16:00-21:00 (1 X - 31 III)
          pozostałe godziny       reszta dni roboczych oraz całe soboty, niedziele
                                  i święta ustawowe

Ceny podaje się jako sumę składników ZMIENNYCH netto za kWh z faktury
(energia czynna z akcyzą + składnik zmienny sieciowy + jakościowa + OZE + kogeneracyjna);
skrypt dolicza VAT. Opłaty stałe miesięczne (handlowa, mocowa, abonament,
przesyłowa stała) nie zależą od zużycia i nie wchodzą w cenę za kWh.

`python3 tariff.py` uruchamia self-check stref.
"""

import datetime as dt

TARIFFS = ("G11", "G12", "G12w", "G13")

ZONE_FLAT = "calodobowa"
ZONE_PEAK = "szczyt"
ZONE_MORNING = "szczyt_przedpoludniowy"
ZONE_EVENING = "szczyt_popoludniowy"
ZONE_OFFPEAK = "pozaszczyt"

ZONE_LABELS = {
    "G11": {ZONE_FLAT: "Całodobowa"},
    "G12": {ZONE_PEAK: "Strefa dzienna", ZONE_OFFPEAK: "Strefa nocna"},
    "G12w": {ZONE_PEAK: "Strefa szczytowa", ZONE_OFFPEAK: "Strefa pozaszczytowa"},
    "G13": {ZONE_MORNING: "Szczyt przedpołudniowy", ZONE_EVENING: "Szczyt popołudniowy",
            ZONE_OFFPEAK: "Pozostałe godziny"},
}

# klucz stanu z ceną strefy (encje price_* w HA)
PRICE_KEYS = {
    ZONE_PEAK: "price_peak",
    ZONE_MORNING: "price_morning_peak",
    ZONE_EVENING: "price_evening_peak",
    ZONE_OFFPEAK: "price_offpeak",
}

# zł/kWh netto: energia czynna + skł. zmienny sieciowy + jakościowa + OZE + kogeneracyjna.
# Wartości domyślne do sprawdzenia z fakturą -- wpisz swoje stawki w opcjach dodatku.
#
# G11/G12/G12w: ENEA 2026 (stan na 02.12.2026):
#   energia: taryfa Enea S.A. dla grupy G, decyzja URE DRE.WRE.4211.51.8.2025.TG z 17.12.2025
#            (od 01.01.2026; zmiana z 17.11.2026 nie ruszyła cen za kWh), bez akcyzy -> + akcyza 0.0050
#   dystrybucja: taryfa Enea Operator, decyzja URE DRE.WRE.4211.52.11.2025.TG z 17.12.2025, pkt 7.2
#   jakościowa 0.0332 (od 01.02.2026), OZE 0.0073, kogeneracyjna 0.0030 (pkt 7.7-7.9)
ENEA_COMMON = 0.0050 + 0.0332 + 0.0073 + 0.0030   # akcyza + jakościowa + OZE + kogeneracyjna = 0.0485
DEFAULT_PRICES_NET = {
    "G11": {ZONE_FLAT: 0.4980 + 0.2456 + ENEA_COMMON},                                        # 0.7921
    "G12": {ZONE_PEAK: 0.5779 + 0.2779 + ENEA_COMMON, ZONE_OFFPEAK: 0.3369 + 0.0913 + ENEA_COMMON},   # 0.9043 / 0.4767
    "G12w": {ZONE_PEAK: 0.6518 + 0.2702 + ENEA_COMMON, ZONE_OFFPEAK: 0.3465 + 0.0813 + ENEA_COMMON},  # 0.9705 / 0.4763
    # Enea nie ma G13 dla gospodarstw (tylko G13active) -- zostaje przykład TAURON,
    # cennik EE_GD GSC Int Eko_NowaEnergia (2026)
    "G13": {
        ZONE_MORNING: 0.46980 + 0.22030 + 0.03320 + 0.00730 + 0.00300,   # 0.73360
        ZONE_EVENING: 0.77970 + 0.38980 + 0.03320 + 0.00730 + 0.00300,   # 1.21300
        ZONE_OFFPEAK: 0.42420 + 0.03920 + 0.03320 + 0.00730 + 0.00300,   # 0.50690
    },
}
DEFAULT_TARIFF = "G11"
DEFAULT_OFFPEAK_HOURS = {"G12": "13-15,22-6", "G12w": "21-6"}
DEFAULT_VAT_PCT = 23.0


def easter_sunday(year):
    """Wielkanoc (algorytm Meeusa/Jonesa/Butchera, kalendarz gregoriański)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return dt.date(year, month, day + 1)


def polish_holidays(year):
    """Dni ustawowo wolne od pracy w Polsce."""
    easter = easter_sunday(year)
    fixed = [(1, 1), (1, 6), (5, 1), (5, 3), (8, 15), (11, 1), (11, 11), (12, 24), (12, 25), (12, 26)]
    days = {dt.date(year, m, d) for m, d in fixed}
    days |= {easter, easter + dt.timedelta(days=1),            # Wielkanoc, Poniedziałek Wielkanocny
             easter + dt.timedelta(days=49),                   # Zielone Świątki
             easter + dt.timedelta(days=60)}                   # Boże Ciało
    if year < 2025:
        days.discard(dt.date(year, 12, 24))                   # Wigilia wolna dopiero od 2025
    return days


def is_working_day(day):
    return day.weekday() < 5 and day not in polish_holidays(day.year)


def parse_hours(spec):
    """'13-15,22-6' -> {13, 14, 22, 23, 0, 1, ..., 5} (pełne godziny, zakres może przejść przez północ)."""
    hours = set()
    for part in spec.replace(" ", "").split(","):
        if not part:
            continue
        start, end = (int(x) % 24 for x in part.split("-"))
        h = start
        while h != end:
            hours.add(h)
            h = (h + 1) % 24
    return frozenset(hours)


def zone_at(when, tariff="G13", offpeak_hours=None):
    """Strefa taryfy dla lokalnego `datetime`."""
    if tariff == "G11":
        return ZONE_FLAT
    if tariff in ("G12", "G12w"):
        if offpeak_hours is None:
            offpeak_hours = parse_hours(DEFAULT_OFFPEAK_HOURS[tariff])
        if tariff == "G12w" and not is_working_day(when.date()):
            return ZONE_OFFPEAK
        return ZONE_OFFPEAK if when.hour in offpeak_hours else ZONE_PEAK
    if not is_working_day(when.date()):
        return ZONE_OFFPEAK
    h = when.hour
    if 7 <= h < 13:
        return ZONE_MORNING
    summer = 4 <= when.month <= 9
    if (summer and 19 <= h < 22) or (not summer and 16 <= h < 21):
        return ZONE_EVENING
    return ZONE_OFFPEAK


class Tariff:
    def __init__(self, name=DEFAULT_TARIFF, prices_net=None, vat_pct=DEFAULT_VAT_PCT,
                 offpeak_hours=None):
        if name not in TARIFFS:
            raise ValueError(f"nieznana taryfa {name!r}, dozwolone: {', '.join(TARIFFS)}")
        self.name = name
        self.labels = ZONE_LABELS[name]
        self.prices_net = dict(DEFAULT_PRICES_NET[name])
        if prices_net:
            self.prices_net.update({k: float(v) for k, v in prices_net.items() if v is not None})
        self.vat = 1 + float(vat_pct) / 100
        self.offpeak_hours = parse_hours(offpeak_hours or DEFAULT_OFFPEAK_HOURS.get(name, ""))

    def zone_at(self, when):
        return zone_at(when, self.name, self.offpeak_hours)

    def next_zone_change(self, when):
        """Najbliższy moment zmiany strefy (do sensora 'do kiedy ta cena'); G11: None."""
        zone = self.zone_at(when)
        probe = when.replace(minute=0, second=0, microsecond=0)
        for _ in range(24 * 8):
            probe += dt.timedelta(hours=1)
            if self.zone_at(probe) != zone:
                return probe
        return None

    def gross(self, zone):
        return round(self.prices_net[zone] * self.vat, 4)

    def describe(self):
        return ", ".join(f"{self.labels[z]} {self.gross(z):.3f}" for z in self.labels)

    def state(self, when=None):
        when = when or dt.datetime.now().astimezone()
        zone = self.zone_at(when)
        change = self.next_zone_change(when)
        out = {
            "tariff_name": self.name,
            "tariff_zone": zone,
            "tariff_zone_label": self.labels[zone],
            "import_price": self.gross(zone),
            "import_price_net": round(self.prices_net[zone], 4),
            "tariff_zone_until": change.isoformat(timespec="minutes") if change else None,
        }
        out.update({PRICE_KEYS[z]: self.gross(z) for z in self.labels if z in PRICE_KEYS})
        return out


if __name__ == "__main__":
    wed, sat = dt.date(2026, 7, 1), dt.date(2026, 7, 4)          # środa (lato), sobota
    holiday = dt.date(2026, 11, 11)                                # środa, Święto Niepodległości
    winter = dt.date(2026, 1, 7)                                   # środa (zima)
    at = lambda d, h: dt.datetime.combine(d, dt.time(h, 30))       # noqa: E731

    assert {zone_at(at(wed, h), "G11") for h in range(24)} == {ZONE_FLAT}
    assert Tariff("G11").next_zone_change(at(wed, 12)) is None

    g12 = [zone_at(at(d, h), "G12") for d in (wed, sat) for h in (5, 6, 12, 13, 14, 15, 21, 22)]
    assert g12 == [ZONE_OFFPEAK, ZONE_PEAK, ZONE_PEAK, ZONE_OFFPEAK, ZONE_OFFPEAK, ZONE_PEAK,
                   ZONE_PEAK, ZONE_OFFPEAK] * 2, g12
    assert zone_at(at(wed, 7), "G12", parse_hours("21-7")) == ZONE_PEAK
    assert zone_at(at(wed, 6), "G12", parse_hours("21-7")) == ZONE_OFFPEAK

    g12w = [zone_at(at(wed, h), "G12w") for h in (5, 6, 14, 20, 21)]
    assert g12w == [ZONE_OFFPEAK, ZONE_PEAK, ZONE_PEAK, ZONE_PEAK, ZONE_OFFPEAK], g12w
    assert zone_at(at(wed, 14), "G12w", parse_hours("13-15,22-6")) == ZONE_OFFPEAK
    assert zone_at(at(sat, 10), "G12w") == ZONE_OFFPEAK
    assert zone_at(at(holiday, 10), "G12w") == ZONE_OFFPEAK
    assert zone_at(at(holiday, 10), "G12") == ZONE_PEAK

    assert zone_at(at(wed, 10)) == ZONE_MORNING
    assert zone_at(at(wed, 17)) == ZONE_OFFPEAK and zone_at(at(wed, 20)) == ZONE_EVENING
    assert zone_at(at(winter, 17)) == ZONE_EVENING and zone_at(at(winter, 21)) == ZONE_OFFPEAK
    assert zone_at(at(sat, 10)) == ZONE_OFFPEAK and zone_at(at(holiday, 10)) == ZONE_OFFPEAK

    s = Tariff("G12", {ZONE_PEAK: 1.0, ZONE_OFFPEAK: 0.5}).state(at(wed, 12))
    assert (s["tariff_zone_label"], s["import_price"], s["price_offpeak"]) == ("Strefa dzienna", 1.23, 0.615), s
    assert s["tariff_zone_until"] == "2026-07-01T13:00" and "price_morning_peak" not in s
    assert Tariff("G11").state(at(wed, 3))["import_price"] == round(0.7921 * 1.23, 4)
    assert Tariff("G12w").state(at(sat, 3))["tariff_zone_until"] == "2026-07-06T06:00"
    s = Tariff("G13").state(at(wed, 10))
    assert s["tariff_name"] == "G13" and s["tariff_zone_label"] == "Szczyt przedpołudniowy"
    assert {"price_morning_peak", "price_evening_peak", "price_offpeak"} <= s.keys()
    print("tariff.py: OK")
