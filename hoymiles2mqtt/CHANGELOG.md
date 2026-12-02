# Changelog

## 1.2.2 — 02.12.2026
- Rejestr jednosłowowy z wartością `0x7FFF` (brak danych, np. blok BMS `1900+` bez odpowiadającego BMS) trafia do MQTT jako `null` — HA pokazuje „nieznany” zamiast 3276,7 °C / SOH 32767 %.

## 1.2.1 — 02.12.2026
- `host` ustawiony na konkretne IP oznacza tylko ten adres: brak odpowiedzi to ponowna próba z rosnącym odstępem (15 s … 5 min), bez skanowania sieci. Skan zostaje tylko dla `host: auto`.

## 1.2.0 — 02.12.2026 (rutkowskikorneliusz/hoymiles-hit-modbus)
- Pełny katalog rejestrów G3 (~340): mapa z `hoymiles-g3-modbus-tcp` 0.4.0 (licznik sieci `1800+`, licznik PV `1850+`, BMS `1900+`, liczniki energii `2000+`, przepływy `2150+`, przegląd i mapy błędów `30000+`, ustawienia FC03) + blok V1.5 `1021–1095` i ładowarka EV `3200–3224` (isjo) + potwierdzone adresy bloku producenta. Encje przez MQTT Discovery, domyślnie wyłączone.
- Zapis 13 ustawień baterii / EMS (FC16) jako `number` / `select`, opcja `allow_writes` (domyślnie wyłączona). Walidacja: biała lista, zakres, rozdzielczość, `min_soc < max_soc`, progi SOC w oknie min..max, pomijanie zapisu tej samej wartości, limit 10 s na rejestr, odczyt kontrolny, ignorowanie poleceń retained.
- Skaner rejestrów w HA (`text` + `sensor` z atrybutami) i w CLI (`--scan`).
- Poprawki mapy: napięcie baterii z `46` (było `0x3A` = szyna DC), nowa encja prąd baterii (`48–49`), szyna DC `58–60` w `live.dc_bus`, moc baterii jako `s32`.
- CLI: `--registers`, `--scan`, `--set KEY=VALUE --allow-writes`.
- `test_registers.py` — self-check na atrapie sticka.
- Dokumentacja: stick musi być podłączony kablem LAN — Modbus TCP nie działa po Wi-Fi.
- Gotowy dashboard `dashboards/hoymiles.yaml` (wbudowane karty HA) i wariant `dashboards/hoymiles-power-flow.yaml` z Power Flow Card Plus (HACS). Discovery publikuje też `default_entity_id`, żeby entity_id były stałe na HA ≥ 2025.10.

## 1.1.6 — 27.11.2026
- Pierwsza publiczna wersja w repozytorium dodatków (`repository.yaml`).
- Bez danych konkretnej instalacji: `serial` puste (dowolny falownik SunSpec), MAC = prefiks Hoymiles, prognoza domyślnie wyłączona, brak `history_seed.json`.
- Zmienne środowiskowe `HOYMILES_SERIAL`, `HOYMILES_MAC`, `HOYMILES_LAST_IP`, `BATTERY_CAPACITY_WH` dla uruchomienia poza HA.

## 1.1.x — 10–11.2026
- Prognoza PV (Open-Meteo + kalibracja), strefy i ceny G13, liczniki energii, auto-wyszukiwanie sticka po S/N / MAC.
