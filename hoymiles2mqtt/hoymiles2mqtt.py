#!/usr/bin/env python3
"""
hoymiles2mqtt -- Hoymiles HIT-10L-G3 (Modbus TCP przez stick DTS-WL-G3) -> MQTT
z automatycznym wykrywaniem encji w Home Assistant (MQTT Discovery).

Cała wiedza o falowniku (mapa rejestrów, klient Modbus, szukanie urządzenia po
numerze seryjnym) pochodzi z `hoymiles_hit.py`, który musi leżeć obok tego
pliku. Ten skrypt tylko:

  1. cyklicznie woła `read_live()` (i rzadziej `read_sunspec()` po temperatury
     i stan pracy),
  2. spłaszcza wynik do jednego JSON-a i publikuje go na `<base>/state`,
  3. integruje moc do energii (kWh, `total_increasing`) i trzyma liczniki w
     pliku, żeby przeżyły restart -- to jest to, czego potrzebuje Energy Dashboard,
  4. raz po połączeniu z brokerem (i po każdym "online" od HA) publikuje
     konfiguracje discovery na `homeassistant/sensor/<device_id>/<sensor>/config`.

Uwaga architektoniczna: stick DTS-WL-G3 obsługuje **jednego** klienta Modbus.
Drugi odpytujący proces (np. stary hoymiles_logger.py na Macu) sprawia, że oba
widzą ucięte odpowiedzi. Uruchamiaj tylko jedno z nich.

Konfiguracja: zmienne środowiskowe (ustawia je run.sh dodatku) albo argumenty
CLI, które mają pierwszeństwo. `--help` wypisuje wszystko.
"""

import argparse
import json
import logging
import os
import queue
import signal
import socket
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hoymiles_hit import (  # noqa: E402
    DEFAULT_PORT, DEFAULT_UNIT, KNOWN_SERIAL,
    ModbusError, ModbusTCP, probe_serial, read_live, read_sunspec, resolve_host,
)
import registers as regmap  # noqa: E402
from hoymiles_forecast_ha import ForecastWorker, HourlyHistory  # noqa: E402
from tariff import (  # noqa: E402
    DEFAULT_TARIFF, TARIFFS, ZONE_EVENING, ZONE_FLAT, ZONE_MORNING, ZONE_OFFPEAK, ZONE_PEAK, Tariff,
)

VERSION = "1.3.0"

try:
    import paho.mqtt.client as mqtt
except ImportError:  # pragma: no cover
    sys.exit("brak biblioteki paho-mqtt: pip install paho-mqtt")

log = logging.getLogger("hoymiles2mqtt")

# --------------------------------------------------------------------------- #
# konfiguracja
# --------------------------------------------------------------------------- #

def env(name, default=None, cast=str):
    val = os.environ.get(name)
    if val is None or val == "":
        return default
    try:
        return cast(val)
    except ValueError:
        log.warning("zła wartość %s=%r, używam %r", name, val, default)
        return default


def parse_args(argv=None):
    ap = argparse.ArgumentParser(
        description="Most Hoymiles HIT (Modbus TCP) -> MQTT z HA discovery.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    ap.add_argument("--host", default=env("HOYMILES_HOST", "auto"),
                    help="adres falownika albo 'auto' (szukanie po numerze seryjnym)")
    ap.add_argument("--port", type=int, default=env("HOYMILES_PORT", DEFAULT_PORT, int))
    ap.add_argument("--unit", type=int, default=env("HOYMILES_UNIT", DEFAULT_UNIT, int))
    ap.add_argument("--serial", default=env("HOYMILES_SERIAL", KNOWN_SERIAL),
                    help="numer seryjny, którym potwierdzany jest znaleziony host")
    ap.add_argument("--interval", type=float, default=env("POLL_INTERVAL", 10.0, float),
                    help="co ile sekund odczyt (5-15 s ma sens; stick i tak odpowiada ~1 s)")
    ap.add_argument("--sunspec-every", type=int, default=env("SUNSPEC_EVERY", 6, int),
                    help="co który cykl czytać SunSpec (temperatury, stan pracy)")
    ap.add_argument("--mqtt-host", default=env("MQTT_HOST", "core-mosquitto"))
    ap.add_argument("--mqtt-port", type=int, default=env("MQTT_PORT", 1883, int))
    ap.add_argument("--mqtt-user", default=env("MQTT_USER"))
    ap.add_argument("--mqtt-password", default=env("MQTT_PASSWORD"))
    ap.add_argument("--base-topic", default=env("MQTT_BASE_TOPIC", "hoymiles"),
                    help="stan idzie na <base>/state, dostępność na <base>/availability")
    ap.add_argument("--discovery-prefix", default=env("DISCOVERY_PREFIX", "homeassistant"))
    ap.add_argument("--device-id", default=env("DEVICE_ID", "hoymiles_hit"),
                    help="prefiks unique_id encji i segment tematu discovery")
    ap.add_argument("--device-name", default=env("DEVICE_NAME", "Falownik Hoymiles HIT"))
    ap.add_argument("--state-file", default=env("STATE_FILE", "/data/hoymiles2mqtt_energy.json"),
                    help="gdzie trzymać liczniki kWh między restartami")
    ap.add_argument("--log-level", default=env("LOG_LEVEL", "info"))
    # pełna mapa rejestrów / zapis / skaner
    ap.add_argument("--extended-registers", dest="extended_registers", action="store_true",
                    default=env("EXTENDED_REGISTERS", "true").lower() in ("1", "true", "yes"),
                    help="czytaj cały katalog rejestrów (licznik sieci, BMS, liczniki kWh, błędy, ustawienia)")
    ap.add_argument("--no-extended-registers", dest="extended_registers", action="store_false")
    ap.add_argument("--registers-every", type=int, default=env("REGISTERS_EVERY", 6, int),
                    help="co który cykl czytać pełny katalog (~18 transakcji Modbus)")
    ap.add_argument("--registers-enabled", action="store_true",
                    default=env("REGISTERS_ENABLED_BY_DEFAULT", "false").lower() in ("1", "true", "yes"),
                    help="encje katalogu włączone od razu (domyślnie wyłączone -- włączasz w HA te, które chcesz)")
    ap.add_argument("--allow-writes", action="store_true",
                    default=env("ALLOW_WRITES", "false").lower() in ("1", "true", "yes"),
                    help="publikuj encje number/select i przyjmuj zapisy ustawień (walidowane)")
    # prognoza
    ap.add_argument("--forecast", dest="forecast", action="store_true",
                    default=env("FORECAST_ENABLED", "true").lower() in ("1", "true", "yes"))
    ap.add_argument("--no-forecast", dest="forecast", action="store_false")
    ap.add_argument("--lat", type=float, default=env("FORECAST_LAT", 52.2297, float))
    ap.add_argument("--lon", type=float, default=env("FORECAST_LON", 21.0122, float))
    ap.add_argument("--history-file", default=env("HISTORY_FILE", "/data/hoymiles2mqtt_hours.json"))
    ap.add_argument("--history-seed", default=env("HISTORY_SEED",
                    os.path.join(os.path.dirname(os.path.abspath(__file__)), "history_seed.json")))
    ap.add_argument("--forecast-cache", default=env("FORECAST_CACHE", "/data/open-meteo-cache.json"))
    # taryfa (zł/kWh netto, suma składników zmiennych z faktury)
    ap.add_argument("--tariff", choices=TARIFFS, default=env("TARIFF", DEFAULT_TARIFF))
    ap.add_argument("--price-g11", type=float, default=env("G11_PRICE", None, float))
    ap.add_argument("--price-g12-peak", type=float, default=env("G12_PRICE_PEAK", None, float))
    ap.add_argument("--price-g12-offpeak", type=float, default=env("G12_PRICE_OFFPEAK", None, float))
    ap.add_argument("--g12-offpeak-hours", default=env("G12_OFFPEAK_HOURS", None),
                    help="tańsze godziny G12, np. 13-15,22-6")
    ap.add_argument("--price-g12w-peak", type=float, default=env("G12W_PRICE_PEAK", None, float))
    ap.add_argument("--price-g12w-offpeak", type=float, default=env("G12W_PRICE_OFFPEAK", None, float))
    ap.add_argument("--g12w-offpeak-hours", default=env("G12W_OFFPEAK_HOURS", None),
                    help="tańsze godziny G12w w dni robocze (weekendy i święta całe tańsze)")
    # G13
    ap.add_argument("--price-morning", type=float, default=env("PRICE_MORNING_PEAK", None, float))
    ap.add_argument("--price-evening", type=float, default=env("PRICE_EVENING_PEAK", None, float))
    ap.add_argument("--price-offpeak", type=float, default=env("PRICE_OFFPEAK", None, float))
    ap.add_argument("--vat", type=float, default=env("VAT_PCT", 23.0, float))
    ap.add_argument("--once", action="store_true",
                    help="jeden odczyt, wypisz JSON stanu i zakończ (bez MQTT)")
    return ap.parse_args(argv)


# --------------------------------------------------------------------------- #
# definicje encji
# --------------------------------------------------------------------------- #
# (klucz w JSON stanu, nazwa, device_class, jednostka, state_class, ikona, kategoria)
# Klucz jest jednocześnie końcówką unique_id i tematu discovery.
POWER = ("power", "W", "measurement")
ENERGY = ("energy", "kWh", "total_increasing")
VOLT = ("voltage", "V", "measurement")
AMP = ("current", "A", "measurement")

SENSORS = [
    # --- produkcja PV ---
    ("pv_power",          "Moc PV",              *POWER,  "mdi:solar-power", None),
    ("pv1_power",         "Moc MPPT1",           *POWER,  "mdi:solar-panel", None),
    ("pv2_power",         "Moc MPPT2",           *POWER,  "mdi:solar-panel", None),
    ("pv3_power",         "Moc MPPT3",           *POWER,  "mdi:solar-panel", None),
    ("pv1_voltage",       "Napięcie MPPT1",      *VOLT,   None, "diagnostic"),
    ("pv2_voltage",       "Napięcie MPPT2",      *VOLT,   None, "diagnostic"),
    ("pv3_voltage",       "Napięcie MPPT3",      *VOLT,   None, "diagnostic"),
    ("pv1_current",       "Prąd MPPT1",          *AMP,    None, "diagnostic"),
    ("pv2_current",       "Prąd MPPT2",          *AMP,    None, "diagnostic"),
    ("pv3_current",       "Prąd MPPT3",          *AMP,    None, "diagnostic"),
    # --- bateria ---
    ("battery_soc",       "Bateria SOC",         "battery", "%", "measurement", None, None),
    ("battery_power",     "Moc baterii",         *POWER,  "mdi:battery-charging", None),
    ("battery_charge_power",    "Moc ładowania baterii",     *POWER, "mdi:battery-plus", None),
    ("battery_discharge_power", "Moc rozładowania baterii",  *POWER, "mdi:battery-minus", None),
    ("battery_voltage",   "Napięcie baterii",    *VOLT,   None, "diagnostic"),
    ("battery_current",   "Prąd baterii",        *AMP,    None, "diagnostic"),
    # --- wyjście AC falownika ---
    ("ac_output_power",   "Moc wyjściowa AC",    *POWER,  "mdi:current-ac", None),
    ("ac_l1_power",       "Moc AC L1",           *POWER,  None, "diagnostic"),
    ("ac_l2_power",       "Moc AC L2",           *POWER,  None, "diagnostic"),
    ("ac_l3_power",       "Moc AC L3",           *POWER,  None, "diagnostic"),
    ("ac_l1_voltage",     "Napięcie L1",         *VOLT,   None, "diagnostic"),
    ("ac_l2_voltage",     "Napięcie L2",         *VOLT,   None, "diagnostic"),
    ("ac_l3_voltage",     "Napięcie L3",         *VOLT,   None, "diagnostic"),
    ("ac_l1_current",     "Prąd L1",             *AMP,    None, "diagnostic"),
    ("ac_l2_current",     "Prąd L2",             *AMP,    None, "diagnostic"),
    ("ac_l3_current",     "Prąd L3",             *AMP,    None, "diagnostic"),
    ("ac_l1_reactive",    "Moc bierna L1",       "reactive_power", "var", "measurement", None, "diagnostic"),
    ("ac_l2_reactive",    "Moc bierna L2",       "reactive_power", "var", "measurement", None, "diagnostic"),
    ("ac_l3_reactive",    "Moc bierna L3",       "reactive_power", "var", "measurement", None, "diagnostic"),
    ("ac_frequency",      "Częstotliwość AC",    "frequency", "Hz", "measurement", None, "diagnostic"),
    # --- zużycie domu ---
    ("load_power",        "Zużycie domu",        *POWER,  "mdi:home-lightning-bolt", None),
    ("load_l1_power",     "Zużycie L1",          *POWER,  None, "diagnostic"),
    ("load_l2_power",     "Zużycie L2",          *POWER,  None, "diagnostic"),
    ("load_l3_power",     "Zużycie L3",          *POWER,  None, "diagnostic"),
    ("load_apparent_power", "Zużycie domu (pozorna)", "apparent_power", "VA", "measurement", None, "diagnostic"),
    ("load_power_factor", "Współczynnik mocy domu", "power_factor", None, "measurement", None, "diagnostic"),
    # --- sieć (wyliczana: AC out - zużycie; dodatnia = oddawanie) ---
    ("grid_power",        "Moc sieci (wyliczona)", *POWER, "mdi:transmission-tower", None),
    ("grid_export_power", "Oddawanie do sieci",  *POWER,  "mdi:transmission-tower-export", None),
    ("grid_import_power", "Pobór z sieci",       *POWER,  "mdi:transmission-tower-import", None),
    ("grid_frequency",    "Częstotliwość sieci", "frequency", "Hz", "measurement", None, "diagnostic"),
    # --- energia (zintegrowana z mocy, dla Energy Dashboard) ---
    ("pv_energy",             "Energia PV",                  *ENERGY, "mdi:solar-power", None),
    ("pv1_energy",            "Energia MPPT1",               *ENERGY, "mdi:solar-panel", None),
    ("pv2_energy",            "Energia MPPT2",               *ENERGY, "mdi:solar-panel", None),
    ("pv3_energy",            "Energia MPPT3",               *ENERGY, "mdi:solar-panel", None),
    ("ac_output_energy",      "Energia wyjściowa AC",        *ENERGY, "mdi:current-ac", None),
    ("load_energy",           "Energia zużyta",              *ENERGY, "mdi:home-lightning-bolt", None),
    ("grid_export_energy",    "Energia oddana do sieci",     *ENERGY, "mdi:transmission-tower-export", None),
    ("grid_import_energy",    "Energia pobrana z sieci",     *ENERGY, "mdi:transmission-tower-import", None),
    ("battery_charge_energy", "Energia ładowania baterii",   *ENERGY, "mdi:battery-plus", None),
    ("battery_discharge_energy", "Energia rozładowania baterii", *ENERGY, "mdi:battery-minus", None),
    # --- pozostałe ---
    ("efficiency",        "Sprawność PV->AC",    None, "%", "measurement", "mdi:percent", None),
    ("temp_ambient",      "Temperatura otoczenia", "temperature", "°C", "measurement", None, "diagnostic"),
    ("temp_heatsink",     "Temperatura radiatora", "temperature", "°C", "measurement", None, "diagnostic"),
    ("inverter_state",    "Stan falownika",      None, None, None, "mdi:state-machine", "diagnostic"),
    ("power_limit_pct",   "Limit mocy",          None, "%", "measurement", "mdi:speedometer", "diagnostic"),
    ("inverter_host",     "Adres falownika",     None, None, None, "mdi:ip-network", "diagnostic"),
    ("poll_errors",       "Błędy odczytu z rzędu", None, None, "measurement", "mdi:alert-circle-outline", "diagnostic"),
    # --- taryfa (G11 / G12 / G12w / G13) ---
    ("tariff_name",       "Taryfa",              None, None, None, "mdi:cash-clock", None),
    ("tariff_zone_label", "Strefa taryfy",       None, None, None, "mdi:clock-outline", None),
    ("import_price",      "Cena poboru",         None, "PLN/kWh", "measurement", "mdi:cash", None),
    ("tariff_zone_until", "Zmiana strefy o",     "timestamp", None, None, "mdi:clock-end", "diagnostic"),
    ("price_peak",         "Cena szczyt (G12, G12w)",     None, "PLN/kWh", None, "mdi:cash", "diagnostic"),
    ("price_morning_peak", "Cena szczyt przedpołudniowy", None, "PLN/kWh", None, "mdi:cash", "diagnostic"),
    ("price_evening_peak", "Cena szczyt popołudniowy",    None, "PLN/kWh", None, "mdi:cash", "diagnostic"),
    ("price_offpeak",      "Cena pozaszczyt",             None, "PLN/kWh", None, "mdi:cash", "diagnostic"),
    # --- prognoza produkcji (własny algorytm: Open-Meteo + kalibracja na dachu) ---
    ("forecast_today_kwh",     "Prognoza PV dziś",          "energy", "kWh", None, "mdi:weather-sunny", None),
    ("forecast_remaining_kwh", "Prognoza PV do końca dnia", "energy", "kWh", None, "mdi:weather-sunset", None),
    ("forecast_tomorrow_kwh",  "Prognoza PV jutro",         "energy", "kWh", None, "mdi:weather-partly-cloudy", None),
    ("forecast_surplus_today_kwh", "Prognoza nadwyżki dziś", "energy", "kWh", None, "mdi:car-electric", None),
    ("forecast_surplus_window", "Okno nadwyżki dziś",       None, None, None, "mdi:ev-station", None),
    ("forecast_calibration",   "Kalibracja prognozy",       None, "W/(W/m²)", "measurement", "mdi:tune", "diagnostic"),
    ("forecast_fit_r2",        "Jakość dopasowania R²",     None, None, "measurement", "mdi:chart-bell-curve", "diagnostic"),
    ("forecast_generated_at",  "Prognoza zaktualizowana",   "timestamp", None, None, "mdi:update", "diagnostic"),
]

# Klucze energii i moc, z której każda z nich jest integrowana. Funkcja daje
# moc >= 0 w W dla danego kierunku.
ENERGY_SOURCES = {
    "pv_energy":                lambda s: max(s["pv_power"], 0),
    "pv1_energy":               lambda s: max(s.get("pv1_power") or 0, 0),
    "pv2_energy":               lambda s: max(s.get("pv2_power") or 0, 0),
    "pv3_energy":               lambda s: max(s.get("pv3_power") or 0, 0),
    "ac_output_energy":         lambda s: max(s["ac_output_power"], 0),
    "load_energy":              lambda s: max(s["load_power"], 0),
    # 1.1.4 (26.10.2026) liczyło fazowo; 1.1.5 (04.11) wraca do netto -- patrz _siec_fazowo. Dawny opis: licznik TAURON NIE bilansuje faz -- pobór i oddanie liczone osobno na każdej fazie
    # (eLicznik 25.10: 19,26 / 3,94 kWh; netto z sumy faz dawało 15,9 / 0,03). Liczymy tak samo jak licznik.
    "grid_export_energy":       lambda s: _siec_fazowo(s, +1),
    "grid_import_energy":       lambda s: _siec_fazowo(s, -1),
    "battery_charge_energy":    lambda s: max(-s["battery_power"], 0),
    "battery_discharge_energy": lambda s: max(s["battery_power"], 0),
}
def _siec_fazowo(s, kier):
    """Moc >= 0 W: suma oddawania (kier=+1) albo poboru (kier=-1) po fazach; bez danych fazowych -- netto."""
    try:
        g = [float(s["ac_l%d_power" % i]) - float(s["load_l%d_power" % i]) for i in (1, 2, 3)]
    except (KeyError, TypeError, ValueError):
        return max(kier * s["grid_power"], 0)
    # 1.1.5 (04.11.2026): faktura X/2026 -- Tauron rozlicza z BILANSOWANIEM MIĘDZYFAZOWYM (suma faz w każdej godzinie),
    # więc liczymy netto z sumy faz (surowe fazowe = eLicznik bez bilansowania, nie rachunek).
    return max(kier * sum(g), 0)


MAX_GAP_S = 120.0  # dłuższej przerwy nie integrujemy -- brakująca godzina ma zostać brakująca

# jednostka z katalogu -> (device_class HA, jednostka HA)
HA_UNITS = {
    "W": ("power", "W"), "kW": ("power", "kW"), "V": ("voltage", "V"),
    "A": ("current", "A"), "mA": ("current", "mA"), "Hz": ("frequency", "Hz"),
    "VA": ("apparent_power", "VA"), "Var": ("reactive_power", "var"),
    "kWh": ("energy", "kWh"), "Wh": ("energy", "Wh"),
    "s": ("duration", "s"), "min": ("duration", "min"),
    "r/m": (None, "rpm"), "kOhm": (None, "kΩ"), "%": (None, "%"),
}


def ha_sensor_kind(reg):
    """(device_class, unit, state_class) dla rejestru z katalogu."""
    if reg.enum or reg.bitmap or reg.dtype == "U64" or (reg.dtype == "H32" and reg.unit is None):
        return None, None, None  # tekst
    dev_class, unit = HA_UNITS.get(reg.unit, (None, reg.unit))
    if reg.unit is None and reg.key.endswith("temp"):
        dev_class, unit = "temperature", "°C"
    if dev_class == "energy":
        # liczniki falownika (lifetime / today) i sesja ładowarki tylko rosną
        # albo zerują się -- reszta (pojemność, kandydaci) to zapas energii
        if reg.domain in ("energy", "ev_charger"):
            return dev_class, unit, "total_increasing"
        return "energy_storage", unit, "measurement"
    if unit == "%" and "soc" in reg.key:
        dev_class = "battery"
    return dev_class, unit, "measurement"


# --------------------------------------------------------------------------- #
# spłaszczanie odczytu
# --------------------------------------------------------------------------- #

def flatten(live, sunspec, host, errors):
    """read_live()/read_sunspec() -> płaski słownik pod value_template."""
    s = {}
    s["pv_power"] = live["pv"]["total_power_w"]
    for m in live["pv"]["trackers"]:
        n = m["tracker"]
        s[f"pv{n}_power"] = m["power_w"]
        s[f"pv{n}_voltage"] = m["voltage_v"]
        s[f"pv{n}_current"] = m["current_a"]

    b = live["battery"]
    s["battery_soc"] = b["soc_pct"]
    s["battery_power"] = b["power_w"]                      # + rozładowanie, - ładowanie
    s["battery_charge_power"] = max(-b["power_w"], 0)
    s["battery_discharge_power"] = max(b["power_w"], 0)
    s["battery_voltage"] = b["voltage_v"]
    s["battery_current"] = b["current_a"]

    ac = live["ac_output"]
    s["ac_output_power"] = ac["total_power_w"]
    s["ac_frequency"] = ac["frequency_hz"]
    for p in ac["phases"]:
        k = p["phase"].lower()
        s[f"ac_{k}_power"] = p["power_w"]
        s[f"ac_{k}_voltage"] = p["voltage_v"]
        s[f"ac_{k}_current"] = p["current_a"]
        s[f"ac_{k}_reactive"] = p["reactive_var"]

    c = live["consumption"]
    s["load_power"] = c["total_power_w"]
    s["load_apparent_power"] = c["total_apparent_va"]
    s["load_power_factor"] = c["power_factor"]
    for p in c["phases"]:
        s[f"load_{p['phase'].lower()}_power"] = p["power_w"]

    g = live["grid"]
    s["grid_power"] = g["power_w_derived"]
    s["grid_export_power"] = max(g["power_w_derived"], 0)
    s["grid_import_power"] = max(-g["power_w_derived"], 0)
    s["grid_frequency"] = g["frequency_hz"]

    s["efficiency"] = live["efficiency_pct"]

    status = (sunspec or {}).get("status") or {}
    s["temp_ambient"] = status.get("temp_ambient_c")
    s["temp_heatsink"] = status.get("temp_heatsink_c")
    s["inverter_state"] = status.get("inverter_state")
    s["grid_connected"] = status.get("grid_connected")
    limit = (sunspec or {}).get("power_limit") or {}
    s["power_limit_pct"] = limit.get("limit_pct")

    s["inverter_host"] = host
    s["poll_errors"] = errors
    s["timestamp"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    return s


# --------------------------------------------------------------------------- #
# liczniki energii
# --------------------------------------------------------------------------- #

class EnergyMeter:
    """Trapezowa integracja mocy do kWh z zapisem na dysk.

    Liczniki tylko rosną (state_class total_increasing), więc HA sam wyliczy
    z nich przyrosty godzinowe do Energy Dashboard. Po restarcie startujemy od
    zapisanych wartości; pierwsza próbka po starcie tylko ustawia punkt
    odniesienia -- przerwy nie są nigdy "zasypywane" energią.
    """

    def __init__(self, path):
        self.path = path
        self.totals_wh = {k: 0.0 for k in ENERGY_SOURCES}
        self.prev = None  # (ts, {klucz: moc W})
        self._load()

    def _load(self):
        try:
            with open(self.path) as fh:
                data = json.load(fh)
            for k in self.totals_wh:
                self.totals_wh[k] = float(data.get("totals_wh", {}).get(k, 0.0))
            log.info("liczniki energii wczytane z %s (PV %.1f kWh łącznie)",
                     self.path, self.totals_wh["pv_energy"] / 1000)
        except FileNotFoundError:
            log.info("brak %s -- liczniki energii startują od zera", self.path)
        except (OSError, ValueError) as exc:
            log.warning("nie mogę wczytać %s (%s) -- liczniki od zera", self.path, exc)

    def save(self):
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w") as fh:
                json.dump({"totals_wh": self.totals_wh, "saved_at": time.time()}, fh)
            os.replace(tmp, self.path)
        except OSError as exc:
            log.warning("nie mogę zapisać liczników do %s: %s", self.path, exc)

    def update(self, ts, flat):
        powers = {k: float(f(flat)) for k, f in ENERGY_SOURCES.items()}
        if self.prev is not None:
            dt_s = ts - self.prev[0]
            if 0 < dt_s <= MAX_GAP_S:
                h = dt_s / 3600.0
                for k, p in powers.items():
                    self.totals_wh[k] += (p + self.prev[1][k]) / 2.0 * h
            elif dt_s > MAX_GAP_S:
                log.warning("przerwa %.0f s w danych -- nie integruję energii przez lukę", dt_s)
        self.prev = (ts, powers)
        return {k: round(v / 1000.0, 3) for k, v in self.totals_wh.items()}


# --------------------------------------------------------------------------- #
# MQTT
# --------------------------------------------------------------------------- #

class Bridge:
    def __init__(self, args):
        self.a = args
        self.state_topic = f"{args.base_topic}/state"
        self.avail_topic = f"{args.base_topic}/availability"
        self.live_topic = f"{args.base_topic}/live"
        self.forecast_topic = f"{args.base_topic}/forecast"
        self.ha_status_topic = f"{args.discovery_prefix}/status"
        self.registers_topic = f"{args.base_topic}/registers"
        self.set_prefix = f"{args.base_topic}/set/"
        self.scan_cmd_topic = f"{args.base_topic}/scan/set"
        self.scan_request_topic = f"{args.base_topic}/scan/request"
        self.scan_topic = f"{args.base_topic}/scan"
        self.write_topic = f"{args.base_topic}/write_result"
        # Zapisy i skany wykonuje pętla główna: stick obsługuje jednego klienta,
        # więc wątek MQTT tylko kolejkuje polecenia.
        self.commands = queue.Queue()
        self.registers = {}
        self.device_info = {
            "identifiers": [args.device_id],
            "name": args.device_name,
            "manufacturer": "Hoymiles",
            "model": "HIT-10L-G3",
        }
        self.connected = threading.Event()
        self.stop = threading.Event()
        self.client = self._make_client()

    # -- klient, zgodny z paho 1.x i 2.x ---------------------------------
    def _make_client(self):
        cid = f"hoymiles2mqtt-{socket.gethostname()}"
        if hasattr(mqtt, "CallbackAPIVersion"):
            client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=cid, clean_session=True)
        else:
            client = mqtt.Client(client_id=cid, clean_session=True)
        if self.a.mqtt_user:
            client.username_pw_set(self.a.mqtt_user, self.a.mqtt_password or None)
        client.will_set(self.avail_topic, "offline", qos=1, retain=True)
        client.reconnect_delay_set(min_delay=1, max_delay=60)
        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        client.on_message = self._on_message
        return client

    def _on_connect(self, client, userdata, flags, reason_code, properties=None):
        ok = (reason_code == 0) if isinstance(reason_code, int) else not reason_code.is_failure
        if not ok:
            log.error("broker odrzucił połączenie: %s", reason_code)
            return
        log.info("połączono z brokerem %s:%d", self.a.mqtt_host, self.a.mqtt_port)
        client.subscribe(self.ha_status_topic)
        client.subscribe(self.scan_cmd_topic)
        if self.a.allow_writes and self.a.extended_registers:
            client.subscribe(self.set_prefix + "+")
        self.publish_discovery()
        client.publish(self.avail_topic, "online", qos=1, retain=True)
        self.connected.set()

    def _on_disconnect(self, client, userdata, *rest):
        self.connected.clear()
        log.warning("rozłączono z brokerem -- paho będzie ponawiać w tle")

    def _on_message(self, client, userdata, msg):
        # HA po restarcie wysyła "online" na homeassistant/status -- wtedy trzeba
        # ponownie wysłać discovery, bo HA mógł stracić encje (retain je chroni,
        # ale jest to tanie i usuwa jedną klasę problemów "encje zniknęły").
        payload = msg.payload.decode(errors="ignore").strip()
        if msg.topic == self.ha_status_topic and payload == "online":
            log.info("Home Assistant wystartował -- ponawiam discovery")
            self.publish_discovery()
            client.publish(self.avail_topic, "online", qos=1, retain=True)
        elif msg.retain:
            # Zachowane (retained) polecenie to echo sprzed restartu, nie
            # decyzja użytkownika -- nigdy go nie wykonujemy.
            log.warning("pomijam zachowane polecenie na %s", msg.topic)
        elif msg.topic == self.scan_cmd_topic:
            client.publish(self.scan_request_topic, payload, qos=1, retain=True)
            self.commands.put(("scan", None, payload))
        elif msg.topic.startswith(self.set_prefix):
            self.commands.put(("set", msg.topic[len(self.set_prefix):], payload))

    def connect(self):
        while not self.stop.is_set():
            try:
                self.client.connect(self.a.mqtt_host, self.a.mqtt_port, keepalive=60)
                self.client.loop_start()
                return
            except (OSError, ValueError) as exc:
                log.error("nie mogę połączyć się z brokerem %s:%d (%s) -- ponawiam za 10 s",
                          self.a.mqtt_host, self.a.mqtt_port, exc)
                self.stop.wait(10)

    def set_device_details(self, device):
        if not device:
            return
        if device.get("serial"):
            self.device_info["identifiers"] = [self.a.device_id, f"hoymiles_{device['serial']}"]
            self.device_info["serial_number"] = device["serial"]
        if device.get("model"):
            self.device_info["model"] = device["model"]
        if device.get("firmware"):
            self.device_info["sw_version"] = str(device["firmware"])
        if device.get("manufacturer"):
            self.device_info["manufacturer"] = device["manufacturer"]

    def publish_discovery(self):
        n = 0
        for key, name, dev_class, unit, state_class, icon, category in SENSORS:
            cfg = {
                "name": name,
                "unique_id": f"{self.a.device_id}_{key}",
                "object_id": f"{self.a.device_id}_{key}",
                "state_topic": self.state_topic,
                "value_template": "{{ value_json.%s }}" % key,
                "availability_topic": self.avail_topic,
                "device": self.device_info,
                "origin": {"name": "hoymiles2mqtt", "sw_version": VERSION},
            }
            if dev_class:
                cfg["device_class"] = dev_class
            if unit:
                cfg["unit_of_measurement"] = unit
            if state_class:
                cfg["state_class"] = state_class
            if icon:
                cfg["icon"] = icon
            if category:
                cfg["entity_category"] = category
            if key in ("efficiency", "load_power_factor"):
                cfg["suggested_display_precision"] = 1 if key == "efficiency" else 2
            elif unit == "kWh":
                cfg["suggested_display_precision"] = 2
            elif unit == "PLN/kWh":
                cfg["suggested_display_precision"] = 3
            if key.startswith("forecast_") or key.startswith("tariff_") or key.startswith("price_") \
                    or key == "import_price":
                # te pola nie są w każdym JSON-ie stanu (prognoza liczy się rzadziej) --
                # bez tego HA logowałby błąd szablonu przy każdej wiadomości
                cfg["value_template"] = "{{ value_json.%s if value_json.%s is defined else this.state }}" % (key, key)
            self._publish_config(f"{self.a.discovery_prefix}/sensor/{self.a.device_id}/{key}/config", cfg)
            n += 1
        # Binary sensor: połączenie z siecią.
        cfg = {
            "name": "Połączenie z siecią",
            "unique_id": f"{self.a.device_id}_grid_connected",
            "object_id": f"{self.a.device_id}_grid_connected",
            "state_topic": self.state_topic,
            "value_template": "{{ 'ON' if value_json.grid_connected else 'OFF' }}",
            "device_class": "connectivity",
            "entity_category": "diagnostic",
            "availability_topic": self.avail_topic,
            "device": self.device_info,
        }
        self._publish_config(
            f"{self.a.discovery_prefix}/binary_sensor/{self.a.device_id}/grid_connected/config", cfg)
        n += 1
        for topic, cfg in self._extra_discovery():
            self._publish_config(topic, cfg)
            n += bool(cfg)
        log.info("opublikowano discovery dla %d encji", n)

    def _publish_config(self, topic, cfg):
        """Retained discovery config; None/{} kasuje encję zostawioną przez inne ustawienie."""
        if cfg:
            # HA >= 2025.10 bierze entity_id z default_entity_id (object_id jest
            # przestarzałe); oba -- żeby karty z dashboards/ pasowały na każdej wersji
            component = topic.split("/")[-4]
            cfg = dict(cfg, default_entity_id=f"{component}.{cfg['object_id']}")
        self.client.publish(topic, json.dumps(cfg, ensure_ascii=False) if cfg else "",
                            qos=1, retain=True)

    def _entity(self, uid, name, **extra):
        return {"name": name, "unique_id": f"{self.a.device_id}_{uid}",
                "object_id": f"{self.a.device_id}_{uid}",
                "availability_topic": self.avail_topic, "device": self.device_info,
                "origin": {"name": "hoymiles2mqtt", "sw_version": VERSION}, **extra}

    def _extra_discovery(self):
        """(temat, konfiguracja albo None) -- katalog rejestrów, zapis, skaner."""
        pre, dev = self.a.discovery_prefix, self.a.device_id
        writes = self.a.allow_writes and self.a.extended_registers
        for reg in regmap.CATALOG:
            key = reg.key
            sensor_topic = f"{pre}/sensor/{dev}/reg_{key}/config"
            writable = key in regmap.WRITABLE
            ctl = "select" if reg.enum else "number"
            ctl_topic = f"{pre}/{ctl}/{dev}/set_{key}/config"
            if writable:
                yield ctl_topic, self._control_config(reg) if writes else None
            if self.a.extended_registers and not (writable and writes):
                yield sensor_topic, self._register_config(reg)
            else:
                yield sensor_topic, None
        # skaner: pole tekstowe z zakresem + wynik jako sensor z atrybutami
        yield f"{pre}/text/{dev}/scan_request/config", self._entity(
            "scan_request", "Skan rejestrów: zakres",
            command_topic=self.scan_cmd_topic, state_topic=self.scan_request_topic,
            pattern=regmap.SCAN_PATTERN, min=1, max=40,
            icon="mdi:magnify-scan", entity_category="config")
        yield f"{pre}/sensor/{dev}/scan_result/config", self._entity(
            "scan_result", "Skan rejestrów: wynik", state_topic=self.scan_topic,
            value_template="{{ value_json.summary[:255] }}", json_attributes_topic=self.scan_topic,
            icon="mdi:table-search", entity_category="diagnostic")
        yield f"{pre}/sensor/{dev}/write_result/config", self._entity(
            "write_result", "Ostatni zapis ustawień", state_topic=self.write_topic,
            value_template="{{ value_json.summary[:255] }}", json_attributes_topic=self.write_topic,
            icon="mdi:content-save-cog", entity_category="diagnostic") if writes else None

    @staticmethod
    def _value_template(key):
        return "{{ value_json['%s'] if '%s' in value_json else this.state }}" % (key, key)

    def _register_config(self, reg):
        dev_class, unit, state_class = ha_sensor_kind(reg)
        name = reg.label if regmap.is_synthetic(reg) else \
            f"{reg.label} [{'H' if reg.kind == 'holding' else ''}{reg.addr}]"
        cfg = self._entity(f"reg_{reg.key}", name, state_topic=self.registers_topic,
                           value_template=self._value_template(reg.key),
                           entity_category="diagnostic",
                           enabled_by_default=self.a.registers_enabled)
        for k, v in (("device_class", dev_class), ("unit_of_measurement", unit),
                     ("state_class", state_class)):
            if v:
                cfg[k] = v
        return cfg

    def _control_config(self, reg):
        common = dict(command_topic=self.set_prefix + reg.key, state_topic=self.registers_topic,
                      value_template=self._value_template(reg.key), entity_category="config")
        name = f"{reg.label} [H{reg.addr}]"
        if reg.enum:
            return self._entity(f"set_{reg.key}", name, options=list(reg.enum.values()), **common)
        lo, hi = regmap.WRITABLE[reg.key]
        cfg = self._entity(f"set_{reg.key}", name, min=lo, max=hi, step=1 / reg.scale,
                           mode="box", **common)
        if reg.unit:
            cfg["unit_of_measurement"] = reg.unit
        return cfg

    def publish_registers(self, values):
        self.registers.update(values)
        self.client.publish(self.registers_topic, json.dumps(self.registers, ensure_ascii=False),
                            qos=0, retain=False)

    def publish_result(self, topic, result):
        self.client.publish(topic, json.dumps(result, ensure_ascii=False), qos=1, retain=True)

    def publish_state(self, flat, live):
        self.client.publish(self.state_topic, json.dumps(flat, ensure_ascii=False), qos=0, retain=False)
        self.client.publish(self.live_topic, json.dumps(live, ensure_ascii=False), qos=0, retain=False)

    def publish_forecast(self, forecast):
        # retain: integracja hoymiles_forecast w HA dostaje ostatnią prognozę od razu
        # po subskrypcji, także po restarcie HA między odświeżeniami
        self.client.publish(self.forecast_topic, json.dumps(forecast, ensure_ascii=False), qos=1, retain=True)

    def publish_availability(self, online):
        self.client.publish(self.avail_topic, "online" if online else "offline", qos=1, retain=True)

    def close(self):
        self.stop.set()
        try:
            self.client.publish(self.avail_topic, "offline", qos=1, retain=True).wait_for_publish(2)
            self.client.disconnect()
            self.client.loop_stop()
        except Exception:  # noqa: BLE001 -- i tak kończymy
            pass


# --------------------------------------------------------------------------- #
# pętla główna
# --------------------------------------------------------------------------- #

WRITE_MIN_INTERVAL_S = 10.0  # ten sam rejestr nie częściej -- ustawienia siedzą we flashu


def find_inverter(args, stop):
    """resolve_host() aż do skutku -- falownik może być jeszcze offline po zaniku prądu."""
    hint = None if args.host in (None, "", "auto") else args.host
    delay = 15
    while not stop.is_set():
        try:
            if hint:  # stały adres: tylko ten host, bez skanowania sieci
                found = probe_serial(hint, args.port, args.unit)
                if not found:
                    raise ModbusError(f"{hint}:{args.port} nie odpowiada po Modbus TCP "
                                      f"(host ustawiony na sztywno, skan wyłączony)")
                if args.serial and found != args.serial:
                    raise ModbusError(f"{hint} zgłasza S/N {found}, oczekiwano {args.serial}")
                log.info("falownik pod %s:%d (S/N %s)", hint, args.port, found)
                return hint
            addr = resolve_host(None, serial=args.serial or None, port=args.port, unit=args.unit,
                                verbose=True)
            log.info("falownik pod %s:%d", addr, args.port)
            return addr
        except ModbusError as exc:
            log.error("%s -- kolejna próba za %d s", exc, delay)
            stop.wait(delay)
            delay = min(delay * 2, 300)
    return None


def run(args):
    bridge = Bridge(args)
    meter = EnergyMeter(args.state_file)

    def on_signal(signum, frame):
        log.info("sygnał %d -- kończę", signum)
        bridge.stop.set()

    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGINT, on_signal)

    bridge.connect()

    tariff = Tariff(args.tariff, {
        "G11": {ZONE_FLAT: args.price_g11},
        "G12": {ZONE_PEAK: args.price_g12_peak, ZONE_OFFPEAK: args.price_g12_offpeak},
        "G12w": {ZONE_PEAK: args.price_g12w_peak, ZONE_OFFPEAK: args.price_g12w_offpeak},
        "G13": {ZONE_MORNING: args.price_morning, ZONE_EVENING: args.price_evening, ZONE_OFFPEAK: args.price_offpeak},
    }[args.tariff], vat_pct=args.vat,
        offpeak_hours={"G12": args.g12_offpeak_hours, "G12w": args.g12w_offpeak_hours}.get(args.tariff))
    log.info("taryfa %s (zł/kWh brutto): %s", tariff.name, tariff.describe())

    history = None
    forecast_state = {}   # płaskie pola do JSON-a stanu; wypełnia wątek prognozy
    forecast_lock = threading.Lock()
    if args.forecast:
        history = HourlyHistory(args.history_file, seed_path=args.history_seed)

        def on_forecast(fc):
            flat_fc = {
                "forecast_today_kwh": fc["today"]["pv_kwh"],
                "forecast_remaining_kwh": fc["remaining_today_kwh"],
                "forecast_tomorrow_kwh": fc["tomorrow"]["pv_kwh"] if fc.get("tomorrow") else None,
                "forecast_surplus_today_kwh": fc["today"]["surplus_kwh"],
                "forecast_surplus_window": fc["surplus_window_today"] or "brak",
                "forecast_calibration": fc["calibration"]["watts_per_unit"],
                "forecast_fit_r2": fc["calibration"]["fit_r2"],
                "forecast_generated_at": fc["generated_at"],
            }
            with forecast_lock:
                forecast_state.clear()
                forecast_state.update({k: v for k, v in flat_fc.items() if v is not None})
            bridge.publish_forecast(fc)

        ForecastWorker(history, args.lat, args.lon, args.forecast_cache, on_forecast,
                       stop_event=bridge.stop).start()
        log.info("prognoza włączona dla %.4f, %.4f", args.lat, args.lon)

    mb = None
    sunspec_cache = {}
    sunspec = None
    errors = 0
    cycle = 0
    available = None  # None = jeszcze nic nie wysłano
    reader = regmap.CatalogReader() if args.extended_registers else None
    if reader:
        log.info("pełny katalog: %d rejestrów w %d odczytach co %d cykli; zapis %s",
                 len(regmap.CATALOG), len(reader.plan), args.registers_every,
                 "WŁĄCZONY" if args.allow_writes else "wyłączony")
    last_write = {}

    def handle(cmd):
        kind, key, payload = cmd
        if mb is None:
            log.warning("polecenie %s %s pominięte -- brak połączenia z falownikiem", kind, key or payload)
            return
        if kind == "scan":
            try:
                fc, start, end = regmap.parse_scan(payload)
            except ValueError as exc:
                bridge.publish_result(bridge.scan_topic, {"request": payload, "summary": f"błąd: {exc}"})
                return
            bridge.publish_result(bridge.scan_topic, {"request": payload, "summary": f"skanuję {payload} ..."})
            log.info("skan FC%d %d-%d", fc, start, end)
            result = regmap.scan(ModbusTCP(mb.host, mb.port, mb.unit, timeout=2.0), fc, start, end)
            log.info("skan: %s", result["summary"])
            bridge.publish_result(bridge.scan_topic, result)
            return
        # kind == "set"
        res = {"key": key, "value": payload}
        if time.monotonic() - last_write.get(key, -1e9) < WRITE_MIN_INTERVAL_S:
            res.update(result="rejected", error=f"za często -- odstęp min. {WRITE_MIN_INTERVAL_S:.0f} s")
        else:
            last_write[key] = time.monotonic()
            try:
                current = reader.read(mb, only_fc=3)[1]
                res = regmap.write_setting(mb, key, payload, current)
                bridge.publish_registers(reader.read(mb, only_fc=3)[0])
            except regmap.WriteRejected as exc:
                res.update(result="rejected", error=str(exc))
            except ModbusError as exc:
                res.update(result="failed", error=str(exc))
        res["summary"] = (f"{key} = {res.get('value')}: {res['result']}"
                          + (f" ({res['error']})" if res.get("error") else ""))
        res["timestamp"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        (log.info if res["result"] in ("written", "unchanged") else log.warning)("zapis: %s", res["summary"])
        bridge.publish_result(bridge.write_topic, res)

    while not bridge.stop.is_set():
        started = time.monotonic()
        try:
            if mb is None:
                host = find_inverter(args, bridge.stop)
                if host is None:
                    break
                mb = ModbusTCP(host, args.port, args.unit, timeout=5.0)
                sunspec_cache = {}

            if cycle % max(args.sunspec_every, 1) == 0 or "chain" not in sunspec_cache:
                try:
                    sunspec = read_sunspec(mb, cache=sunspec_cache)
                    if "chain" in sunspec_cache and not bridge.device_info.get("serial_number"):
                        bridge.set_device_details(sunspec.get("device"))
                        if bridge.connected.is_set():
                            bridge.publish_discovery()
                except ModbusError as exc:
                    # SunSpec to dodatek; brak temperatur nie powinien blokować mocy.
                    log.warning("SunSpec: %s", exc)

            live = read_live(mb)
            ts = time.time()
            flat = flatten(live, sunspec, mb.host, 0)
            flat.update(meter.update(ts, flat))
            meter.save()
            if history is not None:
                history.add(ts, flat["pv_power"], flat["load_power"])
            flat.update(tariff.state())
            with forecast_lock:
                flat.update(forecast_state)
            # pola opcjonalne: brak klucza HA obsłuży (patrz value_template), "None" nie
            flat = {k: v for k, v in flat.items()
                    if v is not None or not k.startswith(("tariff_", "forecast_", "price_"))}

            errors = 0
            cycle += 1
            if available is not True:
                bridge.publish_availability(True)
                available = True
            bridge.publish_state(flat, live)
            log.debug("PV %s W  dom %s W  sieć %s W  bateria %s W  SOC %s%%",
                      flat["pv_power"], flat["load_power"], flat["grid_power"],
                      flat["battery_power"], flat["battery_soc"])
            if reader and (cycle - 1) % max(args.registers_every, 1) == 0:
                bridge.publish_registers(reader.read(mb)[0])

        except ModbusError as exc:
            errors += 1
            log.error("odczyt nieudany (%d z rzędu): %s", errors, exc)
            if errors >= 3 and available is not False:
                bridge.publish_availability(False)
                available = False
            if errors >= 6:
                # Najczęściej: nowy adres z DHCP albo stick po restarcie.
                log.warning("zbyt wiele błędów -- szukam falownika od nowa")
                mb = None
                errors = 0
                meter.prev = None
        except Exception as exc:  # noqa: BLE001 -- pętla ma przeżyć wszystko
            errors += 1
            log.exception("nieoczekiwany błąd w pętli: %s", exc)

        # czekanie do następnego odczytu = obsługa poleceń z HA (zapis, skan)
        deadline = started + max(args.interval, time.monotonic() - started + 1.0)
        while not bridge.stop.is_set() and time.monotonic() < deadline:
            try:
                cmd = bridge.commands.get(timeout=min(1.0, max(deadline - time.monotonic(), 0.01)))
            except queue.Empty:
                continue
            try:
                handle(cmd)
            except Exception as exc:  # noqa: BLE001 -- polecenie nie może zabić pętli
                log.exception("polecenie %s nieudane: %s", cmd[:2], exc)

    bridge.close()
    meter.save()
    if history is not None:
        history.save()
    log.info("zakończono")


def once(args):
    host = args.host if args.host not in (None, "", "auto") else resolve_host(None, serial=args.serial or None,
                                                                              port=args.port, unit=args.unit)
    mb = ModbusTCP(host, args.port, args.unit)
    cache = {}
    try:
        sunspec = read_sunspec(mb, cache=cache)
    except ModbusError as exc:
        sunspec = {"error": str(exc)}
    live = read_live(mb)
    print(json.dumps(flatten(live, sunspec, host, 0), indent=2, ensure_ascii=False))


def main(argv=None):
    args = parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(message)s", stream=sys.stderr)
    if args.once:
        once(args)
        return
    run(args)


if __name__ == "__main__":
    main()
