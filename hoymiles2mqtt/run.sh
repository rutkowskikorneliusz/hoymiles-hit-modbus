#!/usr/bin/with-contenv bashio
# Punkt startowy dodatku: opcje z UI -> zmienne środowiskowe -> hoymiles2mqtt.py
set -e

export HOYMILES_HOST="$(bashio::config 'host')"
export HOYMILES_SERIAL="$(bashio::config 'serial' '')"
export POLL_INTERVAL="$(bashio::config 'interval')"
export DEVICE_NAME="$(bashio::config 'device_name')"
export MQTT_BASE_TOPIC="$(bashio::config 'base_topic')"
export LOG_LEVEL="$(bashio::config 'log_level')"
export EXTENDED_REGISTERS="$(bashio::config 'extended_registers')"
export REGISTERS_EVERY="$(bashio::config 'registers_every')"
export REGISTERS_ENABLED_BY_DEFAULT="$(bashio::config 'registers_enabled_by_default')"
export ALLOW_WRITES="$(bashio::config 'allow_writes')"
export STATE_FILE="/data/hoymiles2mqtt_energy.json"
export HISTORY_FILE="/data/hoymiles2mqtt_hours.json"
export FORECAST_CACHE="/data/open-meteo-cache.json"

export FORECAST_ENABLED="$(bashio::config 'forecast.enabled')"
export FORECAST_LAT="$(bashio::config 'forecast.lat')"
export FORECAST_LON="$(bashio::config 'forecast.lon')"

export TARIFF="$(bashio::config 'tariff')"
export VAT_PCT="$(bashio::config 'vat_pct')"
export G11_PRICE="$(bashio::config 'tariff_g11.price')"
export G12_PRICE_PEAK="$(bashio::config 'tariff_g12.price_peak')"
export G12_PRICE_OFFPEAK="$(bashio::config 'tariff_g12.price_offpeak')"
export G12_OFFPEAK_HOURS="$(bashio::config 'tariff_g12.offpeak_hours')"
export G12W_PRICE_PEAK="$(bashio::config 'tariff_g12w.price_peak')"
export G12W_PRICE_OFFPEAK="$(bashio::config 'tariff_g12w.price_offpeak')"
export G12W_OFFPEAK_HOURS="$(bashio::config 'tariff_g12w.offpeak_hours')"
export PRICE_MORNING_PEAK="$(bashio::config 'tariff_g13.price_morning_peak')"
export PRICE_EVENING_PEAK="$(bashio::config 'tariff_g13.price_evening_peak')"
export PRICE_OFFPEAK="$(bashio::config 'tariff_g13.price_offpeak')"
bashio::log.info "Taryfa: ${TARIFF} (zmiana w opcji 'tariff'; stawki w bloku tariff_$(echo "${TARIFF}" | tr 'A-Z' 'a-z'))"

# Strefy taryf i klucze historii godzinowej zależą od czasu lokalnego; Supervisor
# podaje TZ, ale bez tzdata w obrazie Python i tak liczyłby w UTC.
export TZ="${TZ:-Europe/Warsaw}"

if bashio::config.true 'mqtt_override.enabled'; then
    bashio::log.info "Używam ręcznie podanego brokera MQTT"
    export MQTT_HOST="$(bashio::config 'mqtt_override.host')"
    export MQTT_PORT="$(bashio::config 'mqtt_override.port')"
    export MQTT_USER="$(bashio::config 'mqtt_override.user' '')"
    export MQTT_PASSWORD="$(bashio::config 'mqtt_override.password' '')"
elif bashio::services.available 'mqtt'; then
    bashio::log.info "Pobieram dane brokera MQTT z Supervisora (dodatek Mosquitto)"
    export MQTT_HOST="$(bashio::services 'mqtt' 'host')"
    export MQTT_PORT="$(bashio::services 'mqtt' 'port')"
    export MQTT_USER="$(bashio::services 'mqtt' 'username')"
    export MQTT_PASSWORD="$(bashio::services 'mqtt' 'password')"
else
    bashio::exit.nok "Brak brokera MQTT: zainstaluj dodatek 'Mosquitto broker' albo włącz mqtt_override w opcjach."
fi

if bashio::config.true 'allow_writes'; then
    bashio::log.warning "Zapis ustawień WŁĄCZONY -- encje number/select zmieniają falownik"
fi
bashio::log.info "Start hoymiles2mqtt: falownik=${HOYMILES_HOST} interwał=${POLL_INTERVAL}s broker=${MQTT_HOST}:${MQTT_PORT}"
exec python3 /app/hoymiles2mqtt.py
