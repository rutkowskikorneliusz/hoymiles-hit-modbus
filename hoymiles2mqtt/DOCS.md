# hoymiles2mqtt — falownik Hoymiles HIT w Home Assistant

Dodatek (add-on) do Home Assistant OS, który czyta falownik **Hoymiles
HIT-10L-G3** przez stick **DTS-WL-G3** (Modbus TCP, port 502) i publikuje
pomiary do MQTT. Home Assistant tworzy encje sam (MQTT Discovery) — nic nie
trzeba wpisywać do `configuration.yaml`.

Rozmowę z falownikiem robi `hoymiles_hit.py` (ten sam moduł co w
[HoymilesMonitor](https://github.com/strzempa/HoymilesMonitor)), a `hoymiles2mqtt.py`
spłaszcza wynik `read_live()`, integruje moc do kWh i wysyła to do brokera.
Od 1.2.0 dodatek czyta też pełny katalog rejestrów G3 (licznik sieci, BMS, liczniki
energii falownika, mapy błędów, ustawienia), opcjonalnie **zapisuje 13 ustawień baterii /
EMS z walidacją** (`allow_writes`, domyślnie wyłączone) i ma **skaner rejestrów** w HA.
Pełna dokumentacja i źródła: [README](https://github.com/rutkowskikorneliusz/hoymiles-hit-modbus#readme).

## Zawartość katalogu

| Plik | Rola |
| --- | --- |
| `hoymiles2mqtt.py` | most Modbus → MQTT, discovery, liczniki energii, pętla z ponawianiem |
| `hoymiles_hit.py` | moduł Modbus: `read_live()`, `ModbusTCP` (FC03/04/16), `resolve_host`, CLI |
| `registers.py` | pełny katalog rejestrów, plan odczytu, walidacja zapisu, skaner |
| `hoymiles_g3_catalog.py` | katalog z `hoymiles-g3-modbus-tcp` 0.4.0 (MIT), bez zmian |
| `test_registers.py` | self-check na atrapie sticka: `python3 test_registers.py` |
| `hoymiles_forecast_ha.py` | prognoza PV: Open-Meteo + kalibracja na realnej produkcji; historia godzinowa w `/data` |
| `tariff.py` | strefy G11 / G12 / G12w / G13 (dni robocze, święta, lato/zima) i cena poboru brutto ze stawek w opcjach; `python3 tariff.py` = self-check |
| `config.yaml` | metadane i opcje dodatku HA |
| `Dockerfile`, `build.yaml`, `run.sh` | obraz dodatku (obraz bazowy per architektura), jego start (pobiera dane Mosquitto z Supervisora) |
| `hoymiles2mqtt.service` | alternatywa: unit systemd, gdy chcesz to uruchamiać na zwykłym Linuksie |

## Ważne, zanim zaczniesz

**Stick DTS-WL-G3 musi być podłączony kablem LAN.** Modbus TCP (port 502) działa tylko
przez gniazdo Ethernet; po Wi-Fi port jest zamknięty i dodatek falownika nie znajdzie.
Bez routera przy falowniku: kabel do gniazda LAN wzmacniacza Wi-Fi, powerline albo mały router
w trybie klienta.

**Stick obsługuje jednego klienta Modbus.** Jeśli falownik czyta już coś innego
(logger, monitor, S-Miles Toolkit), wyłącz to przed startem dodatku — inaczej oba
procesy dostaną ucięte odpowiedzi.

Liczniki kWh `*_energy` dodatek całkuje z mocy od momentu uruchomienia. Liczniki samego
falownika (blok `2000+`) są w katalogu jako osobne encje — po sprawdzeniu, że rosną
sensownie, możesz ich użyć w panelu Energia zamiast całkowanych.

## Krok 1 — broker MQTT (Mosquitto)

1. HA → **Ustawienia → Dodatki → Sklep dodatków** → wyszukaj **Mosquitto broker** → **Zainstaluj**.
2. Włącz **Uruchamiaj przy starcie** i **Watchdog**, kliknij **Uruchom**. Domyślna konfiguracja
   wystarcza — dodatek Hoymiles dostanie login od Supervisora automatycznie.
3. **Ustawienia → Urządzenia i usługi**: HA sam wykryje integrację **MQTT** — kliknij
   **Konfiguruj** i potwierdź (używa danych z dodatku Mosquitto).

## Krok 2 — dodaj repozytorium dodatków

**Ustawienia → Dodatki → Sklep dodatków** → menu **⋮** → **Repozytoria** → dodaj
`https://github.com/rutkowskikorneliusz/hoymiles-hit-modbus` → Zamknij.

## Krok 3 — zainstaluj i skonfiguruj dodatek

1. W sklepie dodatków pojawi się sekcja z repozytorium i pozycją **Hoymiles HIT to MQTT**
   (jeśli nie: **⋮ → Sprawdź aktualizacje**).
2. **Zainstaluj** (pierwsza instalacja buduje obraz — minutę lub dwie na Raspberry Pi).
3. Zakładka **Konfiguracja**:

   | Opcja | Znaczenie |
   | --- | --- |
   | `host` | `auto` = szukanie po numerze seryjnym (ARP, potem skan podsieci). Jeśli masz rezerwację DHCP dla sticka, wpisz jego IP — wtedy dodatek łączy się tylko z tym adresem (bez skanowania sieci) i przy braku odpowiedzi ponawia próbę co 15 s … 5 min. |
   | `serial` | numer seryjny falownika (S/N z tabliczki albo z dziennika dodatku); gdy podany, znaleziony host jest potwierdzany po S/N. Puste = pierwszy znaleziony falownik SunSpec. |
   | `interval` | co ile sekund odczyt; 10 s to dobry kompromis (stick odpowiada ~1 s na 2 transakcje) |
   | `device_name` | nazwa urządzenia w HA |
   | `base_topic` | stan idzie na `hoymiles/state`, dostępność na `hoymiles/availability` |
   | `log_level` | `debug` wypisuje każdy odczyt; potem wróć do `info` |
   | `extended_registers` | `true` = czytaj pełny katalog (~340 rejestrów) co `registers_every` cykli |
   | `registers_every` | 6 = przy `interval: 10` katalog co minutę (~18 transakcji) |
   | `registers_enabled_by_default` | `false` = encje katalogu wyłączone, włączasz wybrane w HA |
   | `allow_writes` | `false`. `true` = encje `number`/`select` dla 13 ustawień baterii / EMS (walidacja: zakres, rozdzielczość, min_soc < max_soc, odczyt kontrolny) |
   | `tariff` | taryfa: `G11` (domyślnie), `G12`, `G12w`, `G13` — patrz krok 8 |
   | `vat_pct` | VAT doliczany do stawek netto (23) |
   | `tariff_g11`, `tariff_g12`, `tariff_g12w`, `tariff_g13` | stawki netto zł/kWh z faktury dla każdej taryfy (liczy się blok wybranej); w G12 / G12w także `offpeak_hours` — godziny tańszej strefy, np. `13-15,22-6`. Domyślnie ENEA 2026 (G13: przykład Tauron) — do zweryfikowania z fakturą |
   | `mqtt_override` | zostaw `enabled: false` — dane brokera przychodzą z Supervisora. Włącz tylko, gdy broker jest poza HA. |

4. Zakładka **Informacje**: włącz **Uruchamiaj przy starcie** i **Watchdog**, kliknij **Uruchom**.
5. Zakładka **Dziennik** — powinno być:

   ```
   INFO Pobieram dane brokera MQTT z Supervisora (dodatek Mosquitto)
   INFO połączono z brokerem core-mosquitto:1883
   INFO falownik pod 192.168.1.50:502
   INFO pełny katalog: 342 rejestrów w 18 odczytach co 6 cykli; zapis wyłączony
   INFO opublikowano discovery dla 4xx encji
   ```

   Jeśli zamiast tego jest `inverter not at ... -- searching the network`, skrypt
   skanuje podsieć (do minuty). Gdy stick w ogóle nie odpowiada, dostaniesz ten sam
   komunikat o braku falownika, a dodatek będzie próbował dalej co 15 s → 5 min.

## Krok 4 — sprawdź encje

**Ustawienia → Urządzenia i usługi → MQTT → 1 urządzenie** → **Falownik Hoymiles HIT**.
Zobaczysz około 70 encji podstawowych (plus ~340 wyłączonych encji katalogu); najważniejsze:

| Encja | Co to jest |
| --- | --- |
| `sensor.hoymiles_hit_pv_power` | moc PV łącznie (0x00BF) oraz `pv1/pv2/pv3_power` per MPPT |
| `sensor.hoymiles_hit_battery_soc` | SOC baterii (%) |
| `sensor.hoymiles_hit_battery_power` | moc baterii DC: **dodatnia = rozładowanie, ujemna = ładowanie** |
| `sensor.hoymiles_hit_battery_charge_power` / `_discharge_power` | to samo rozbite na dwa nieujemne sygnały (wygodne do kart i automatyzacji) |
| `sensor.hoymiles_hit_load_power` | zużycie domu, moc czynna (suma 0x005C–0x005E = 0x00B6, jak w S-Miles) |
| `sensor.hoymiles_hit_ac_output_power` | moc wyjściowa falownika (suma faz) |
| `sensor.hoymiles_hit_grid_power` | sieć, **wyliczana** = AC out − zużycie; dodatnia = oddawanie. Do tego `grid_export_power` / `grid_import_power`. |
| `sensor.hoymiles_hit_efficiency` | sprawność PV→AC (%) |
| `sensor.hoymiles_hit_*_energy` | liczniki kWh (`total_increasing`) — patrz krok 5 |
| `sensor.hoymiles_hit_battery_voltage` / `_battery_current` | napięcie (rejestr 46) i prąd (48–49) baterii |
| diagnostyczne | napięcia/prądy faz i MPPT, moc bierna, częstotliwości, temperatury, stan falownika, limit mocy, adres IP, licznik błędów |
| `sensor.hoymiles_hit_reg_*` | katalog rejestrów, nazwy `Etykieta [adres]`; domyślnie wyłączone |
| `text.hoymiles_hit_scan_request` / `sensor.hoymiles_hit_scan_result` | skaner: wpisz np. `3:4103-4200`, wynik w atrybutach |
| `number.hoymiles_hit_set_*`, `select.hoymiles_hit_set_ems_mode` | ustawienia (tylko z `allow_writes`); wynik w `sensor.hoymiles_hit_write_result` |

Kiedy falownik nie odpowiada 3 razy z rzędu, dodatek publikuje `offline` i encje
przechodzą w **niedostępne** zamiast pokazywać stare wartości. Po 6 błędach szuka
falownika od nowa (nowy adres z DHCP, restart sticka).

Podgląd surowych danych: **Ustawienia → Urządzenia i usługi → MQTT → Konfiguruj →
Nasłuchuj tematu** `hoymiles/state` (płaski JSON, to z niego biorą się encje)
albo `hoymiles/live` (pełny słownik z `read_live()` jak w `--json`).

## Krok 5 — Energy Dashboard

Falownik nie ma rejestrów energii (albo ich nie znamy), więc dodatek sam
integruje moc do kWh metodą trapezów (co próbkę, przerwy > 2 min nie są
zasypywane). Liczniki są zapisywane
w `/data` dodatku i przeżywają restart. Ponieważ mają `state_class:
total_increasing`, HA sam robi z nich statystyki godzinowe.

**Ustawienia → Panele → Energia** (lub *Ustawienia → Energia*):

| Sekcja | Encja |
| --- | --- |
| **Sieć elektryczna → Zużycie z sieci** | `sensor.hoymiles_hit_grid_import_energy` |
| **Sieć elektryczna → Zwrót do sieci** | `sensor.hoymiles_hit_grid_export_energy` |
| **Panele słoneczne → Produkcja** | `sensor.hoymiles_hit_pv_energy` |
| **Magazyn energii → Energia do baterii** | `sensor.hoymiles_hit_battery_charge_energy` |
| **Magazyn energii → Energia z baterii** | `sensor.hoymiles_hit_battery_discharge_energy` |

Po dodaniu poczekaj do pełnej godziny — Energy Dashboard rysuje słupki
z statystyk godzinowych, więc pierwsze dane pojawią się po ~1 h. Encja
`load_energy` nie jest potrzebna w panelu (HA liczy zużycie sam z bilansu), ale
jest dostępna do własnych wykresów.

Dwie uwagi o dokładności, przeniesione z komentarzy w `hoymiles_hit.py`:
sieć jest **wyliczana**, nie mierzona, więc import/eksport dziedziczą błąd
z pomiaru zużycia; SOC jest oznaczony w kodzie jako tentative.

## Krok 6 (opcjonalnie) — karta na dashboardzie

```yaml
type: vertical-stack
cards:
  - type: gauge
    entity: sensor.hoymiles_hit_battery_soc
    name: Bateria
    min: 0
    max: 100
    severity: { green: 60, yellow: 30, red: 0 }
  - type: entities
    title: Falownik Hoymiles
    entities:
      - sensor.hoymiles_hit_pv_power
      - sensor.hoymiles_hit_load_power
      - sensor.hoymiles_hit_grid_power
      - sensor.hoymiles_hit_battery_power
      - sensor.hoymiles_hit_efficiency
      - sensor.hoymiles_hit_temp_heatsink
  - type: history-graph
    hours_to_show: 24
    entities:
      - sensor.hoymiles_hit_pv_power
      - sensor.hoymiles_hit_load_power
```

Jeszcze lepiej wygląda to w karcie **Power Flow Card Plus** (HACS) — podaj jej
`pv_power`, `load_power`, `grid_power` i `battery_power`; znaki są zgodne
z jej konwencją (bateria: + rozładowanie, sieć: + eksport → w karcie ustaw
`invert` odpowiednio).

## Krok 7 — prognoza produkcji (opcjonalnie)

Włącz `forecast.enabled` i wpisz współrzędne instalacji (`forecast.lat` / `forecast.lon`).
Dodatek pobiera z Open-Meteo nasłonecznienie godzinowe (7 dni wstecz + 2 do przodu),
dopasowuje „waty na W/m²” do tego, co dach naprawdę wyprodukował, i mnoży przez prognozę.
Historię produkcji zbiera sam w `/data/hoymiles2mqtt_hours.json`, więc prognoza
nabiera trafności po kilku słonecznych dniach. Odświeża co 30 min i publikuje na
`hoymiles/forecast` oraz jako sensory: `Prognoza PV dziś`, `Prognoza PV do końca dnia`,
`Prognoza PV jutro`, `Prognoza nadwyżki dziś`, `Okno nadwyżki dziś` (+ kalibracja i R² w diagnostyce).

## Krok 8 — koszty (taryfa G11 / G12 / G12w / G13) i przychód z net-billingu (RCE)

**Pobór.** Opcja `tariff` wybiera taryfę (`G11` domyślnie, `G12`, `G12w`, `G13`); liczą się
tylko stawki z bloku tej taryfy (`tariff_g11`, `tariff_g12`, `tariff_g12w`, `tariff_g13`).
Dodatek publikuje `Taryfa`, `Strefa taryfy`, `Cena poboru` (zł/kWh brutto) i `Zmiana strefy o`
(przy G11 pusta — jedna strefa). Stawka = suma składników zmiennych **netto** za kWh
(energia z akcyzą + sieciowa zmienna + jakościowa + OZE + kogeneracyjna), VAT (`vat_pct`)
dolicza dodatek. Opłaty stałe (handlowa, mocowa, abonament, sieciowa stała) nie zależą od
zużycia i nie są w cenie za kWh.

Domyślne stawki G11 / G12 / G12w: **ENEA 2026, stan na 02.12.2026 — do zweryfikowania
z fakturą** (zł/kWh netto; wspólne: akcyza 0,0050 + jakościowa 0,0332 od 01.02.2026 +
OZE 0,0073 + kogeneracyjna 0,0030 = 0,0485):

| Taryfa / strefa | Godziny | energia | dystrybucja zmienna | netto | brutto |
| --- | --- | --- | --- | --- | --- |
| G11 całodobowa | cała doba | 0,4980 | 0,2456 | 0,7921 | **0,974** |
| G12 dzienna | reszta doby | 0,5779 | 0,2779 | 0,9043 | **1,112** |
| G12 nocna | 13–15, 22–6, każdy dzień | 0,3369 | 0,0913 | 0,4767 | **0,586** |
| G12w szczytowa | dni robocze 6–21 | 0,6518 | 0,2702 | 0,9705 | **1,194** |
| G12w pozaszczytowa | dni robocze 21–6 + soboty, niedziele, święta | 0,3465 | 0,0813 | 0,4763 | **0,586** |

Źródła: energia — [taryfa Enea S.A. dla grupy G](https://www.enea.pl/media/6583/taryfa-energii-elektrycznej-dla-odbiorcow-w-grupie-taryfowej-g-od-01012026-r.pdf),
pkt 5 (decyzja URE DRE.WRE.4211.51.8.2025.TG z 17.12.2025, od 01.01.2026; ceny bez VAT
i akcyzy, zmiana taryfy z 17.11.2026 nie zmieniła cen za kWh); dystrybucja —
[wyciąg z taryfy Enea Operator](https://www.operator.enea.pl/media/3988/enea-operatorwyciag-z-taryfy01022026-31122026pdf.pdf),
pkt 7.2, 7.7–7.9 (decyzja URE DRE.WRE.4211.52.11.2025.TG z 17.12.2025); strefy — pkt 2.2.5
(G12w) i 2.2.7 (G12: taryfa podaje tylko okna 8 h w 22–7 i 2 h w 13–17, godziny 13–15 i 22–6
z FAQ Enea Operator). Inny OSD ma inne godziny — ustaw `offpeak_hours` (np. `13-15,22-6`).

Enea Operator: liczniki niezsynchronizowane z czasem letnim chodzą cały rok wg czasu
zimowego (pkt 2.2.12) — latem strefy na zegarze przesuwają się wtedy o +1 h. Sprawdź
na liczniku / fakturze i w razie potrzeby przesuń `offpeak_hours`.

**G13** (`tariff_g13`, strefy jak dotychczas): szczyt przedpołudniowy 7–13, popołudniowy
19–22 (IV–IX) / 16–21 (X–III) w dni robocze, reszta + weekendy i święta to pozostałe godziny.
Enea nie ma G13 dla gospodarstw domowych (tylko G13active), więc domyślne stawki to dalej
przykład Tauron G13 2026: 0,7336 / 1,2130 / 0,5069 netto → **0,902 / 1,492 / 0,624** brutto.

W **Ustawienia → Panele → Energia → Sieć elektryczna → ołówek** →
„Śledzenie kosztów” → **Użyj encji z bieżącą ceną** → `sensor.hoymiles_hit_import_price`.

**Zwrot do sieci.** W net-billingu depozyt = energia oddana × RCE (rynkowa
cena godzinowa z PSE; RCEm na fakturze to jej miesięczna średnia). Zainstaluj
z HACS integrację **RCE PSE** (repozytorium `Lewa-Reka/ha-rce-pse`):
HACS → wyszukaj „RCE PSE” → Pobierz → restart HA → **Dodaj integrację → RCE PSE**;
w opcjach ustaw jednostkę **PLN/kWh**. Potem w tym samym oknie sieci:
„Śledzenie zwrotu” → **Użyj encji z bieżącą ceną** → `sensor.rce_pse_cena`.


---

## Alternatywa: zwykły Linux / Mac + systemd zamiast dodatku

Most można uruchomić poza HAOS (dowolny Linux / macOS), skrypt działa samodzielnie:

```
pip3 install paho-mqtt            # jedyna zależność poza biblioteką standardową
python3 hoymiles2mqtt.py --once   # jeden odczyt, JSON stanu, bez MQTT — test
python3 hoymiles2mqtt.py --mqtt-host homeassistant.local --mqtt-user mqtt --mqtt-password '***' \
    --state-file ~/.local/share/hoymiles2mqtt_energy.json --interval 10
```

W HA musisz wtedy założyć użytkownika MQTT: **Ustawienia → Osoby → Użytkownicy → Dodaj**
(np. `mqtt`, bez uprawnień administratora) — Mosquitto z HA akceptuje konta HA.
Broker musi być osiągalny z zewnątrz, czyli port 1883 na `homeassistant.local`
(dodatek Mosquitto domyślnie go wystawia).

Linux, systemd (plik `hoymiles2mqtt.service` jest w tym katalogu):

```
sudo mkdir -p /opt/hoymiles2mqtt && sudo cp hoymiles2mqtt.py hoymiles_hit.py registers.py hoymiles_g3_catalog.py hoymiles_forecast_ha.py tariff.py /opt/hoymiles2mqtt/
sudo cp hoymiles2mqtt.service /etc/systemd/system/
sudo nano /etc/systemd/system/hoymiles2mqtt.service     # wpisz MQTT_HOST / MQTT_USER / MQTT_PASSWORD
sudo systemctl daemon-reload
sudo systemctl enable --now hoymiles2mqtt
journalctl -u hoymiles2mqtt -f
```

Docker (dowolny host):

```
docker build --build-arg BUILD_FROM=ghcr.io/home-assistant/amd64-base:3.20 -t hoymiles2mqtt .
docker run -d --name hoymiles2mqtt --restart unless-stopped --network host \
  -e MQTT_HOST=homeassistant.local -e MQTT_USER=mqtt -e MQTT_PASSWORD='***' \
  -e HOYMILES_HOST=auto -e POLL_INTERVAL=10 -v hoymiles2mqtt-data:/data \
  --entrypoint python3 hoymiles2mqtt /app/hoymiles2mqtt.py
```

(`run.sh` z bashio działa tylko pod Supervisorem HA, stąd `--entrypoint python3` i zmienne
środowiskowe podane wprost.)

## Rozwiązywanie problemów

| Objaw | Co sprawdzić |
| --- | --- |
| `Brak brokera MQTT` w dzienniku | dodatek Mosquitto nie działa albo nie jest zainstalowany |
| encje `niedostępne`, w dzienniku `timeout (fc=4 ...)` | drugi klient Modbus (logger, S-Miles Toolkit, monitor w terminalu) — zostaw jeden; albo stick po restarcie: odczekaj 2 min |
| `Connection refused` na 502 / `could not find an inverter` przy sticku na Wi-Fi | Modbus działa tylko po kablu LAN — podłącz stick kablem |
| `could not find an inverter with serial ...` | stick offline lub w innej podsieci niż HA; w opcjach wpisz `host` na sztywno i zrób rezerwację DHCP |
| encje są, ale bez wartości | *Nasłuchuj tematu* `hoymiles/state` — jeśli JSON przychodzi, przeładuj integrację MQTT |
| liczniki kWh skoczyły / chcesz wyzerować | zatrzymaj dodatek, usuń `/data/hoymiles2mqtt_energy.json` (przez SSH: `ls /mnt/data/supervisor/addons/data/local_hoymiles2mqtt/`), uruchom; w Energy Dashboard HA ignoruje spadek licznika (`total_increasing`) |
| `FC4 3200-3224: 3 failures in a row, skipping` | tego bloku nie ma na Twoim falowniku (np. brak ładowarki EV) — informacja, nie błąd |
| zapis `rejected (...)` / `failed (...)` | powód w `sensor.hoymiles_hit_write_result`; `failed` = stick lub falownik nie przyjął zapisu |
| chcesz zmienić nazwy encji | rób to w HA (ikona ołówka przy encji) — `unique_id` jest stałe, więc zmiany przeżyją restarty |
