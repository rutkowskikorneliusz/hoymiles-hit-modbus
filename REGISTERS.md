# Zunifikowana mapa rejestrów Modbus TCP dla Hoymiles HIT / G3

> Analiza porównawcza trzech źródeł, na której opiera się katalog dodatku
> ([`hoymiles2mqtt/registers.py`](hoymiles2mqtt/registers.py)). Dodatek bierze mapę `g3` jako
> bazę, dokłada `117`, `210`, bloki `1021–1095` i `3200–3224` z `isjo`, potwierdzone adresy
> `strzempa` z bloku `0x00–0xFF` i rozstrzyga konflikty jak w README §12. Nie czyta
> rejestrów `26, 45, 73, 77, 87, 91, 112, 153–156` (na G3 zwracają stałą `5` — sumy są
> wyliczane) ani kandydatów ❓ `5, 14, 25, 49` z `strzempa`.

Zestawienie łączy wszystkie rejestry z 3 analizowanych źródeł:

1. **`g3`** — `hoymiles-g3-modbus-tcp` (`0.4.0`, PyPI) — katalog 275 pól (FC04 + FC03 + 13 zapisywalnych FC16 + 7 wyliczanych) + `detect()` (`1000–1004`)

2. **`isjo`** — `isjo-org/ha-hoymiles-modbus` (GitHub, *Technical Note – Energy Storage MODBUS Protocol Map V1.5*) — 166 definicji Input Registers (FC04), w tym bloki `1021–1095` (G1/G2/G3) i ładowarka EV `3200–3224`

3. **`strzempa`** — `strzempa/hoymiles-dts-modbus` (GitHub, reverse-engineering `HIT-10L-G3` fw `10502`) — SunSpec (FC03 `40000+`) oraz blok producenta FC04 `0x0000–0x00FF` (oznaczenia: ✅ potwierdzone, 🟡 prawdopodobne, ❓ hipoteza/nieznane)

---

## 1. Podsumowanie statystyczne

- Unikalne adresy **Input Registers (FC04)**: **330**
- Rejestry **Holding Registers (FC03/FC16)** w `g3`: **25** (w tym **13** zapisywalnych, **12** tylko do odczytu)
- Przestrzeń **SunSpec (FC03 `40000+`)** ze `strzempa`: **4 modele** (`1`, `701`, `702`, `704`)
- Pola **wyliczane (syntetyczne)** w `g3`: **7**

---

## 2. Rejestry Input (FC04 — wyłącznie do odczytu)

| Adres (Dec / Hex) | Klucz (`g3` / `isjo` / `strzempa`) | Typ / Skala | Jedn. | Źródła | Opis i uwagi / konflikty |
|---|---|---|---|---|---|
| `0` (`0x0000`) | `workstatus` | `U16 /1` | - | `g3`, `isjo` | Work Status (enum: 0:Power-up, 1:Standby, 2:Grid test, 3:Grid on, 4:Fault, 5:Islanded, 6:Bypass) |
| `1` (`0x0001`) | `powerdsp_fm_ver` / `power_dsp_fm_version` | `U16 /1` | - | `g3`, `isjo` | Power DSP Firmware Version |
| `5` (`0x0005`) | *0x0005* | `U16 /1` | - | `strzempa` | ❓ Stan / tryb pracy (8–13) |
| `14` (`0x000E`) | *0x000E–0x0010* | `U16 /1` | - | `strzempa` | ❓ Flagi (0/1) |
| `19` (`0x0013`) | `sw_fault` | `H32 /1` | - | `g3`, `isjo` | Software Fault |
| `21` (`0x0015`) | `hw_fault` | `H32 /1` | - | `g3`, `isjo` | Hardware Fault |
| `25` (`0x0019`) | *0x0019* | `U16 /1` | - | `strzempa` | ❓ Stan falownika (0–7) |
| `26` (`0x001A`) | `pv_total_power` | `U16 /1` | W | `isjo` | PV Total Power — PV total power |
| `27` (`0x001B`) | `pv1_voltage` / *MPPT1 V* | `U16 /10` | V | `g3`, `isjo`, `strzempa` | PV1 Voltage ; `strzempa`: ✅ PV1 napięcie |
| `28` (`0x001C`) | `pv1_current` / *MPPT1 I* | `I16 /100` | A | `g3`, `isjo`, `strzempa` | PV1 Current ; `strzempa`: ✅ PV1 prąd (ze znakiem) |
| `29` (`0x001D`) | `pv1_power` / *MPPT1 P* | `U16 /1` | W | `g3`, `isjo`, `strzempa` | PV1 Power ; `strzempa`: ✅ PV1 moc |
| `30` (`0x001E`) | `pv2_voltage` / *MPPT2 V* | `U16 /10` | V | `g3`, `isjo`, `strzempa` | PV2 Voltage ; `strzempa`: ✅ PV2 napięcie |
| `31` (`0x001F`) | `pv2_current` / *MPPT2 I* | `I16 /100` | A | `g3`, `isjo`, `strzempa` | PV2 Current ; `strzempa`: ✅ PV2 prąd (ze znakiem) |
| `32` (`0x0020`) | `pv2_power` / *MPPT2 P* | `U16 /1` | W | `g3`, `isjo`, `strzempa` | PV2 Power ; `strzempa`: ✅ PV2 moc |
| `33` (`0x0021`) | `pv3_voltage` / *MPPT3 V* | `U16 /10` | V | `g3`, `isjo`, `strzempa` | PV3 Voltage ; `strzempa`: ✅ PV3 napięcie |
| `34` (`0x0022`) | `pv3_current` / *MPPT3 I* | `I16 /100` | A | `g3`, `isjo`, `strzempa` | PV3 Current ; `strzempa`: ✅ PV3 prąd (ze znakiem) |
| `35` (`0x0023`) | `pv3_power` / *MPPT3 P* | `U16 /1` | W | `g3`, `isjo`, `strzempa` | PV3 Power ; `strzempa`: ✅ PV3 moc |
| `36` (`0x0024`) | `pv4_voltage` / *cand_bat_temp* | `U16 /10` | V | `g3`, `isjo`, `strzempa` | PV4 Voltage ; `strzempa`: ❓ Hipoteza: temp. baterii (konflikt z PV4 Voltage!) |
| `37` (`0x0025`) | `pv4_current` / *cand_pv_stage* | `I16 /100` | A | `g3`, `isjo`, `strzempa` | PV4 Current ; `strzempa`: ❓ Etap pracy PV (0–3) |
| `38` (`0x0026`) | `pv4_power` | `U16 /1` | W | `g3`, `isjo` | PV4 Power |
| `45` (`0x002D`) | `bat_total_power` | `I16 /1` | W | `isjo` | Bat Total Power — Battery total power |
| `46` (`0x002E`) | `bat1_voltage` / *cand_soc_corr* | `U16 /10` | V | `g3`, `isjo`, `strzempa` | Battery 1 Voltage ; `strzempa`: ❓ 500–571, koreluje z SOC (w g3/isjo: napięcie baterii!) |
| `48` (`0x0030`) | `bat1_current_g3` / `bat1_current_48_g1g2` / `bat1_current_48_g3` | `I32 /100` | A | `g3`, `isjo` | Battery 1 Current ; ⚠ `isjo` ma `I16` [model=g1g2] |
| `49` (`0x0031`) | *cand_bat_curr* | `I32 (0x30:0x31) /?` | A? | `strzempa` | ❓ Kandydat na prąd baterii (r=1.0 z mocą) |
| `50` (`0x0032`) | `bat1_power_g3` / `bat1_power_50_g3` | `I32 /1` | W | `g3`, `isjo` | Battery 1 Power |
| `51` (`0x0033`) | `bat1_power_51_g1g2` / *bat_power_copy* | `I16 /1` | W | `isjo`, `strzempa` | Bat1 Power [model=g1g2] — The current expansion bit fits the G1/G2 model ; `strzempa`: ✅ Kopia mocy baterii (±12 W) |
| `58` (`0x003A`) | `pos_bus_voltage` / `positive_bus_voltage` / *tentative_bat_v* | `U16 /10` | V | `g3`, `isjo`, `strzempa` | Positive Bus Voltage ; `strzempa`: 🟡 Opisane jako napięcie baterii (380–452 V; w g3/isjo to pos_bus_voltage!) |
| `59` (`0x003B`) | `neg_bus_voltage` / `negative_bus_voltage` / *tentative_dc_vb* | `U16 /10` | V | `g3`, `isjo`, `strzempa` | Negative Bus Voltage ; `strzempa`: 🟡 Szyna DC B (w g3/isjo: neg_bus_voltage) |
| `60` (`0x003C`) | `bus_voltage` / *tentative_dc_sum* | `U16 /10` | V | `g3`, `isjo`, `strzempa` | Bus Voltage ; `strzempa`: 🟡 Suma 0x3A+0x3B (w g3/isjo: bus_voltage) |
| `62` (`0x003E`) | `grid_voltage_a` / `grid_voltage_a_62` / *grid_v_l1* | `U16 /10` | V | `g3`, `isjo`, `strzempa` | Grid Voltage A ; `strzempa`: ✅ Napięcie sieci L1 |
| `63` (`0x003F`) | `grid_voltage_b` / `grid_voltage_b_63` / *grid_v_l2* | `U16 /10` | V | `g3`, `isjo`, `strzempa` | Grid Voltage B ; `strzempa`: ✅ Napięcie sieci L2 |
| `64` (`0x0040`) | `grid_voltage_c` / `grid_voltage_c_64` / *grid_v_l3* | `U16 /10` | V | `g3`, `isjo`, `strzempa` | Grid Voltage C ; `strzempa`: ✅ Napięcie sieci L3 |
| `65` (`0x0041`) | *ac_output_freq* | `U16 /100` | Hz | `strzempa` | ✅ Częstotliwość wyjścia AC falownika |
| `66` (`0x0042`) | `grid_frequency` / `grid_frequency_66` / *grid_freq* | `U16 /100` | Hz | `g3`, `isjo`, `strzempa` | Grid Frequency ; `strzempa`: ✅ Częstotliwość sieci |
| `67` (`0x0043`) | `inv_voltage_a` / *ac_v_l1* | `U16 /10` | V | `g3`, `isjo`, `strzempa` | Inverter Voltage A ; `strzempa`: ✅ Napięcie wyjścia AC L1 |
| `68` (`0x0044`) | `inv_voltage_b` / *ac_v_l2* | `U16 /10` | V | `g3`, `isjo`, `strzempa` | Inverter Voltage B ; `strzempa`: ✅ Napięcie wyjścia AC L2 |
| `69` (`0x0045`) | `inv_voltage_c` / *ac_v_l3* | `U16 /10` | V | `g3`, `isjo`, `strzempa` | Inverter Voltage C ; `strzempa`: ✅ Napięcie wyjścia AC L3 |
| `70` (`0x0046`) | `inv_current_a` / *ac_i_l1* | `I16 /100` | A | `g3`, `isjo`, `strzempa` | Inverter Current A ; `strzempa`: ✅ Prąd wyjścia AC L1 (ze znakiem) |
| `71` (`0x0047`) | `inv_current_b` / *ac_i_l2* | `I16 /100` | A | `g3`, `isjo`, `strzempa` | Inverter Current B ; `strzempa`: ✅ Prąd wyjścia AC L2 (ze znakiem) |
| `72` (`0x0048`) | `inv_current_c` / *ac_i_l3* | `I16 /100` | A | `g3`, `isjo`, `strzempa` | Inverter Current C ; `strzempa`: ✅ Prąd wyjścia AC L3 (ze znakiem) |
| `73` (`0x0049`) | `inv_active_power` | `I16 /1` | W | `isjo` | Inv Active Power — Inverter combined active power |
| `74` (`0x004A`) | `inv_active_power_a` / *ac_p_l1* | `I16 /1` | W | `g3`, `isjo`, `strzempa` | Inverter Active Power A ; `strzempa`: ✅ Moc czynna AC L1 |
| `75` (`0x004B`) | `inv_active_power_b` / *ac_p_l2* | `I16 /1` | W | `g3`, `isjo`, `strzempa` | Inverter Active Power B ; `strzempa`: ✅ Moc czynna AC L2 |
| `76` (`0x004C`) | `inv_active_power_c` / *ac_p_l3* | `I16 /1` | W | `g3`, `isjo`, `strzempa` | Inverter Active Power C ; `strzempa`: ✅ Moc czynna AC L3 |
| `77` (`0x004D`) | `inv_reactive_power` | `I16 /1` | Var | `isjo` | Inv Reactive Power — Inverter combined reactive power |
| `78` (`0x004E`) | `inv_reactive_a` / `inv_reactive_power_a` / *ac_q_l1* | `I16 /1` | Var | `g3`, `isjo`, `strzempa` | Inverter Reactive A ; `strzempa`: 🟡 Moc bierna AC L1 |
| `79` (`0x004F`) | `inv_reactive_b` / `inv_reactive_power_b` / *ac_q_l2* | `I16 /1` | Var | `g3`, `isjo`, `strzempa` | Inverter Reactive B ; `strzempa`: 🟡 Moc bierna AC L2 |
| `80` (`0x0050`) | `inv_reactive_c` / `inv_reactive_power_c` / *ac_q_l3* | `I16 /1` | Var | `g3`, `isjo`, `strzempa` | Inverter Reactive C ; `strzempa`: 🟡 Moc bierna AC L3 |
| `81` (`0x0051`) | `backup_voltage_a` / *load_v_l1* | `U16 /10` | V | `g3`, `isjo`, `strzempa` | EPS Voltage A ; `strzempa`: ✅ Zużycie domu L1 napięcie (w g3/isjo: Backup/EPS) |
| `82` (`0x0052`) | `backup_voltage_b` / *load_v_l2* | `U16 /10` | V | `g3`, `isjo`, `strzempa` | EPS Voltage B ; `strzempa`: ✅ Zużycie domu L2 napięcie (w g3/isjo: Backup/EPS) |
| `83` (`0x0053`) | `backup_voltage_c` / *load_v_l3* | `U16 /10` | V | `g3`, `isjo`, `strzempa` | EPS Voltage C ; `strzempa`: ✅ Zużycie domu L3 napięcie (w g3/isjo: Backup/EPS) |
| `84` (`0x0054`) | `backup_current_a` / *load_i_l1* | `I16 /100` | A | `g3`, `isjo`, `strzempa` | EPS Current A ; `strzempa`: ✅ Zużycie domu L1 prąd (w g3/isjo: Backup/EPS) |
| `85` (`0x0055`) | `backup_current_b` / *load_i_l2* | `I16 /100` | A | `g3`, `isjo`, `strzempa` | EPS Current B ; `strzempa`: ✅ Zużycie domu L2 prąd (w g3/isjo: Backup/EPS) |
| `86` (`0x0056`) | `backup_current_c` / *load_i_l3* | `I16 /100` | A | `g3`, `isjo`, `strzempa` | EPS Current C ; `strzempa`: ✅ Zużycie domu L3 prąd (w g3/isjo: Backup/EPS) |
| `87` (`0x0057`) | `backup_apparent_power` | `I16 /1` | VA | `isjo` | Backup Apparent Power — Backup port combined apparent power |
| `88` (`0x0058`) | `backup_apparent_a` / `backup_apparent_power_a` / *load_s_l1* | `I16 /1` | VA | `g3`, `isjo`, `strzempa` | EPS Apparent A ; `strzempa`: ✅ Zużycie domu L1 moc pozorna (w g3/isjo: Backup/EPS) |
| `89` (`0x0059`) | `backup_apparent_b` / `backup_apparent_power_b` / *load_s_l2* | `I16 /1` | VA | `g3`, `isjo`, `strzempa` | EPS Apparent B ; `strzempa`: ✅ Zużycie domu L2 moc pozorna (w g3/isjo: Backup/EPS) |
| `90` (`0x005A`) | `backup_apparent_c` / `backup_apparent_power_c` / *load_s_l3* | `I16 /1` | VA | `g3`, `isjo`, `strzempa` | EPS Apparent C ; `strzempa`: ✅ Zużycie domu L3 moc pozorna (w g3/isjo: Backup/EPS) |
| `91` (`0x005B`) | `backup_active_power` | `I16 /1` | W | `isjo` | Backup Active Power — Backup port combined active power |
| `92` (`0x005C`) | `backup_active_a` / `backup_active_power_a` / *load_p_l1* | `I16 /1` | W | `g3`, `isjo`, `strzempa` | EPS Active A ; `strzempa`: ✅ Zużycie domu L1 moc czynna (w g3/isjo: Backup/EPS) |
| `93` (`0x005D`) | `backup_active_b` / `backup_active_power_b` / *load_p_l2* | `I16 /1` | W | `g3`, `isjo`, `strzempa` | EPS Active B ; `strzempa`: ✅ Zużycie domu L2 moc czynna (w g3/isjo: Backup/EPS) |
| `94` (`0x005E`) | `backup_active_c` / `backup_active_power_c` / *load_p_l3* | `I16 /1` | W | `g3`, `isjo`, `strzempa` | EPS Active C ; `strzempa`: ✅ Zużycie domu L3 moc czynna (w g3/isjo: Backup/EPS) |
| `96` (`0x0060`) | *0x0060* | `U16 /1` | - | `strzempa` | ❓ Nieznane (5184–6279) |
| `98` (`0x0062`) | *0x0062* | `U16 /1` | - | `strzempa` | ❓ Nieznane (6445/6451) |
| `100` (`0x0064`) | *cand_pf* | `U16 /10000` | - | `strzempa` | ❓ Hipoteza: współczynnik mocy |
| `103` (`0x0067`) | `gen_voltage_a` / *cand_temp_1* | `U16 /10` | V | `g3`, `isjo`, `strzempa` | Generator Voltage A ; `strzempa`: ❓ Hipoteza: temp. modułu (w g3/isjo: gen_voltage_a) |
| `104` (`0x0068`) | `gen_voltage_b` / *cand_temp_2* | `U16 /10` | V | `g3`, `isjo`, `strzempa` | Generator Voltage B ; `strzempa`: ❓ Hipoteza: temp. modułu (w g3/isjo: gen_voltage_b) |
| `105` (`0x0069`) | `gen_voltage_c` / *cand_temp_3* | `U16 /10` | V | `g3`, `isjo`, `strzempa` | Generator Voltage C ; `strzempa`: ❓ Hipoteza: temp. modułu (w g3/isjo: gen_voltage_c) |
| `106` (`0x006A`) | `gen_current_a` | `I16 /100` | A | `g3`, `isjo` | Generator Current A |
| `107` (`0x006B`) | `gen_current_b` | `I16 /100` | A | `g3`, `isjo` | Generator Current B |
| `108` (`0x006C`) | `gen_current_c` | `I16 /100` | A | `g3`, `isjo` | Generator Current C |
| `109` (`0x006D`) | `gen_active_a` / `gen_active_power_a` | `I16 /1` | W | `g3`, `isjo` | Generator Active A |
| `110` (`0x006E`) | `gen_active_b` / `gen_active_power_b` | `I16 /1` | W | `g3`, `isjo` | Generator Active B |
| `111` (`0x006F`) | `gen_active_c` / `gen_active_power_c` | `I16 /1` | W | `g3`, `isjo` | Generator Active C |
| `112` (`0x0070`) | `pv_ths_temp` | `I16 /1` | °C (zapis `）` w `isjo`) | `isjo` | Pv Ths Temp — PV side radiator temperature |
| `113` (`0x0071`) | `inv_ths_temp` / *cand_igbt_1* | `I16 /1` | - | `g3`, `isjo`, `strzempa` | Inverter Thermistor Temp ; `strzempa`: ❓ Hipoteza: temp. radiatora (w g3/isjo: inv_ths_temp) |
| `114` (`0x0072`) | `bat_ths_temp` / *cand_igbt_2* | `I16 /1` | - | `g3`, `isjo`, `strzempa` | Battery Thermistor Temp ; `strzempa`: ❓ Hipoteza: temp. radiatora (w g3/isjo: bat_ths_temp) |
| `115` (`0x0073`) | `cav_temp` / *cand_igbt_3* | `I16 /1` | - | `g3`, `isjo`, `strzempa` | Cavity Temp ; `strzempa`: ❓ Hipoteza: temp. radiatora (w g3/isjo: cav_temp) |
| `116` (`0x0074`) | `12v_aux` / `12v_aux_supply` | `U16 /100` | V | `g3`, `isjo` | 12V Aux |
| `117` (`0x0075`) | `5v_aux_supply` | `U16 /100` | V | `isjo` | 5V Aux supply — 5V auxiliary power |
| `118` (`0x0076`) | `5v_aux` / `3_3v_aux_supply` | `U16 /100` | V | `g3`, `isjo` | **KONFLIKT**: `g3` opisuje jako `5V Aux`, a `isjo` (nota V1.5) jako `3.3V Aux supply` (`5V` w `isjo` jest pod `117`) |
| `119` (`0x0077`) | `1_5v_aux` / `1_5v_aux_supply` | `U16 /100` | V | `g3`, `isjo` | 1.5V Aux |
| `120` (`0x0078`) | `relay_aux` / `relay_aux_supply` | `U16 /100` | V | `g3`, `isjo` | Relay Aux |
| `121` (`0x0079`) | `fan_1_speed` / `fan_speed_121` / *cand_mppt1_wh* | `U16 /1` | r/m | `g3`, `isjo`, `strzempa` | Fan 1 Speed ; `strzempa`: ❓ Hipoteza: energia dzienna MPPT1 (w g3/isjo: fan_1_speed!) |
| `122` (`0x007A`) | `fan_2_speed` / `fan_speed_122` / *cand_mppt2_wh* | `U16 /1` | r/m | `g3`, `isjo`, `strzempa` | Fan 2 Speed ; `strzempa`: ❓ Hipoteza: energia dzienna MPPT2 (w g3/isjo: fan_2_speed!) |
| `123` (`0x007B`) | `fan_3_speed` / `fan_speed_123` / *cand_mppt3_wh* | `U16 /1` | r/m | `g3`, `isjo`, `strzempa` | Fan 3 Speed ; `strzempa`: ❓ Hipoteza: energia dzienna MPPT3 (w g3/isjo: fan_3_speed!) |
| `125` (`0x007D`) | `dc_inject_a` / `dc_inject_current_a` / *cand_unbal_a* | `I16 /1` | mA | `g3`, `isjo`, `strzempa` | DC Inject A ; `strzempa`: ❓ Hipoteza: moc bierna/niezrównoważenie (w g3/isjo: dc_inject_a [mA]) |
| `126` (`0x007E`) | `dc_inject_b` / `dc_inject_current_b` / *cand_unbal_b* | `I16 /1` | mA | `g3`, `isjo`, `strzempa` | DC Inject B ; `strzempa`: ❓ Hipoteza: moc bierna/niezrównoważenie (w g3/isjo: dc_inject_b [mA]) |
| `127` (`0x007F`) | `dc_inject_c` / `dc_inject_current_c` / *cand_unbal_c* | `I16 /1` | mA | `g3`, `isjo`, `strzempa` | DC Inject C ; `strzempa`: ❓ Hipoteza: moc bierna/niezrównoważenie (w g3/isjo: dc_inject_c [mA]) |
| `144` (`0x0090`) | *grid_v_copy_a* | `U16 /10` | V | `strzempa` | 🟡 3. zestaw napięć faz L1 |
| `145` (`0x0091`) | *grid_v_copy_b* | `U16 /10` | V | `strzempa` | 🟡 3. zestaw napięć faz L2 |
| `146` (`0x0092`) | *grid_v_copy_c* | `U16 /10` | V | `strzempa` | 🟡 3. zestaw napięć faz L3 |
| `153` (`0x0099`) | `fan_speed_153` | `U16 /1` | r/min | `isjo` | Fan Speed — External fan speed |
| `154` (`0x009A`) | `fan_speed_154` | `U16 /1` | r/min | `isjo` | Fan Speed — External fan speed |
| `155` (`0x009B`) | `fan_speed_155` | `U16 /1` | r/min | `isjo` | Fan Speed — External fan speed |
| `156` (`0x009C`) | `fan_speed_156` | `U16 /1` | r/min | `isjo` | Fan Speed — External fan speed |
| `159` (`0x009F`) | *battery_soc* | `U16 /1` | % | `strzempa` | ✅ SoC baterii (zgadza się z S-Miles) |
| `162` (`0x00A2`) | *ac_power_secondary* | `I16 /1` | W | `strzempa` | ✅ Śledzi ~0.95× sumy mocy faz AC |
| `164` (`0x00A4`) | *cand_bat_wh* | `U16 /1` | Wh? | `strzempa` | ❓ Rośnie z SOC (0–8546) |
| `180` (`0x00B4`) | *battery_soc_copy* | `U16 /1` | % | `strzempa` | ✅ Kopia SoC baterii |
| `182` (`0x00B6`) | *load_total_register* | `I16 /1` | W | `strzempa` | ✅ Suma zużycia domu (= 0x5C+0x5D+0x5E) |
| `191` (`0x00BF`) | *pv_total_w* | `U16 /1` | W | `strzempa` | ✅ Łączna moc PV z 1 rejestru |
| `193` (`0x00C1`) | *battery_power_dc* | `I16 (0xC0:0xC1 s32) /1` | W | `strzempa` | ✅ Moc baterii DC (+ rozładowanie, − ładowanie) |
| `194` (`0x00C2`) | *ac_p_l1_s32* | `I32 /1` | W | `strzempa` | 🟡 Kopia mocy czynnej AC L1 |
| `196` (`0x00C4`) | *ac_p_l2_s32* | `I32 /1` | W | `strzempa` | 🟡 Kopia mocy czynnej AC L2 |
| `198` (`0x00C6`) | *ac_p_l3_s32* | `I32 /1` | W | `strzempa` | 🟡 Kopia mocy czynnej AC L3 |
| `201` (`0x00C9`) | `safetydsp_fm_ver` / `safety_dsp_fm_version` | `U16 /1` | - | `g3`, `isjo` | Safety DSP Firmware Ver |
| `210` (`0x00D2`) | `reconnect_counter` | `U16 /1` | s | `isjo` | ReConnect Counter — Grid Reconnect counter |
| `214` (`0x00D6`) | `bus_balance_current` | `I16 /100` | A | `g3`, `isjo` | Bus Balance Current |
| `215` (`0x00D7`) | *grid_v_4_a* | `U16 /10` | V | `strzempa` | 🟡 4. zestaw napięć faz L1 |
| `216` (`0x00D8`) | *grid_v_4_b* | `U16 /10` | V | `strzempa` | 🟡 4. zestaw napięć faz L2 |
| `217` (`0x00D9`) | *grid_v_4_c* | `U16 /10` | V | `strzempa` | 🟡 4. zestaw napięć faz L3 |
| `218` (`0x00DA`) | *freq_copy* | `U16 /100` | Hz | `strzempa` | 🟡 Kopia częstotliwości |
| `241` (`0x00F1`) | `pe_voltage` / *cand_bat_v_copy* | `I16 /10` | V | `g3`, `isjo`, `strzempa` | PE Voltage ; `strzempa`: ❓ Kopia napięcia baterii? (w g3/isjo: pe_voltage!) |
| `242` (`0x00F2`) | `iso_resistor` | `U16 /1` | kOhm | `g3`, `isjo` | Isolation Resistor |
| `243` (`0x00F3`) | `residual_current` | `I16 /1` | mA | `g3`, `isjo` | Residual Current |
| `1000` (`0x03E8`) | `inverter_model (detect)` | `ASCII[5 words] /1` | - | `g3` | Nazwa modelu falownika w ASCII (odczytywana w `detect()`, brak w `REGISTERS`) |
| `1021` (`0x03FD`) | `bat_type` | `U16 /1` | - | `isjo` | Bat Type — 0:None 1:Li-on 2:Lead-Acid |
| `1022` (`0x03FE`) | `bms_link_status` | `U16 /1` | - | `isjo` | BMS Link Status — 0:fail 1:OK |
| `1023` (`0x03FF`) | `bms_fault_code` | `U16 /1` | - | `isjo` | BMS Fault Code |
| `1024` (`0x0400`) | `battery_capacity` | `U16 /10` | kWh | `isjo` | Battery Capacity |
| `1025` (`0x0401`) | `battery_soc` | `U16 /1` | % | `isjo` | Battery SOC |
| `1026` (`0x0402`) | `charge_cutoff_voltage` | `U16 /10` | V | `isjo` | Charge Cutoff Voltage — Battery cutoff voltage when charge |
| `1027` (`0x0403`) | `discharge_cutoff_voltage` | `U16 /10` | V | `isjo` | Discharge Cutoff Voltage — Battery cutoff voltage when Discharge |
| `1028` (`0x0404`) | `max_charge_current` | `U16 /100` | A | `isjo` | Max Charge Current |
| `1029` (`0x0405`) | `max_discharge_current` | `U16 /100` | A | `isjo` | Max Discharge Current |
| `1046` (`0x0416`) | `grid_side_meter_link_status` | `U16 /1` | - | `isjo` | Grid Side Meter Link Status — 0:fail 1:OK |
| `1047` (`0x0417`) | `grid_voltage_a_1047` | `U16 /10` | V | `isjo` | Grid voltage A — Phase AN of grid voltage |
| `1048` (`0x0418`) | `grid_voltage_b_1048` | `U16 /10` | V | `isjo` | Grid voltage B — Phase BN of grid voltage |
| `1049` (`0x0419`) | `grid_voltage_c_1049` | `U16 /10` | V | `isjo` | Grid voltage C — Phase CN of grid voltage |
| `1053` (`0x041D`) | `grid_frequency_1053` | `U16 /100` | Hz | `isjo` | Grid Frequency — Grid Freqency |
| `1060` (`0x0424`) | `drm_status` | `U16 /1` | - | `isjo` | DRM status — DRM status |
| `1061` (`0x0425`) | `pv_side_meter_link_status` | `U16 /1` | - | `isjo` | PV Side Meter Link Status — 0:fail 1:OK |
| `1078` (`0x0436`) | `grid_active_power_a` | `I32 /1` | W | `isjo` | Grid Active Power A — Phase AN of grid active power |
| `1080` (`0x0438`) | `grid_active_power_b` | `I32 /1` | W | `isjo` | Grid Active Power B — Phase BN of grid active power |
| `1082` (`0x043A`) | `grid_active_power_c` | `I32 /1` | W | `isjo` | Grid Active Power C — Phase CN of grid active power |
| `1084` (`0x043C`) | `grid_reactive_power_a` | `I32 /1` | Var | `isjo` | Grid Reactive Power A — Phase AN of grid reactive power |
| `1086` (`0x043E`) | `grid_reactive_power_b` | `I32 /1` | Var | `isjo` | Grid Reactive Power B — Phase BN of grid reactive power |
| `1088` (`0x0440`) | `grid_reactive_power_c` | `I32 /1` | Var | `isjo` | Grid Reactive Power C — Phase CN of grid reactive power |
| `1090` (`0x0442`) | `pv_inverter_active_power_a` | `I32 /1` | W | `isjo` | PV Inverter Active Power A — Phase AN of PV Inverter active power |
| `1092` (`0x0444`) | `pv_inverter_active_power_b` | `I32 /1` | W | `isjo` | PV Inverter Active Power B — Phase BN of PV Inverter active power |
| `1094` (`0x0446`) | `pv_inverter_active_power_c` | `I32 /1` | W | `isjo` | PV Inverter Active Power C — Phase CN of PV Inverter active power |
| `1800` (`0x0708`) | `grid_meter_link` | `U16 /1` | - | `g3` | Grid Meter Link (enum: 0:Offline, 1:Online, 3:HMID connected, 4:HMID error) |
| `1801` (`0x0709`) | `meter_grid_voltage_a` | `U16 /10` | V | `g3` | Meter Grid Voltage L1n |
| `1802` (`0x070A`) | `meter_grid_voltage_b` | `U16 /10` | V | `g3` | Meter Grid Voltage L2n |
| `1803` (`0x070B`) | `meter_grid_voltage_c` | `U16 /10` | V | `g3` | Meter Grid Voltage L3n |
| `1804` (`0x070C`) | `meter_current_a` | `I16 /100` | A | `g3` | Meter Current L1n |
| `1805` (`0x070D`) | `meter_current_b` | `I16 /100` | A | `g3` | Meter Current L2n |
| `1806` (`0x070E`) | `meter_current_c` | `I16 /100` | A | `g3` | Meter Current L3n |
| `1807` (`0x070F`) | `meter_grid_freq` | `U16 /100` | Hz | `g3` | Meter Grid Frequency |
| `1808` (`0x0710`) | `meter_active_a` | `I32 /1` | W | `g3` | Meter Active Power L1n |
| `1810` (`0x0712`) | `meter_active_b` | `I32 /1` | W | `g3` | Meter Active Power L2n |
| `1812` (`0x0714`) | `meter_active_c` | `I32 /1` | W | `g3` | Meter Active Power L3n |
| `1814` (`0x0716`) | `meter_active_total` | `I32 /1` | W | `g3` | Meter Total Active Power |
| `1816` (`0x0718`) | `meter_reactive_a` | `I32 /1` | Var | `g3` | Meter Reactive Power L1n |
| `1818` (`0x071A`) | `meter_reactive_b` | `I32 /1` | Var | `g3` | Meter Reactive Power L2n |
| `1820` (`0x071C`) | `meter_reactive_c` | `I32 /1` | Var | `g3` | Meter Reactive Power L3n |
| `1822` (`0x071E`) | `meter_reactive_total` | `I32 /1` | Var | `g3` | Meter Total Reactive Power |
| `1824` (`0x0720`) | `meter_power_factor` | `I16 /100` | - | `g3` | Meter Power Factor |
| `1825` (`0x0721`) | `meter_pf_a` | `I16 /100` | - | `g3` | Meter Power Factor L1n |
| `1826` (`0x0722`) | `meter_pf_b` | `I16 /100` | - | `g3` | Meter Power Factor L2n |
| `1827` (`0x0723`) | `meter_pf_c` | `I16 /100` | - | `g3` | Meter Power Factor L3n |
| `1850` (`0x073A`) | `pv_meter_link` | `U16 /1` | - | `g3` | PV Meter Link (enum: 0:Offline, 1:Online) |
| `1851` (`0x073B`) | `pv_meter_voltage_a` | `U16 /10` | V | `g3` | PV Meter Voltage L1n |
| `1852` (`0x073C`) | `pv_meter_voltage_b` | `U16 /10` | V | `g3` | PV Meter Voltage L2n |
| `1853` (`0x073D`) | `pv_meter_voltage_c` | `U16 /10` | V | `g3` | PV Meter Voltage L3n |
| `1854` (`0x073E`) | `pv_meter_current_a` | `I16 /100` | A | `g3` | PV Meter Current L1n |
| `1855` (`0x073F`) | `pv_meter_current_b` | `I16 /100` | A | `g3` | PV Meter Current L2n |
| `1856` (`0x0740`) | `pv_meter_current_c` | `I16 /100` | A | `g3` | PV Meter Current L3n |
| `1857` (`0x0741`) | `pv_meter_freq` | `U16 /100` | Hz | `g3` | PV Meter Frequency |
| `1858` (`0x0742`) | `pv_meter_active_a` | `I32 /1` | W | `g3` | PV Meter Active Power L1n |
| `1860` (`0x0744`) | `pv_meter_active_b` | `I32 /1` | W | `g3` | PV Meter Active Power L2n |
| `1862` (`0x0746`) | `pv_meter_active_c` | `I32 /1` | W | `g3` | PV Meter Active Power L3n |
| `1864` (`0x0748`) | `pv_meter_active_total` | `I32 /1` | W | `g3` | PV Meter Total Active Power |
| `1866` (`0x074A`) | `pv_meter_reactive_a` | `I32 /1` | Var | `g3` | PV Meter Reactive Power L1n |
| `1868` (`0x074C`) | `pv_meter_reactive_b` | `I32 /1` | Var | `g3` | PV Meter Reactive Power L2n |
| `1870` (`0x074E`) | `pv_meter_reactive_c` | `I32 /1` | Var | `g3` | PV Meter Reactive Power L3n |
| `1872` (`0x0750`) | `pv_meter_reactive_total` | `I32 /1` | Var | `g3` | PV Meter Total Reactive Power |
| `1874` (`0x0752`) | `pv_meter_power_factor` | `I16 /100` | - | `g3` | PV Meter Power Factor |
| `1875` (`0x0753`) | `pv_meter_pf_a` | `I16 /100` | - | `g3` | PV Meter Power Factor L1n |
| `1876` (`0x0754`) | `pv_meter_pf_b` | `I16 /100` | - | `g3` | PV Meter Power Factor L2n |
| `1877` (`0x0755`) | `pv_meter_pf_c` | `I16 /100` | - | `g3` | PV Meter Power Factor L3n |
| `1900` (`0x076C`) | `bat_type` | `U16 /1` | - | `g3` | Battery Type (BMS) (enum: 0:None, 1:Lithium, 2:LFP, 3:Simulated) |
| `1901` (`0x076D`) | `bms_link_status` | `U16 /1` | - | `g3` | BMS Link Status (enum: 0:Offline, 1:Online) |
| `1904` (`0x0770`) | `bat_work_status` | `U16 /1` | - | `g3` | Battery Work Status (BMS) (enum: 0:Standby, 1:Charging, 2:Discharging) |
| `1905` (`0x0771`) | `bms_fault_code` | `H32 /1` | - | `g3` | BMS Fault Code |
| `1907` (`0x0773`) | `battery_capacity` | `H32 /10` | kWh | `g3` | Battery Capacity |
| `1909` (`0x0775`) | `battery_soc` | `U16 /1` | % | `g3` | Battery SoC |
| `1910` (`0x0776`) | `battery_soh` | `U16 /1` | % | `g3` | Battery SOH |
| `1911` (`0x0777`) | `batt_voltage_bms` | `U16 /10` | V | `g3` | Battery Voltage (BMS) |
| `1912` (`0x0778`) | `batt_current_bms` | `I32 /10` | A | `g3` | Battery Current (BMS) |
| `1914` (`0x077A`) | `batt_power_bms` | `I32 /1` | W | `g3` | Battery Power (BMS) |
| `1916` (`0x077C`) | `max_charge_current` | `U16 /10` | A | `g3` | Max Charge Current |
| `1917` (`0x077D`) | `max_discharge_current` | `U16 /10` | A | `g3` | Max Discharge Current |
| `1918` (`0x077E`) | `charge_cutoff_v` | `U16 /10` | V | `g3` | Charge Cutoff Voltage |
| `1919` (`0x077F`) | `discharge_cutoff_v` | `U16 /10` | V | `g3` | Discharge Cutoff Voltage |
| `1922` (`0x0782`) | `batt_max_cell_temp` | `U16 /10` | - | `g3` | Battery Max Cell Temp |
| `1923` (`0x0783`) | `batt_min_cell_temp` | `U16 /10` | - | `g3` | Battery Min Cell Temp |
| `2000` (`0x07D0`) | `pv_total_energy` | `U32 /10` | kWh | `g3`, `isjo` | PV Total Energy Lifetime ; ⚠ `isjo` ma `I32` |
| `2002` (`0x07D2`) | `pv1_energy_total` | `U32 /10` | kWh | `g3` | PV1 Energy Lifetime |
| `2004` (`0x07D4`) | `pv2_energy_total` | `U32 /10` | kWh | `g3` | PV2 Energy Lifetime |
| `2006` (`0x07D6`) | `pv3_energy_total` | `U32 /10` | kWh | `g3` | PV3 Energy Lifetime |
| `2008` (`0x07D8`) | `pv4_energy_total` | `U32 /10` | kWh | `g3` | PV4 Energy Lifetime |
| `2014` (`0x07DE`) | `external_pv_energy` / `external_pv_energy_total` | `U32 /10` | kWh | `g3`, `isjo` | External PV Energy Lifetime ; ⚠ `isjo` ma `I32` |
| `2016` (`0x07E0`) | `external_pv_energy_a` | `U32 /10` | kWh | `g3` | External PV Energy L1n Lifetime |
| `2018` (`0x07E2`) | `external_pv_energy_b` | `U32 /10` | kWh | `g3` | External PV Energy L2n Lifetime |
| `2020` (`0x07E4`) | `external_pv_energy_c` | `U32 /10` | kWh | `g3` | External PV Energy L3n Lifetime |
| `2022` (`0x07E6`) | `pv_bat_energy` / `pvtobat_energy_total` | `U32 /10` | kWh | `g3`, `isjo` | PV->Battery Energy Lifetime ; ⚠ `isjo` ma `I32` |
| `2024` (`0x07E8`) | `pv_load_energy` / `pvtoload_energy_total` | `U32 /10` | kWh | `g3`, `isjo` | PV->Load Energy Lifetime ; ⚠ `isjo` ma `I32` |
| `2026` (`0x07EA`) | `pv_grid_energy` / `pvtogrid_energy_total_2026` | `U32 /10` | kWh | `g3`, `isjo` | PV->Grid Energy Lifetime ; ⚠ `isjo` ma `I32` |
| `2028` (`0x07EC`) | `bat_charge_energy` / `bat_total_charge_energy` | `U32 /10` | kWh | `g3`, `isjo` | Battery Charge Energy Lifetime ; ⚠ `isjo` ma `I32` |
| `2030` (`0x07EE`) | `bat_discharge_energy` / `bat_total_discharge_energy` | `U32 /10` | kWh | `g3`, `isjo` | Battery Discharge Energy Lifetime ; ⚠ `isjo` ma `I32` |
| `2040` (`0x07F8`) | `grid_buy_energy` / `grid_energy_buy_total` | `U32 /10` | kWh | `g3`, `isjo` | Grid Buy Energy Lifetime ; ⚠ `isjo` ma `I32` |
| `2042` (`0x07FA`) | `grid_buy_energy_a` | `U32 /10` | kWh | `g3` | Grid Buy Energy L1n Lifetime |
| `2044` (`0x07FC`) | `grid_buy_energy_b` | `U32 /10` | kWh | `g3` | Grid Buy Energy L2n Lifetime |
| `2046` (`0x07FE`) | `grid_buy_energy_c` | `U32 /10` | kWh | `g3` | Grid Buy Energy L3n Lifetime |
| `2048` (`0x0800`) | `grid_sell_energy` / `grid_energy_sell_total` | `U32 /10` | kWh | `g3`, `isjo` | Grid Sell Energy Lifetime ; ⚠ `isjo` ma `I32` |
| `2050` (`0x0802`) | `grid_sell_energy_a` | `U32 /10` | kWh | `g3` | Grid Sell Energy L1n Lifetime |
| `2052` (`0x0804`) | `grid_sell_energy_b` | `U32 /10` | kWh | `g3` | Grid Sell Energy L2n Lifetime |
| `2054` (`0x0806`) | `grid_sell_energy_c` | `U32 /10` | kWh | `g3` | Grid Sell Energy L3n Lifetime |
| `2056` (`0x0808`) | `load_energy_use` / `load_energy_use_total` | `U32 /10` | kWh | `g3`, `isjo` | Load Energy Use Lifetime ; ⚠ `isjo` ma `I32` |
| `2058` (`0x080A`) | `load_energy_a` | `U32 /10` | kWh | `g3` | Load Energy Use L1n Lifetime |
| `2060` (`0x080C`) | `load_energy_b` | `U32 /10` | kWh | `g3` | Load Energy Use L2n Lifetime |
| `2062` (`0x080E`) | `load_energy_c` | `U32 /10` | kWh | `g3` | Load Energy Use L3n Lifetime |
| `2064` (`0x0810`) | `energy_from_pv` / `energy_from_pv_total` | `U32 /10` | kWh | `g3`, `isjo` | Energy From PV Lifetime ; ⚠ `isjo` ma `I32` |
| `2066` (`0x0812`) | `energy_from_bat` / `energy_from_bat_total` | `U32 /10` | kWh | `g3`, `isjo` | Energy From Battery Lifetime ; ⚠ `isjo` ma `I32` |
| `2068` (`0x0814`) | `energy_from_grid` / `energy_from_grid_total` | `U32 /10` | kWh | `g3`, `isjo` | Energy From Grid Lifetime ; ⚠ `isjo` ma `I32` |
| `2070` (`0x0816`) | `gen_energy_total` / `load_energy_total` | `U32 /10` | kWh | `g3`, `isjo` | Generator Energy Lifetime ; ⚠ `isjo` ma `I32`, **KONFLIKT ZNACZENIA**: `isjo` nazywa ten adres `Load Energy total` |
| `2072` (`0x0818`) | `gen_energy_a` | `U32 /10` | kWh | `g3` | Generator Energy L1n Lifetime |
| `2074` (`0x081A`) | `gen_energy_b` | `U32 /10` | kWh | `g3` | Generator Energy L2n Lifetime |
| `2076` (`0x081C`) | `gen_energy_c` | `U32 /10` | kWh | `g3` | Generator Energy L3n Lifetime |
| `2100` (`0x0834`) | `pv_today_energy` / `pv_today_total_energy_today` | `U16 /10` | kWh | `g3`, `isjo` | PV Energy Today |
| `2101` (`0x0835`) | `pv1_today_energy` | `U16 /10` | kWh | `g3` | PV1 Energy Today |
| `2102` (`0x0836`) | `pv2_today_energy` | `U16 /10` | kWh | `g3` | PV2 Energy Today |
| `2103` (`0x0837`) | `pv3_today_energy` | `U16 /10` | kWh | `g3` | PV3 Energy Today |
| `2104` (`0x0838`) | `pv4_today_energy` | `U16 /10` | kWh | `g3` | PV4 Energy Today |
| `2107` (`0x083B`) | `ext_pv_today` / `external_pv_today_energy_today` | `U16 /10` | kWh | `g3`, `isjo` | External PV Energy Today |
| `2108` (`0x083C`) | `external_pv_today_a` | `U16 /10` | kWh | `g3` | External PV Energy L1n Today |
| `2109` (`0x083D`) | `external_pv_today_b` | `U16 /10` | kWh | `g3` | External PV Energy L2n Today |
| `2110` (`0x083E`) | `external_pv_today_c` | `U16 /10` | kWh | `g3` | External PV Energy L3n Today |
| `2111` (`0x083F`) | `pv_bat_today` / `pvtobat_energy_today` | `U16 /10` | kWh | `g3`, `isjo` | PV->Battery Energy Today |
| `2112` (`0x0840`) | `pv_load_today` / `pvtoload_energy_today` | `U16 /10` | kWh | `g3`, `isjo` | PV->Load Energy Today |
| `2113` (`0x0841`) | `pv_grid_today` / `pvtogrid_energy_total_2113` | `U16 /10` | kWh | `g3`, `isjo` | PV->Grid Energy Today |
| `2114` (`0x0842`) | `bat_charge_today` / `bat_charge_energy_today` | `U16 /10` | kWh | `g3`, `isjo` | Battery Charge Energy Today |
| `2115` (`0x0843`) | `bat_discharge_today` / `bat_discharge_energy_today` | `U16 /10` | kWh | `g3`, `isjo` | Battery Discharge Energy Today |
| `2120` (`0x0848`) | `grid_buy_today` / `grid_energy_buy_today` | `U16 /10` | kWh | `g3`, `isjo` | Grid Buy Today |
| `2121` (`0x0849`) | `grid_buy_today_a` | `U16 /10` | kWh | `g3` | Grid Buy L1n Today |
| `2122` (`0x084A`) | `grid_buy_today_b` | `U16 /10` | kWh | `g3` | Grid Buy L2n Today |
| `2123` (`0x084B`) | `grid_buy_today_c` | `U16 /10` | kWh | `g3` | Grid Buy L3n Today |
| `2124` (`0x084C`) | `grid_sell_today` / `grid_energy_sell_today` | `U16 /10` | kWh | `g3`, `isjo` | Grid Sell Today |
| `2125` (`0x084D`) | `grid_sell_today_a` | `U16 /10` | kWh | `g3` | Grid Sell L1n Today |
| `2126` (`0x084E`) | `grid_sell_today_b` | `U16 /10` | kWh | `g3` | Grid Sell L2n Today |
| `2127` (`0x084F`) | `grid_sell_today_c` | `U16 /10` | kWh | `g3` | Grid Sell L3n Today |
| `2128` (`0x0850`) | `load_energy_today` | `U16 /10` | kWh | `g3` | Load Energy Use Today |
| `2129` (`0x0851`) | `load_energy_today_a` | `U16 /10` | kWh | `g3` | Load Energy Use L1n Today |
| `2130` (`0x0852`) | `load_energy_today_b` | `U16 /10` | kWh | `g3` | Load Energy Use L2n Today |
| `2131` (`0x0853`) | `load_energy_today_c` | `U16 /10` | kWh | `g3` | Load Energy Use L3n Today |
| `2132` (`0x0854`) | `energy_from_pv_today` | `U16 /10` | kWh | `g3`, `isjo` | Energy From PV Today |
| `2133` (`0x0855`) | `energy_from_bat_today` | `U16 /10` | kWh | `g3`, `isjo` | Energy From Battery Today |
| `2134` (`0x0856`) | `energy_from_grid_today` | `U16 /10` | kWh | `g3`, `isjo` | Energy From Grid Today |
| `2135` (`0x0857`) | `gen_energy_today` / `gen_energy_total_today` | `U16 /10` | kWh | `g3`, `isjo` | Generator Energy Today |
| `2136` (`0x0858`) | `gen_energy_today_a` | `U16 /10` | kWh | `g3` | Generator Energy L1n Today |
| `2137` (`0x0859`) | `gen_energy_today_b` | `U16 /10` | kWh | `g3` | Generator Energy L2n Today |
| `2138` (`0x085A`) | `gen_energy_today_c` | `U16 /10` | kWh | `g3` | Generator Energy L3n Today |
| `2150` (`0x0866`) | `pv_total_power_eb` | `U16 /1` | W | `g3` | PV Total Power (Energy Block) |
| `2152` (`0x0868`) | `pv1_power_eb` | `U16 /1` | W | `g3` | PV1 Power (Energy Block) |
| `2153` (`0x0869`) | `pv2_power_eb` | `U16 /1` | W | `g3` | PV2 Power (Energy Block) |
| `2154` (`0x086A`) | `pv3_power_eb` | `U16 /1` | W | `g3` | PV3 Power (Energy Block) |
| `2155` (`0x086B`) | `pv4_power_eb` | `U16 /1` | W | `g3` | PV4 Power (Energy Block) |
| `2158` (`0x086E`) | `external_pv_power_total` | `U16 /1` | W | `g3` | External PV Total Power |
| `2159` (`0x086F`) | `external_pv_power_a` | `U16 /1` | W | `g3` | External PV Power L1n |
| `2160` (`0x0870`) | `external_pv_power_b` | `U16 /1` | W | `g3` | External PV Power L2n |
| `2161` (`0x0871`) | `external_pv_power_c` | `U16 /1` | W | `g3` | External PV Power L3n |
| `2162` (`0x0872`) | `battery_power_eb` | `I16 /1` | W | `g3` | Battery Total Power (Energy Block) |
| `2165` (`0x0875`) | `grid_active_power_total` | `I16 /1` | W | `g3` | Grid Active Power |
| `2166` (`0x0876`) | `grid_active_a` | `I16 /1` | W | `g3` | Grid Active Power L1 |
| `2167` (`0x0877`) | `grid_active_b` | `I16 /1` | W | `g3` | Grid Active Power L2 |
| `2168` (`0x0878`) | `grid_active_c` | `I16 /1` | W | `g3` | Grid Active Power L3 |
| `2169` (`0x0879`) | `load_power_total` | `I16 /1` | W | `g3` | Load Power Total |
| `2170` (`0x087A`) | `load_power_a` | `I16 /1` | W | `g3` | Load Power L1n |
| `2171` (`0x087B`) | `load_power_b` | `I16 /1` | W | `g3` | Load Power L2n |
| `2172` (`0x087C`) | `load_power_c` | `I16 /1` | W | `g3` | Load Power L3n |
| `2173` (`0x087D`) | `gen_power_total` | `I16 /1` | W | `g3` | Generator Total Power |
| `2174` (`0x087E`) | `gen_power_a` | `I16 /1` | W | `g3` | Generator Power L1n |
| `2175` (`0x087F`) | `gen_power_b` | `I16 /1` | W | `g3` | Generator Power L2n |
| `2176` (`0x0880`) | `gen_power_c` | `I16 /1` | W | `g3` | Generator Power L3n |
| `2177` (`0x0881`) | `pv_to_battery_power` | `U16 /1` | W | `g3` | PV to Battery Power |
| `2178` (`0x0882`) | `pv_to_load_power` | `U16 /1` | W | `g3` | PV to Load Power |
| `2179` (`0x0883`) | `pv_to_grid_power` | `U16 /1` | W | `g3` | PV to Grid Power |
| `2180` (`0x0884`) | `load_from_pv_power` | `U16 /1` | W | `g3` | Load From PV Power |
| `3200` (`0x0C80`) | `ev_charger1_connet_status` | `U16 /1` | - | `isjo` | Ev Charger1 Connet Status — 0:offline 1:online |
| `3201` (`0x0C81`) | `ev_charger1_commaddr` | `U16 /1` | - | `isjo` | Ev Charger1 CommAddr — Charging pile communication address |
| `3202` (`0x0C82`) | `ev_charger1_sn` | `U64 /1` | - | `isjo` | Ev Charger1 Sn — Serial number of charging pile）Hex format） |
| `3206` (`0x0C86`) | `ev_charger1_start_mode_set` | `U16 /1` | - | `isjo` | Ev Charger1 start mode set — 1: Plug and charge |
| `3207` (`0x0C87`) | `ev_charger1_bill_start_mode_get` | `U16 /1` | - | `isjo` | Ev Charger1 bill start mode get |
| `3208` (`0x0C88`) | `ev_charger1_bill_end_mode_get` | `U16 /1` | - | `isjo` | Ev Charger1 bill end mode get |
| `3209` (`0x0C89`) | `ev_charger1_soft_version` | `U16 /1` | - | `isjo` | Ev Charger1 Soft Version — Charging pile software version number |
| `3210` (`0x0C8A`) | `ev_charger1_pill_type` | `U16 /1` | - | `isjo` | Ev Charger1 Pill type — Charging pile type |
| `3211` (`0x0C8B`) | `ev_charger1_min_charge_power` | `U16 /10` | kW | `isjo` | Ev Charger1 Min Charge Power — Minimum charging power of charging pile |
| `3212` (`0x0C8C`) | `ev_charger1_pill_status` | `U16 /1` | - | `isjo` | Ev Charger1 pill status |
| `3213` (`0x0C8D`) | `ev_charger1_pill_error_code` | `U16 /1` | - | `isjo` | Ev Charger1 Pill Error Code — bit1: Dc pile scram button is pressed |
| `3214` (`0x0C8E`) | `ev_charger1_rate_power` | `U16 /1` | - | `isjo` | Ev Charger1 Rate Power — Rated power of charging pile |
| `3215` (`0x0C8F`) | `ev_charger1_real_output_power` | `U16 /1` | - | `isjo` | Ev Charger1 Real Output Power — Charging pile real-time output power |
| `3216` (`0x0C90`) | `ev_charger1_output_percentage_set_value` | `U16 /1` | - | `isjo` | Ev Charger1 Output Percentage Set Value |
| `3217` (`0x0C91`) | `ev_charger1_offline_charge_power_limit` | `U16 /1` | - | `isjo` | Ev Charger1 Offline Charge Power Limit — Off-line charging power limit of charging pile |
| `3218` (`0x0C92`) | `ev_charger1_charging_power_setting` | `U16 /1` | - | `isjo` | Ev Charger1 Charging Power Setting — Charging power setting of charging pile |
| `3219` (`0x0C93`) | `ev_charger1_gun_status` | `U16 /1` | - | `isjo` | Ev Charger1 Gun Status |
| `3220` (`0x0C94`) | `ev_charger1_output_voltage` | `U16 /10` | V | `isjo` | Ev Charger1 Output Voltage — Charging pile output voltage |
| `3221` (`0x0C95`) | `ev_charger1_output_current` | `U16 /10` | A | `isjo` | Ev Charger1 Output Current — Charging pile output current |
| `3222` (`0x0C96`) | `ev_charger1_output_power` | `U16 /10` | kW | `isjo` | Ev Charger1 Output Power — Output power of charging pile |
| `3223` (`0x0C97`) | `ev_charger1_output_time` | `U16 /1` | min | `isjo` | Ev Charger1 Output Time — The charging time of the charging pile |
| `3224` (`0x0C98`) | `ev_charger1_output_cap` | `U16 /10` | kWh | `isjo` | Ev Charger1 Output Cap — The charging amount of the charging pile |
| `30000` (`0x7530`) | `system_workstatus` | `U16 /1` | - | `g3` | Overview System Work Status (enum: 0:Power-up, 1:Standby, 2:Grid test, 3:Grid on, 4:Fault, 5:Islanded, 6:Bypass) |
| `30001` (`0x7531`) | `pv_total_power_ov` | `H32 /1` | W | `g3` | Overview PV Total Power |
| `30003` (`0x7533`) | `internal_pv_power_ov` | `H32 /1` | W | `g3` | Overview Internal PV Total Power |
| `30005` (`0x7535`) | `external_pv_power_ov` | `H32 /1` | W | `g3` | Overview External PV Total Power |
| `30007` (`0x7537`) | `inv_active_power_ov` | `I32 /1` | W | `g3` | Overview Inverter Active Power |
| `30009` (`0x7539`) | `battery_power_ov` | `I32 /1` | W | `g3` | Overview Battery Power |
| `30011` (`0x753B`) | `grid_active_power_ov` | `I32 /1` | W | `g3` | Overview Grid Total Active Power |
| `30013` (`0x753D`) | `generator_power_ov` | `I32 /1` | W | `g3` | Overview Generator Active Power |
| `30015` (`0x753F`) | `load_active_power_ov` | `I32 /1` | W | `g3` | Overview Load Active Power |
| `30017` (`0x7541`) | `smart_load_power_ov` | `I32R /1` | W | `g3` | Overview Smart Load Active Power |
| `30019` (`0x7543`) | `battery_work_status` | `U16 /1` | - | `g3` | Overview Battery Work Status (enum: 0:Standby, 1:Charging, 2:Discharging) |
| `30020` (`0x7544`) | `battery_soc_ov` | `U16 /1` | % | `g3` | Overview Battery SOC |
| `30021` (`0x7545`) | `battery_faults` | `H32 /1` | - | `g3` | Battery Faults (bitmapa 9 bitów) |
| `30023` (`0x7547`) | `dsp_pwr_faults` | `H32 /1` | - | `g3` | DSP Power Faults (bitmapa 31 bitów) |
| `30025` (`0x7549`) | `dsp_safety_faults` | `H32 /1` | - | `g3` | DSP Safety Faults (bitmapa 32 bitów) |
| `30027` (`0x754B`) | `arm_comm_faults` | `U16 /1` | - | `g3` | ARM Communication Faults (bitmapa 2 bitów) |
| `30028` (`0x754C`) | `arm_periph_faults` | `U16 /1` | - | `g3` | ARM Peripheral Faults (bitmapa 15 bitów) |
| `30029` (`0x754D`) | `arm_system_faults` | `U16 /1` | - | `g3` | ARM System Faults (bitmapa 4 bitów) |

---

## 3. Rejestry Holding (FC03 Read / FC16 Write)

### 3A. Blok konfiguracyjny falownika (z `hoymiles-g3-modbus-tcp`)

| Adres (Dec / Hex) | Tryb | Klucz (`g3`) | Typ / Skala | Zakres zapisu / Enum | Opis |
|---|---|---|---|---|---|
| `258` (`0x0102`) | R (zablokowany) | `gcf_enable` | `U16 /1` | tylko odczyt (`NotWritableError`) | Generation Control Function |
| `259` (`0x0103`) | R (zablokowany) | `gcf_export_limit` | `I16 /10` | tylko odczyt (`NotWritableError`) | GCF Maximum Export Ratio |
| `303` (`0x012F`) | R (zablokowany) | `gen_port_mode` | `U16 /1` | tylko odczyt (`NotWritableError`) | GEN Port Mode |
| `306` (`0x0132`) | **R/W (FC16)** | `battery_max_charge_power` | `U16 /10` | `0 – 100` % | Battery Max Charge Power |
| `307` (`0x0133`) | **R/W (FC16)** | `battery_max_discharge_power` | `U16 /10` | `0 – 100` % | Battery Max Discharge Power |
| `308` (`0x0134`) | **R/W (FC16)** | `max_soc` | `U16 /1` | `0 – 100` % | Maximum SOC |
| `309` (`0x0135`) | **R/W (FC16)** | `min_soc` | `U16 /1` | `0 – 100` % | Minimum SOC |
| `310` (`0x0136`) | **R/W (FC16)** | `low_soc_grid_charge_power` | `U16 /1` | `0 – 65535` W | Low SOC Grid Charge Power |
| `311` (`0x0137`) | **R/W (FC16)** | `soc_start_charge_from_grid` | `U16 /1` | `0 – 100` % | SOC Start Charge From Grid |
| `323` (`0x0143`) | R (zablokowany) | `eps_mode` | `U16 /1` | tylko odczyt (`NotWritableError`) | EPS Mode |
| `324` (`0x0144`) | R (zablokowany) | `pv_island_mode` | `U16 /1` | tylko odczyt (`NotWritableError`) | PV Island Mode |
| `3001` (`0x0BB9`) | R (zablokowany) | `system_operation` | `U16 /1` | tylko odczyt (`NotWritableError`) | System Operation |
| `3016` (`0x0BC8`) | R (zablokowany) | `parallel_networking_cmd` | `U16 /1` | tylko odczyt (`NotWritableError`) | Parallel Networking Command |
| `4100` (`0x1004`) | R (zablokowany) | `battery_type_setting` | `U16 /1` | tylko odczyt (`NotWritableError`) | Battery Type Setting |
| `4101` (`0x1005`) | R (zablokowany) | `bms_type_setting` | `U16 /1` | tylko odczyt (`NotWritableError`) | BMS Type Setting |
| `4102` (`0x1006`) | R (zablokowany) | `battery_capacity_setting` | `U16 /10` | tylko odczyt (`NotWritableError`) | Battery Capacity Setting |
| `4300` (`0x10CC`) | **R/W (FC16)** | `ems_mode` | `U16 /1` | 0:Self-use, 3:Off-Grid, 4:Grid charge, 5:Grid discharge | EMS Mode |
| `4301` (`0x10CD`) | **R/W (FC16)** | `ems_self_use_soc` | `U16 /1` | `0 – 100` % | EMS Self-Use SOC |
| `4302` (`0x10CE`) | **R/W (FC16)** | `ems_backup_soc` | `U16 /1` | `0 – 100` % | EMS Backup SOC |
| `4303` (`0x10CF`) | **R/W (FC16)** | `ems_force_charge_soc` | `U16 /1` | `0 – 100` % | EMS Force Charge SOC |
| `4304` (`0x10D0`) | **R/W (FC16)** | `ems_max_charge_power` | `U16 /10` | `0 – 100` % | EMS Maximum Charge Power |
| `4305` (`0x10D1`) | **R/W (FC16)** | `ems_force_discharge_soc` | `U16 /1` | `0 – 100` % | EMS Force Discharge SOC |
| `4306` (`0x10D2`) | **R/W (FC16)** | `ems_max_discharge_power` | `U16 /10` | `0 – 100` % | EMS Maximum Discharge Power |
| `6048` (`0x17A0`) | R (zablokowany) | `machines_type` | `U16 /1` | 0:Single, 1:Master, 2:Slave | Topology Machinery Type |
| `6049` (`0x17A1`) | R (zablokowany) | `machine_count` | `U16 /1` | tylko odczyt (`NotWritableError`) | Number of Machines |

### 3B. Przestrzeń SunSpec (FC03 od `40000`, tylko w `strzempa`)

| Adres bazowy / Model | Tryb | Pola | Typ | Opis i uwagi |
|---|---|---|---|---|
| `40000–40001` | R | Sygnatura `SunS` | ASCII | Nagłówek łańcucha modeli SunSpec |
| Model `1` (Common) | R | `Mn`, `Md`, `Opt`, `Vr`, `SN` | ASCII | Producent, model, opcje, firmware, **numer seryjny falownika** |
| Model `701` (AC) | R | `St`, `InvSt`, `ConnSt`, `TmpAmb`, `TmpSnk` | U16 / I16 | Stany falownika, połączenie z siecią, temperatury wnętrza/radiatora (pomiary AC w 701 stoją na `0` w fw `10502`) |
| Model `702` (Nameplate) | R | `WMax`, `VAMax`, `VArMaxInj` | U16 | Moc znamionowa W / VA / var |
| Model `704` (Control) | R (w `strzempa`) | `WMaxLimPctEna`, `WMaxLimPct`, `WMaxLimPct_SF` | U16 / I16 | Aktywny limit mocy czynnej (%) i mnożnik skali |

---

## 4. Pola wyliczane (syntetyczne, tylko w `hoymiles-g3-modbus-tcp`)

| Klucz | Typ / Jedn. | Sposób wyliczania | Powód (dlaczego nie z rejestru fizycznego) |
|---|---|---|---|
| `pv_total_power` | `U16` (W) | `pv1_power` + `pv2_power` + `pv3_power` + `pv4_power` | Rejestry sumaryczne `26/45/73/77/87/91` w G3 zwracają śmieciową wartość `5` |
| `bat_total_power` | `I16` (W) | `bat1_power_g3` | Rejestry sumaryczne `26/45/73/77/87/91` w G3 zwracają śmieciową wartość `5` |
| `inv_active_power` | `I16` (W) | `inv_active_power_a` + `inv_active_power_b` + `inv_active_power_c` | Rejestry sumaryczne `26/45/73/77/87/91` w G3 zwracają śmieciową wartość `5` |
| `inv_reactive_power` | `I16` (Var) | `inv_reactive_a` + `inv_reactive_b` + `inv_reactive_c` | Rejestry sumaryczne `26/45/73/77/87/91` w G3 zwracają śmieciową wartość `5` |
| `backup_apparent_power` | `I16` (VA) | `backup_apparent_a` + `backup_apparent_b` + `backup_apparent_c` | Rejestry sumaryczne `26/45/73/77/87/91` w G3 zwracają śmieciową wartość `5` |
| `backup_active_power` | `I16` (W) | `backup_active_a` + `backup_active_b` + `backup_active_c` | Rejestry sumaryczne `26/45/73/77/87/91` w G3 zwracają śmieciową wartość `5` |
| `load_power` | `I32` (W) | `load_power_a` + `load_power_b` + `load_power_c` | Rejestry sumaryczne `26/45/73/77/87/91` w G3 zwracają śmieciową wartość `5` |
---

## 5. Analiza 3 repozytoriów: wkład, części wspólne i konflikty

### A. Co każde repozytorium dodaje unikalnego

1. **`hoymiles-g3-modbus-tcp` (`g3`)**
   - **Jedyny zapis (FC16):** 13 zapisywalnych rejestrów Holding (limity mocy i SoC baterii `306–311`, tryb i limity `ems_mode` `4300–4306`) + 12 rejestrów Holding tylko do odczytu (`258–259`, `303`, `323–324`, `3001`, `3016`, `4100–4102`, `6048–6049`).
   - **Nowsze bloki G3:** pełny licznik sieciowy (`1800–1827`) i zewn. licznik PV (`1850–1877`), nowy blok BMS (`1900–1923`), blok przeglądowy z 6 zdekodowanymi mapami bitowymi błędów (`30000–30029`), model falownika w ASCII (`1000–1004`).
   - **Rozbudowane liczniki energii i przepływów:** per faza i per string w `2000–2077` oraz `2100–2180`.
   - **Ochrona przed śmieciowymi odczytami:** 7 pól wyliczanych zamiast wadliwych rejestrów `26/45/73/77/87/91`, walidacja fizycznych granic oraz filtr monotoniczności liczników kWh.

2. **`isjo-org/ha-hoymiles-modbus` (`isjo`)**
   - **Wsparcie G1/G2 obok G3:** filtr modeli (`g1g2` vs `g3`) dla `48` / `50–51`, wsparcie Modbus RTU (RS485) i TCP oraz konfigurowalnego offsetu adresów (`0`/`1`) i kolejności słów/bajtów.
   - **Starszy blok baterii i licznika (`1021–1095`):** zawiera opis `1021` `bat_type` z wyraźnym wariantem **`2:Lead-Acid`** (oraz `1060` `drm_status`).
   - **Ładowarka EV (`3200–3224`):** cały blok 22 rejestrów stacji ładowania EV (status, SN `U64`, moce, limity, napięcie/prąd/energia sesji) – nieobecny w pozostałych dwóch projektach.
   - **Dodatkowe pojedyncze rejestry:** `112` (`pv_ths_temp`), `117` (`5v_aux_supply`), `153–156` (wentylatory zewn.), `210` (`reconnect_counter`), `26/45/73/77/87/91` (sumy wprost).

3. **`strzempa/hoymiles-dts-modbus` (`strzempa`)**
   - **Przestrzeń SunSpec (FC03 `40000+`):** modele `1` (w tym numer seryjny SN), `701` (stany i temperatury), `702` (tabliczka `WMax`/`VAMax`), `704` (limit mocy `WMaxLimPct`).
   - **Nieopisane adresy w `0–255`:** `65` (`ac_output_freq`), `159`/`180` (`SOC`), `162` (`ac_power_secondary`), `182` (`load_total_register`), `191` (`pv_total_w`), `193` (`battery_power_dc`), `194–198` (kopie `s32` mocy AC), `144–146` i `215–218` (dodatkowe kopie napięć/częstotliwości), plus kandydaci ❓ (`5`, `14`, `25`, `49`, `164`).
   - **Warstwa sieciowa i dodatek HA:** auto-discovery w LAN (ARP/MAC `48:4d:25` + SN SunSpec), odporny klient TCP z otwieraniem gniazda na transakcję oraz dodatek `hoymiles2mqtt` całkujący energię.

### B. Części wspólne

- **`g3` ∩ `isjo` (104 wspólne adresy Input):** trzon telemetrii FC04 w `0–243` (statusy, błędy `19`/`21`, PV1–4 `27–38`, bateria DC `46–50`, szyna DC `58–60`, sieć `62–66`, AC `67–80`, EPS/Backup `81–94`, generator `103–111`, temperatury/aux/wentylatory/DC-inject `113–127`, firmware/PE/izo/PRCD `201–243`) oraz główne sumy energii w `2000–2135`.
- **`g3` ∩ `isjo` ∩ `strzempa`:** podstawowe pomiary PV1–3 (`27–35`), napięcia/częstotliwość sieci (`62–64`, `66`), wyjście AC falownika (`67–80`), wyjście EPS/Load (`81–94`), oraz (jako adresy obserwowane przez `strzempa`) `46`, `58–60`, `103–105`, `113–115`, `121–123`, `125–127`, `241`.

### C. Wykryte konflikty i rozbieżności

1. **`2070` (`g3` vs `isjo`):** `g3` ma tu `gen_energy_total` (`U32`), natomiast `isjo` ma `load_energy_total` (`I32`). Autor `g3` potwierdza w README, że na jego sprzęcie G3 `load_energy_total` stale zwraca `0` (dlatego w `g3` do zużycia domu służy `2056` `load_energy_use`).
2. **`117` / `118` (`g3` vs `isjo`):** `isjo` mapuje `117` jako `5V Aux` i `118` jako `3.3V Aux`; `g3` pomija `117`, a pod `118` wpisuje `5v_aux`.
3. **`48` i `50–51` (`g3` vs `isjo`):** w G3 prąd (`48–49`) i moc (`50–51`) baterii to 32-bitowe `I32`; w G1/G2 `48` i `51` to 16-bitowe `I16` (stąd filtr modeli w `isjo`).
4. **`26, 45, 73, 77, 87, 91, 112, 153–156` (`isjo` vs `g3`):** `isjo` czyta je z falownika; `g3` celowo je usuwa, bo na G3 zwracają śmieciową stałą wartość `5` (sumy wylicza lokalnie).
5. **`2000–2070` (`g3` vs `isjo`):** `g3` dekoduje liczniki lifetime jako `U32`, `isjo` jako `I32` (dla realistycznych wartości do ~214 mln kWh dają ten sam wynik).
6. **Błędne / rozbieżne interpretacje z reverse-engineeringu w `strzempa` względem oficjalnej mapy (`g3` / `isjo`):**
   - `58–60` (`0x003A–0x003C`): `strzempa` wziął je za napięcie baterii (`380–452 V`), podczas gdy oficjalnie to **napięcia szyny DC** (`pos/neg/bus_voltage`), a prawdziwe napięcie baterii jest pod `46` (`0x002E`, które `strzempa` miał w kandydatach `500–571`) i `1911`.
   - `81–94` (`0x0051–0x005E`): oficjalnie to port **Backup/EPS**, u `strzempa` jako **zużycie domu** (w jego instalacji odbiory domu prawdopodobnie wiszą na wyjściu Backup/EPS).
   - `121–123` (`0x0079–0x007B`): `strzempa` podejrzewał energię dzienną MPPT1–3, a to **obroty wentylatorów `1–3` [r/min]**.
   - `103–105` (`0x0067–0x0069`): `strzempa` podejrzewał temperatury, a to **napięcia portu generatora A/B/C**.
   - `125–127` (`0x007D–0x007F`): `strzempa` podejrzewał moc bierną/niezrównoważenie, a to **składowa stała prądu DC inject A/B/C [mA]**.
   - `241` (`0x00F1`): `strzempa` podejrzewał kopię napięcia baterii, a to **napięcie PE**.
   - `36` (`0x0024`): `strzempa` podejrzewał temperaturę baterii, a to **napięcie PV4** (nieużywane na 3-MPPT `HIT-10L-G3`).
