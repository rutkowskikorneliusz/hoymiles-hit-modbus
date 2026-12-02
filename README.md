# Hoymiles HIT / G3 → Home Assistant (Modbus TCP)

Dodatek Home Assistant i moduł Pythona do lokalnej obsługi falowników hybrydowych
**Hoymiles HIT / G3** (np. HIT-10L-G3) przez stick **DTS-WL-G3** — Modbus TCP, port 502,
bez chmury.

- **Odczyt:** PV per MPPT, fazy AC, zużycie domu, bateria (SOC, napięcie, prąd, moc),
  licznik sieci, BMS, liczniki energii falownika, mapy błędów, ustawienia — razem
  ponad **350 rejestrów**, każdy jako encja w HA (MQTT Discovery).
- **Zapis (opcjonalny):** 13 ustawień baterii i trybu EMS jako encje `number` / `select`,
  z walidacją zakresu, rozdzielczości i spójności oraz odczytem kontrolnym po zapisie.
- **Skaner rejestrów:** wpisujesz zakres w HA (np. `3:4103-4200`), dodatek czyta go
  i pokazuje, co odpowiada i czego nie ma jeszcze w mapie.
- Do tego (z projektu bazowego): liczniki kWh do panelu **Energia**, prognoza PV
  (Open-Meteo + kalibracja), strefy i ceny taryfy **G11 / G12 / G12w / G13**, automatyczne odnajdywanie
  sticka po zmianie adresu IP.

> **EN:** Home Assistant add-on for Hoymiles HIT / G3 hybrid inverters over Modbus TCP
> (DTS-WL-G3 stick): 350+ registers as MQTT-discovered entities, opt-in validated writes
> of battery/EMS settings, and an in-HA register range scanner. Docs below are in Polish.

---

## Spis treści

1. [Skąd to jest — źródła i podziękowania](#1-skąd-to-jest--źródła-i-podziękowania)
2. [Co działa, a co nie jest sprawdzone](#2-co-działa-a-co-nie-jest-sprawdzone)
3. [Czego potrzebujesz](#3-czego-potrzebujesz)
4. [Instalacja w Home Assistant](#4-instalacja-w-home-assistant)
5. [Opcje dodatku](#5-opcje-dodatku)
6. [Encje w Home Assistant](#6-encje-w-home-assistant)
7. [Zapis ustawień i walidacja](#7-zapis-ustawień-i-walidacja)
8. [Skaner rejestrów](#8-skaner-rejestrów)
9. [Tematy MQTT](#9-tematy-mqtt)
10. [Użycie bez Home Assistant (CLI)](#10-użycie-bez-home-assistant-cli)
11. [Jak to działa w środku](#11-jak-to-działa-w-środku)
12. [Mapa rejestrów i poprawki](#12-mapa-rejestrów-i-poprawki)
    - [Dashboard](#dashboard)
13. [Testy](#13-testy)
14. [Rozwiązywanie problemów](#14-rozwiązywanie-problemów)
15. [Licencja](#15-licencja)

---

## 1. Skąd to jest — źródła i podziękowania

To repozytorium łączy trzy niezależne projekty. Nie jest forkiem na GitHubie, ale
kod i wiedza pochodzą z nich — każdy jest na licencji MIT:

| Źródło | Co z niego pochodzi |
|---|---|
| [**strzempa/hoymiles-dts-modbus**](https://github.com/strzempa/hoymiles-dts-modbus) (dodatek `hoymiles2mqtt` 1.1.6) | **Baza tego repo:** dodatek HA, klient Modbus TCP odporny na kaprysy sticka, odnajdywanie sticka po S/N / MAC, SunSpec (S/N, stany, temperatury, limit mocy), reverse engineering bloku producenta `0x0000–0x00FF`, liczniki kWh, prognoza PV, taryfa G13, dokumenty [`hoymiles-hardware.md`](hoymiles-hardware.md) i [`home-assistant.md`](home-assistant.md). |
| [**hoymiles-g3-modbus-tcp**](https://pypi.org/project/hoymiles-g3-modbus-tcp/) 0.4.0 (PyPI) | **Katalog rejestrów G3** (275 pól: licznik sieci `1800+`, licznik PV `1850+`, BMS `1900+`, liczniki energii `2000+`, przepływy `2150+`, przegląd i mapy błędów `30000+`, ustawienia), lista rejestrów **bezpiecznych do zapisu** i ich granice. Plik katalogu jest skopiowany bez zmian: [`hoymiles2mqtt/hoymiles_g3_catalog.py`](hoymiles2mqtt/hoymiles_g3_catalog.py) (licencja: [`LICENSE-hoymiles-g3-modbus-tcp`](hoymiles2mqtt/LICENSE-hoymiles-g3-modbus-tcp)). Ta biblioteka sama opiera się na dokumentacji rejestrów autorstwa *Kaluzaburza* (Hoymiles_HIT_xxL_G3_ModBus). |
| [**isjo-org/ha-hoymiles-modbus**](https://github.com/isjo-org/ha-hoymiles-modbus) | Przepisana oficjalna nota **„Energy Storage MODBUS Protocol Map V1.5”** Hoymiles: blok `1021–1095` (typ baterii, w tym *Lead-Acid*, limity BMS, licznik), blok **ładowarki EV** `3200–3224`, poprawne adresy zasilań `117` (5 V) / `118` (3,3 V), licznik ponownych połączeń `210`. |

Porównanie wszystkich trzech map — co który projekt wnosi, części wspólne i konflikty —
jest w [`REGISTERS.md`](REGISTERS.md). Oryginalne notatki z reverse engineeringu bloku
producenta (z dopiskami, co się okazało inaczej) są w
[`docs/vendor-block-notes.md`](docs/vendor-block-notes.md).

Wielkie podziękowania autorom wszystkich trzech projektów — bez ich pomiarów i opisów
ten dodatek by nie powstał.

---

## 2. Co działa, a co nie jest sprawdzone

Uczciwie: część rzeczy jest sprawdzona na prawdziwym falowniku, część tylko na atrapie
sticka w testach.

| Funkcja | Stan |
|---|---|
| Odczyt bloku producenta, SunSpec, liczniki kWh, prognoza, G13 | ✅ działa na HIT-10L-G3 (fw 10502) — kod z projektu bazowego |
| Napięcie baterii z `46`, prąd z `48–49`, szyna DC `58–60` | ✅ zgodne z mapą G3 i z pomiarami z projektu bazowego (`46` = 50–57 V przy pakiecie 16S LFP) |
| Pełny katalog (licznik sieci, BMS, energia, błędy, ustawienia) | 🟡 mapa z `hoymiles-g3-modbus-tcp` (sprawdzona przez jej autora na G3); przez stick DTS-WL-G3 **nie była jeszcze czytana** — bloki, których stick nie obsługuje, dodatek sam wyłącza (patrz [§11](#11-jak-to-działa-w-środku)) |
| Blok V1.5 `1021–1095` i ładowarka EV `3200–3224` | 🟡 z oficjalnej noty V1.5; na G3 bez ładowarki blok EV nie odpowiada — to normalne |
| Zapis ustawień (FC16) | ⚠️ ramka i walidacja przetestowane na atrapie; **na prawdziwym falowniku nie testowane**. Nie wiadomo, czy stick DTS-WL-G3 przepuszcza zapis — dlatego zapis jest domyślnie wyłączony |
| Skaner rejestrów | ✅ na atrapie; na sticku działa tak samo jak zwykły odczyt |
| Zapis limitu mocy SunSpec (model 704) | ❌ nie zaimplementowany (tylko odczyt) |
| Modbus RTU (RS485), falowniki G1/G2 | ❌ poza zakresem — tylko Modbus TCP i układ G3 |

---

## 3. Czego potrzebujesz

**Sprzęt**

- Falownik hybrydowy **Hoymiles HIT / G3** (testowany HIT-10L-G3, 3 MPPT, bateria LFP 16 kWh).
- Stick **DTS-WL-G3** podłączony **kablem LAN** do tej samej sieci co Home Assistant —
  **Modbus TCP działa tylko przez Ethernet, nie przez Wi-Fi** (szczegóły niżej).
- Komputer z **Home Assistant OS** albo **Supervised** (dodatki). Raspberry Pi 4/5, NUC,
  maszyna wirtualna — wystarczy cokolwiek `aarch64` / `amd64`.
- Najlepiej **rezerwacja DHCP** dla sticka w routerze (start bez szukania).

**Oprogramowanie**

- Dodatek **Mosquitto broker** i integracja **MQTT** w HA.
- Nic więcej — obraz dodatku ma Pythona i `paho-mqtt`; reszta to biblioteka standardowa.

> [!IMPORTANT]
> **Stick musi być podłączony kablem LAN.** DTS-WL-G3 udostępnia Modbus TCP (port 502)
> tylko przez gniazdo Ethernet. Po Wi-Fi stick rozmawia wyłącznie z chmurą S-Miles,
> a port 502 odrzuca połączenia (`Connection refused`) — potwierdzone na HIT z firmware
> 2026 i opisane przez autora `hoymiles-g3-modbus-tcp`. Nie ma routera przy falowniku?
> Kabel ze sticka do mostka Wi-Fi→LAN: gniazdo LAN wzmacniacza (np. TP-Link RE200),
> adaptery powerline albo mały router w trybie klienta.

**Ważne:** stick obsługuje **jednego klienta Modbus naraz**. Wyłącz inne loggery,
integracje Modbus czy skrypty, które czytają ten sam stick — inaczej oba dostaną ucięte
odpowiedzi. Aplikacja S-Miles (chmura) nie przeszkadza.

Szczegóły sticka, sieci i diagnostyki: [`hoymiles-hardware.md`](hoymiles-hardware.md).

---

## 4. Instalacja w Home Assistant

[![Dodaj repozytorium do Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Frutkowskikorneliusz%2Fhoymiles-hit-modbus)

1. **Broker MQTT:** Ustawienia → Dodatki → Sklep → **Mosquitto broker** → Zainstaluj →
   Uruchom. Potem Ustawienia → Urządzenia i usługi → wykryta integracja **MQTT** → Konfiguruj.
2. **Repozytorium:** Ustawienia → Dodatki → Sklep → **⋮ → Repozytoria** → dodaj
   `https://github.com/rutkowskikorneliusz/hoymiles-hit-modbus` (albo kliknij przycisk wyżej).
3. **Dodatek:** w sklepie pojawi się **Hoymiles HIT to MQTT** → Zainstaluj (pierwszy raz
   buduje obraz, 1–2 min).
4. **Konfiguracja:** zostaw `host: auto` albo wpisz IP sticka; resztę opcji opisuje
   [§5](#5-opcje-dodatku). Na start zostaw `allow_writes: false`.
5. **Uruchom** i otwórz zakładkę **Dziennik**. Powinno być:
   ```
   falownik pod 192.168.1.50:502
   pełny katalog: 3xx rejestrów w NN odczytach co 6 cykli; zapis wyłączony
   opublikowano discovery dla 4xx encji
   ```
6. W **Ustawienia → Urządzenia i usługi → MQTT** pojawi się urządzenie **Falownik Hoymiles HIT**.
7. **Panel Energia:** Ustawienia → Panele → Energia — podepnij liczniki (opis w
   [`hoymiles2mqtt/DOCS.md`](hoymiles2mqtt/DOCS.md#krok-5--energy-dashboard)).

Bez Home Assistant OS (zwykły Linux): unit systemd [`hoymiles2mqtt/hoymiles2mqtt.service`](hoymiles2mqtt/hoymiles2mqtt.service)
i zmienne środowiskowe z [§5](#5-opcje-dodatku).

---

## 5. Opcje dodatku

| Opcja | Domyślnie | Zmienna środowiskowa | Znaczenie |
|---|---|---|---|
| `host` | `auto` | `HOYMILES_HOST` | IP sticka albo `auto`. Konkretne IP = tylko ten adres, bez skanowania (przy braku odpowiedzi ponawia co 15 s … 5 min). `auto` = szukanie po S/N: ARP, potem skan podsieci |
| `serial` | puste | `HOYMILES_SERIAL` | S/N falownika do potwierdzenia hosta; puste = pierwszy falownik SunSpec |
| `interval` | `10` | `POLL_INTERVAL` | co ile sekund odczyt podstawowy (2 transakcje) |
| `device_name` | `Falownik Hoymiles HIT` | `DEVICE_NAME` | nazwa urządzenia w HA |
| `base_topic` | `hoymiles` | `MQTT_BASE_TOPIC` | prefiks tematów MQTT |
| `log_level` | `info` | `LOG_LEVEL` | `debug` pokazuje każdy odczyt |
| `extended_registers` | `true` | `EXTENDED_REGISTERS` | czytaj pełny katalog rejestrów |
| `registers_every` | `6` | `REGISTERS_EVERY` | katalog co N cykli (6 × 10 s = co minutę); to ~18 transakcji, więc nie za często |
| `registers_enabled_by_default` | `false` | `REGISTERS_ENABLED_BY_DEFAULT` | encje katalogu od razu włączone; domyślnie są wyłączone i włączasz tylko te, które chcesz |
| `allow_writes` | `false` | `ALLOW_WRITES` | encje `number`/`select` do zmiany ustawień (wymaga `extended_registers`) |
| `forecast.*` | wyłączone | `FORECAST_*` | prognoza PV (szerokość/długość geogr.) |
| `tariff` | `G11` | `TARIFF` | taryfa: `G11`, `G12`, `G12w` albo `G13` |
| `vat_pct` | `23` | `VAT_PCT` | VAT doliczany do stawek netto |
| `tariff_g11.price` | `0.7921` (Enea 2026) | `G11_PRICE` | stawka netto całodobowa |
| `tariff_g12.*` | `0.9043` / `0.4767`, `13-15,22-6` (Enea 2026) | `G12_PRICE_PEAK`, `G12_PRICE_OFFPEAK`, `G12_OFFPEAK_HOURS` | stawki netto strefy dziennej / nocnej i godziny strefy nocnej |
| `tariff_g12w.*` | `0.9705` / `0.4763`, `21-6` (Enea 2026) | `G12W_PRICE_PEAK`, `G12W_PRICE_OFFPEAK`, `G12W_OFFPEAK_HOURS` | jak G12; godziny pozaszczytowe w dni robocze, soboty, niedziele i święta całe pozaszczytowe |
| `tariff_g13.*` | stawki Tauron 2026 | `PRICE_MORNING_PEAK`, `PRICE_EVENING_PEAK`, `PRICE_OFFPEAK` | ceny netto stref G13 z faktury (Enea nie ma G13 dla gospodarstw) |
| `mqtt_override.*` | wyłączone | `MQTT_*` | własny broker zamiast Mosquitto z Supervisora |

Stawki taryf to suma składników **zmiennych netto** za kWh (energia z akcyzą + sieciowa
zmienna + jakościowa + OZE + kogeneracyjna); VAT dolicza dodatek. Domyślne G11 / G12 / G12w
to **ENEA 2026, stan na 02.12.2026** — wartości do zweryfikowania z fakturą:
energia z [taryfy Enea S.A. dla grupy G](https://www.enea.pl/media/6583/taryfa-energii-elektrycznej-dla-odbiorcow-w-grupie-taryfowej-g-od-01012026-r.pdf)
(decyzja URE DRE.WRE.4211.51.8.2025.TG z 17.12.2025) + akcyza 0,005 zł/kWh,
dystrybucja z [taryfy Enea Operator](https://www.operator.enea.pl/media/3988/enea-operatorwyciag-z-taryfy01022026-31122026pdf.pdf)
(decyzja URE DRE.WRE.4211.52.11.2025.TG z 17.12.2025, pkt 7.2 i 7.7–7.9). Szczegóły
i godziny stref: [`hoymiles2mqtt/DOCS.md`](hoymiles2mqtt/DOCS.md), krok 8.

---

## 6. Encje w Home Assistant

Wszystko jest jednym urządzeniem. Trzy grupy encji:

**Podstawowe (zawsze, co `interval`)** — z bloku producenta i SunSpec: moc PV i per MPPT,
napięcia/prądy MPPT, moc/napięcie/prąd faz AC, zużycie domu per faza, moc sieci
(wyliczona: AC − dom), bateria (SOC, moc, ładowanie/rozładowanie, **napięcie, prąd**),
temperatury, stan falownika, limit mocy, liczniki kWh (całkowane), prognoza, taryfa (G11 / G12 / G12w / G13).

**Katalog rejestrów (co `registers_every` cykli)** — każdy rejestr z mapy jako
osobny sensor w kategorii *diagnostyka*, nazwany `Etykieta [adres]` (ustawienia:
`[H adres]`). Przykłady:

| Grupa | Adresy | Przykładowe encje |
|---|---|---|
| Licznik sieci (zewnętrzny) | `1800–1827` | moc czynna/bierna per faza, napięcia, energia zakupiona/sprzedana — **prawdziwy pomiar wymiany z siecią**, jeśli masz licznik Hoymiles |
| Licznik PV (zewnętrzny) | `1850–1877` | produkcja falownika on-grid na tym samym przyłączu |
| BMS | `1900–1923` | typ baterii, SOC, SOH, napięcie BMS, temperatury ogniw, limity |
| Energia | `2000–2138` | liczniki lifetime i dzisiejsze: PV, sieć, bateria, dom, per faza / string |
| Przepływy | `2150–2180` | chwilowe przepływy energii |
| Przegląd i błędy | `30000–30029` | stan systemu, sumy mocy, 6 map błędów rozpisanych na nazwy (np. „Battery over-temperature”) |
| Ustawienia | `258–6049` (FC03) | GCF, tryb EPS, typ baterii, pojemność, limity SOC, tryb EMS, topologia |
| V1.5 / EV | `1021–1095`, `3200–3224` | typ baterii (Li-ion / Lead-Acid), limity BMS, ładowarka EV |
| Diagnostyka | `0–243` | szyna DC, port generatora, temperatury radiatorów, zasilania pomocnicze, wentylatory, DC inject, izolacja |

Encje katalogu są **domyślnie wyłączone** (żeby nie zalać rekordera ~350 encjami).
Włączasz je w: urządzenie → *encje ukryte/wyłączone* → wybierz → *Włącz*. Wartości
z mapami bitowymi pokazują nazwy aktywnych błędów albo `OK`; rejestry stanu — etykietę
(np. `Grid on`).

**Sterowanie i narzędzia (kategoria *konfiguracja*)** — ustawienia do zapisu (tylko z
`allow_writes`), pole skanera i wynik skanu, wynik ostatniego zapisu.


### Dashboard

Gotowy panel na samych wbudowanych kartach HA (bez HACS): [`dashboards/hoymiles.yaml`](dashboards/hoymiles.yaml).
Ustawienia → Panele → **Dodaj panel** → *Nowy panel od zera* → otwórz → ołówek → **⋮ → Edytor kodu YAML** → wklej plik → Zapisz.

| Sekcja | Co pokazuje |
|---|---|
| **Teraz** | przepływ energii w jednym zdaniu (PV, dom, bateria ładuje/rozładowuje, sieć pobiera/oddaje), udział własnej energii w zużyciu domu, kafelki PV / dom / pobór / oddawanie, w nagłówku połączenie z siecią i stan falownika |
| **Bateria** | wskaźnik SOC (czerwony < 20 %, żółty < 40 %), moc ładowania i rozładowania, napięcie, prąd |
| **Dziś** | energia od północy: PV, dom, pobór, oddanie, do/z baterii; prognoza PV (gdy włączona) |
| **Wykresy** | moc z 24 h, SOC z 24 h, energia dzienna z 7 dni (słupki) |
| **Taryfa** | wybrana taryfa, bieżąca strefa, cena poboru, godzina zmiany strefy |
| **Bateria (BMS)** | SOH, pojemność, temperatury ogniw, stan BMS (encje z katalogu) |
| **Stan i alarmy** | zielony „Brak aktywnych alarmów” albo czerwona lista aktywnych błędów z 6 map bitowych; stan systemu, temperatura radiatora, sprawność, błędy odczytu, limit mocy |
| **Sterowanie** | tylko przy `allow_writes`: tryb EMS i 12 ustawień, wynik ostatniego zapisu |
| **Szczegóły** | MPPT i fazy |
| **Skaner rejestrów** | pole zakresu, wynik i tabela adres / wartość / hex / klucz (❓ = spoza mapy) |

Sekcje *Bateria (BMS)* i *Stan i alarmy* korzystają z encji katalogu, które są domyślnie
wyłączone — ich lista jest w nagłówku pliku; włącz je raz w ustawieniach urządzenia.
Wymaga HA 2024.10+. Panel zakłada domyślne `device_id: hoymiles_hit`.

**Wariant z animowanym przepływem energii:** [`dashboards/hoymiles-power-flow.yaml`](dashboards/hoymiles-power-flow.yaml)
— to samo, ale sekcja *Teraz* to karta [Power Flow Card Plus](https://github.com/flixlix/power-flow-card-plus)
(PV → dom / bateria / sieć z animowanymi strzałkami, SOC baterii w kółku, cena poboru przy sieci,
prognoza przy PV) plus udział własnej energii. Wymaga HACS: **HACS → szukaj „Power Flow Card Plus”
→ Pobierz → odśwież przeglądarkę**, potem wklej plik jak wyżej. Karta dostaje osobne encje
pobór/oddawanie i ładowanie/rozładowanie, więc kierunki nie zależą od konwencji znaku.
---

## 7. Zapis ustawień i walidacja

> [!WARNING]
> Zapis zmienia konfigurację falownika i baterii. Nie był testowany na prawdziwym
> HIT przez stick DTS-WL-G3. Włącz `allow_writes` świadomie, zmieniaj jedno ustawienie
> naraz i sprawdzaj wynik w S-Miles. Złe limity SOC mogą rozładować baterię albo
> wyłączyć ładowanie z PV.

Po włączeniu `allow_writes` pojawia się 13 encji (`number`, a tryb EMS jako `select`):

| Encja | Rejestr | Zakres | Krok |
|---|---|---|---|
| Battery Max Charge Power | `306` | 0–100 % mocy znamionowej | 0,1 % |
| Battery Max Discharge Power | `307` | 0–100 % | 0,1 % |
| Maximum SOC | `308` | 0–100 % | 1 % |
| Minimum SOC | `309` | 0–100 % | 1 % |
| Low SOC Grid Charge Power | `310` | 0–65535 W | 1 W |
| SOC Start Charge From Grid | `311` | 0–100 % | 1 % |
| EMS Mode | `4300` | `Self-use`, `Off-Grid`, `Grid charge`, `Grid discharge` | — |
| EMS Self-Use / Backup / Force Charge / Force Discharge SOC | `4301`, `4302`, `4303`, `4305` | 0–100 % | 1 % |
| EMS Max Charge / Discharge Power | `4304`, `4306` | 0–100 % | 0,1 % |

Lista jest celowo krótka (za `hoymiles-g3-modbus-tcp`): GCF/limit eksportu, typ baterii,
topologia i rejestry poleceń **nie są zapisywalne** nawet przy `allow_writes`.

**Co sprawdza dodatek przed wysłaniem (w tej kolejności):**

1. **Biała lista** — tylko 13 rejestrów wyżej; każdy inny klucz jest odrzucany.
2. **Typ wartości** — liczba (skończona, nie `NaN`) albo etykieta / kod trybu EMS.
3. **Zakres** — granice z tabeli.
4. **Rozdzielczość** — wartość musi dać się zapisać dokładnie (`12,5 %` dla Minimum SOC
   jest odrzucane, a nie po cichu zaokrąglane).
5. **Spójność** — odczytuje aktualne ustawienia i nie pozwala, by `min_soc ≥ max_soc`;
   progi SOC (start ładowania z sieci, EMS self-use / backup / force charge / force discharge)
   muszą leżeć w oknie `min_soc..max_soc`.
6. **Pasuje do typu rejestru** (`U16`).
7. **Bez zbędnych zapisów** — gdy rejestr już ma tę wartość, zapis jest pomijany
   (ustawienia siedzą we flashu).
8. **Limit częstotliwości** — ten sam rejestr najwyżej raz na 10 s.
9. **Odczyt kontrolny** — po zapisie FC16 rejestr jest czytany ponownie; jeśli wartość
   się nie zgadza, zapis jest zgłaszany jako nieudany.

Do tego: polecenia z flagą *retain* (echo sprzed restartu) są ignorowane, a zapisy
wykonuje pętla główna — nigdy równolegle z odczytem.

Wynik każdej próby trafia do encji **„Ostatni zapis ustawień”** (stan: `min_soc = 20: written`,
`... rejected (powód)` albo `... failed (błąd Modbus)`; atrybuty: poprzednia wartość,
adres, czas) i do dziennika dodatku.

Przykład automatyzacji (tańsza strefa taryfy → ładuj z sieci):

```yaml
action: number.set_value
target:
  entity_id: number.hoymiles_hit_set_ems_force_charge_soc
data:
  value: 80
```

---

## 8. Skaner rejestrów

Do szukania rejestrów spoza mapy — np. luki `4103–4299` w ustawieniach albo nieopisanych
adresów w bloku producenta.

1. Encja **„Skan rejestrów: zakres”** (pole tekstowe): wpisz zakres i zatwierdź Enterem.
   Format: `[fc]FUNKCJA:START[-KONIEC]`, adresy dziesiętnie albo `0x…`:
   - `3:4103-4200` — holding (FC03) 4103–4200,
   - `4:0x100-0x1FF` — input (FC04) 256–511,
   - `1000-1100` — bez funkcji = FC04,
   - maks. **1000 rejestrów** na skan.
2. Encja **„Skan rejestrów: wynik”** pokazuje podsumowanie, np.
   `3:4103-4200: 98 read, 7 non-zero, 7 unknown non-zero, 0 unreadable`,
   a w **atrybutach**:
   - `nonzero` — adres → surowa wartość (16 bit, bez znaku), tylko niezerowe,
   - `unknown_nonzero` — niezerowe adresy, których nie ma w mapie (najciekawsze),
   - `known` — niezerowe adresy z mapy i ich klucze,
   - `unreadable` — zakresy, na które stick nie odpowiedział,
   - `not_scanned` — gdy skan przekroczył 3 minuty.

Jak to działa: zakres jest czytany po 25 rejestrów. Stick na nieobsługiwany zakres nie
odsyła błędu, tylko milknie, więc nieudany kawałek jest dzielony na pół; kawałki ≤ 12
rejestrów są rozbierane aż do pojedynczych adresów, większe — gdy obie połówki milczą —
oznaczane jako nieczytelne. Pusty zakres kosztuje ~3 timeouty (2 s) na 25 rejestrów.
W czasie skanu odczyt podstawowy czeka — to normalne.

---

## 9. Tematy MQTT

| Temat | Kierunek | Treść |
|---|---|---|
| `hoymiles/state` | → HA | spłaszczony stan podstawowy (JSON) |
| `hoymiles/live` | → HA | pełny wynik `read_live()` (JSON) |
| `hoymiles/registers` | → HA | katalog: `{klucz: wartość}` |
| `hoymiles/availability` | → HA | `online` / `offline` (retain) |
| `hoymiles/forecast` | → HA | prognoza (retain) |
| `hoymiles/set/<klucz>` | HA → | zapis ustawienia (tylko z `allow_writes`), np. `hoymiles/set/min_soc` → `20` |
| `hoymiles/scan/set` | HA → | zakres do skanu, np. `3:4103-4200` |
| `hoymiles/scan` | → HA | wynik skanu (retain) |
| `hoymiles/write_result` | → HA | wynik ostatniego zapisu (retain) |
| `homeassistant/<typ>/hoymiles_hit/<obiekt>/config` | → HA | MQTT Discovery |

---

## 10. Użycie bez Home Assistant (CLI)

Z katalogu `hoymiles2mqtt/` (Python ≥ 3.9, bez zależności):

```bash
python3 hoymiles_hit.py                       # czytelny odczyt
python3 hoymiles_hit.py --json --watch 10     # JSON co 10 s
python3 hoymiles_hit.py --find                # znajdź stick w sieci
python3 hoymiles_hit.py --host 192.168.1.50 --registers        # cały katalog, zdekodowany
python3 hoymiles_hit.py --host 192.168.1.50 --scan 3:4103-4200 # skan zakresu
python3 hoymiles_hit.py --host 192.168.1.50 --set min_soc=15 --allow-writes  # zapis z walidacją
```

Most MQTT poza HA (wymaga `pip install paho-mqtt`):

```bash
python3 hoymiles2mqtt.py --host 192.168.1.50 --mqtt-host 192.168.1.10 \
    --mqtt-user ha --mqtt-password ... --allow-writes
python3 hoymiles2mqtt.py --once   # jeden odczyt, JSON, bez MQTT
```

---

## 11. Jak to działa w środku

```
            ┌───────────── hoymiles2mqtt.py (pętla główna) ─────────────┐
 stick      │ co interval:  read_live()  ── 2 odczyty FC04 0x00–0xC1    │      MQTT        Home
 DTS-WL-G3 ◄┤ co N cykli:   CatalogReader ── ~18 odczytów FC04/FC03     ├──► Mosquitto ──► Assistant
 :502       │ między cyklami: kolejka poleceń z HA (zapis, skan)        │◄── set / scan ◄──
            └───────────────────────────────────────────────────────────┘
```

| Plik | Rola |
|---|---|
| [`hoymiles2mqtt/hoymiles_hit.py`](hoymiles2mqtt/hoymiles_hit.py) | klient Modbus TCP (FC03/FC04/FC16, ścisła kontrola ramek), odnajdywanie sticka, SunSpec, `read_live()`, CLI |
| [`hoymiles2mqtt/registers.py`](hoymiles2mqtt/registers.py) | katalog = mapa G3 + poprawki + dodatki V1.5 i strzempa; plan odczytu, dekodowanie, walidacja zapisu, skaner |
| [`hoymiles2mqtt/hoymiles_g3_catalog.py`](hoymiles2mqtt/hoymiles_g3_catalog.py) | katalog z `hoymiles-g3-modbus-tcp` 0.4.0, bez zmian |
| [`hoymiles2mqtt/hoymiles2mqtt.py`](hoymiles2mqtt/hoymiles2mqtt.py) | most MQTT: discovery, stan, liczniki kWh, polecenia z HA |
| [`hoymiles2mqtt/hoymiles_forecast_ha.py`](hoymiles2mqtt/hoymiles_forecast_ha.py), [`tariff.py`](hoymiles2mqtt/tariff.py) | prognoza PV, taryfy G11 / G12 / G12w / G13 |
| [`hoymiles2mqtt/test_registers.py`](hoymiles2mqtt/test_registers.py) | self-check na atrapie sticka |

Najważniejsze decyzje:

- **Jeden klient, jedna kolejka.** Stick obsługuje jednego klienta i zamyka gniazdo po
  każdej transakcji. Wszystko (odczyt, zapis, skan) robi pętla główna po kolei; wątek
  MQTT tylko wrzuca polecenia do kolejki.
- **Plan odczytu z mapy.** Rejestry są grupowane w odczyty ≤ 100 słów (limit sticka),
  rejestry wejściowe oddalone o ≤ 30 słów idą w jednym (luki w blokach G3 są bezpieczne), holding tylko tam, gdzie coś jest, rejestr 32/64-bitowy nigdy nie jest dzielony.
- **Samonaprawiający się plan.** Zakres, który 3 razy z rzędu nie odpowiada (np. blok
  ładowarki EV bez ładowarki), jest pomijany do restartu — jeden timeout zamiast jednego
  na każdy cykl. Gdy nie odpowiada **nic**, to awaria sticka, a nie zakresów, i nic nie
  jest wyłączane.
- **Odrzucaj, nie ratuj.** Ucięta albo niezgodna odpowiedź Modbus to błąd i utracona
  próbka, nigdy przesunięte wartości (z projektu bazowego).
- **Pola wyliczane** (np. suma mocy PV, moc AC, moc domu) liczone lokalnie ze składowych —
  na G3 zbiorcze rejestry `26, 45, 73, 77, 87, 91` zwracają stałą `5`.

---

## 12. Mapa rejestrów i poprawki

Pełna tabela: [`REGISTERS.md`](REGISTERS.md). Względem projektu bazowego zmieniono:

| Adres | Było (strzempa 1.1.6) | Jest | Skąd |
|---|---|---|---|
| `46` (`0x2E`) | kandydat ❓ „koreluje z SOC” | **napięcie baterii** (encja *Napięcie baterii*) | mapa G3 + V1.5 |
| `58–60` (`0x3A–0x3C`) | napięcie baterii / szyny | **szyna DC** +, −, suma (`live.dc_bus`) | mapa G3 + V1.5 |
| `48–49` | kandydat ❓ prąd baterii | **prąd baterii** `I32 /100` (nowa encja *Prąd baterii*) | mapa G3 |
| `50–51` (`0x33`) | kopia mocy baterii `s16` | moc baterii `I32` (to samo, poprawny typ) | mapa G3 |
| `0xC0–0xC1` | moc baterii `s16` z `0xC1` | moc baterii `s32` z `0xC0:0xC1` | README projektu bazowego |
| `103–105` | ❓ temperatury | napięcia portu generatora | mapa G3 + V1.5 |
| `121–123` | ❓ energia dzienna MPPT | obroty wentylatorów | mapa G3 + V1.5 |
| `125–127` | ❓ moc bierna | składowa stała prądu (DC inject) [mA] | mapa G3 + V1.5 |
| `241` (`0xF1`) | ❓ kopia napięcia baterii | napięcie PE | mapa G3 |
| `117` / `118` | — / `5V Aux` (g3) | `5V Aux` / `3.3V Aux` | V1.5 (isjo) |
| `2070` | — | `gen_energy_total` (g3); na G3 = 0, zużycie domu to `2056` | g3 + V1.5 |

Rozbieżności, których **nie** da się rozstrzygnąć bez pomiaru, są opisane w polu `doc`
rejestru i w [`REGISTERS.md`](REGISTERS.md) §5 — m.in. `36` (wg mapy PV4, na 3-MPPT HIT
zachowuje się jak temperatura) i `81–94` (wg mapy port EPS, na HIT-10L-G3 to całe zużycie
domu — dodatek zostawia interpretację projektu bazowego, bo zgadza się z S-Miles).

---

## 13. Testy

```bash
cd hoymiles2mqtt
python3 test_registers.py      # → ok
```

Test stawia na `localhost` atrapę sticka (prawdziwe gniazda i ramki Modbus TCP,
milczenie na nieobsługiwanych zakresach) i sprawdza: spójność katalogu i planu odczytu,
dekodowanie typów, wszystkie reguły walidacji zapisu, zapis FC16 z odczytem kontrolnym,
pomijanie zbędnego zapisu, skaner (w tym znajdowanie pojedynczych dziur), wyłączanie
martwych zakresów i zachowanie przy całkowitej awarii sticka. Brak zależności.

---

## 14. Rozwiązywanie problemów

| Objaw | Przyczyna / co zrobić |
|---|---|
| `could not find an inverter` | stick podłączony przez Wi-Fi (Modbus działa tylko po kablu LAN), offline albo w innej podsieci; wpisz IP w `host`, sprawdź [`hoymiles-hardware.md`](hoymiles-hardware.md) |
| `Connection refused` na porcie 502 | stick jest w sieci, ale po Wi-Fi — podłącz go kablem LAN; ewentualnie inny klient Modbus trzyma połączenie |
| stick za wzmacniaczem Wi-Fi nie jest znajdowany po MAC | wzmacniacze (np. TP-Link RE) podmieniają prefiks MAC (`48:4D:25:…` → `6A:FF:7B:…`); wyszukiwanie po porcie 502 i S/N dalej działa, najpewniej wpisać IP w `host` |
| `truncated reply`, `reply out of step` | drugi klient Modbus czyta ten sam stick — wyłącz go |
| `FC4 3200-3224: 3 failures in a row, skipping` | ten blok nie istnieje na Twoim falowniku (np. brak ładowarki EV) — to tylko informacja |
| encje katalogu `Niedostępne` | są wyłączone domyślnie albo ich zakres został pominięty (log wyżej) |
| zapis: `rejected (...)` | walidacja; powód jest w treści |
| zapis: `failed (write not acknowledged / timeout)` | stick nie przyjmuje zapisu na tym rejestrze — zgłoś issue z logiem |
| zapis: `failed (... read back ...)` | falownik przyjął ramkę, ale nie zmienił wartości (np. zablokowane w trybie AI w S-Miles) |

---

## 15. Licencja

MIT — patrz [`LICENSE`](LICENSE). Zawiera kod z
[strzempa/hoymiles-dts-modbus](https://github.com/strzempa/hoymiles-dts-modbus) (MIT,
© strzempa) i katalog z [hoymiles-g3-modbus-tcp](https://pypi.org/project/hoymiles-g3-modbus-tcp/)
(MIT, © hoymiles-g3-modbus-tcp contributors, © Kaluzaburza). Projekt nie jest związany
z firmą Hoymiles. Korzystasz na własne ryzyko — szczególnie z zapisu ustawień.
