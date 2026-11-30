# Manuální testovací protokol (Akceptační testování – UAT)

Tento dokument slouží k manuálnímu ověření funkčnosti uživatelského rozhraní a byznys pravidel systému **ParkSys** v webovém prohlížeči. Testovací scénáře pokrývají všechny případy užití (**UC1–UC6**) z pohledu role **Zaměstnanec** a **Správce firmy**.

---

## 1. Příprava testovacího prostředí (Pre-test Setup)

Před zahájením manuálního testování spusťte vývojový server (`python3 manage.py runserver`) a připravte následující výchozí stav (přes administraci `/manage/` nebo Django admin `/admin/`):

1. **Uživatelské účty:**
   * **Správce (`is_staff = True`):** `admin@firma.cz` / heslo `AdminHeslo123!`
   * **Zaměstnanec 1:** `jan.novak@firma.cz` / heslo `Zamestnanec123!`
   * **Zaměstnanec 2:** `petr.svoboda@firma.cz` / heslo `Zamestnanec123!`
2. **Parkoviště a místa:**
   * Parkoviště **Severní parkoviště (Patro 0)** o rozměru 2 řady × 4 sloupce.
   * Aktivní parkovací místa: **`A01`** (běžné), **`A02`** (EV nabíjení), **`A03`** (ZTP).
   * Překážka v mřížce: **`PILLAR`** (pilíř) na pozici řada 2, sloupec 1.
   * Neaktivní místo: **`A04`** (`is_active = False`).

---

## 2. Testovací formuláře (Manuální scénáře)

### UC1: Přihlášení do systému a správa účtu

#### Formulář MT-01: Neúspěšné přihlášení a ochrana chráněných stránek
* **Cíl testu:** Ověřit, že systém nepustí nepřihlášeného uživatele na dashboard a odmítne chybné heslo.
* **Vstupní podmínky:** Uživatel je odhlášen (případně otevřeno anonymní okno prohlížeče).

| Krok | Akce uživatele v prohlížeči | Vstupní data | Očekávaný výsledek v UI | Skutečný výsledek | Stav |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | Zadat do adresního řádku URL `http://127.0.0.1:8000/dashboard/` | — | Prohlížeč je přesměrován na přihlašovací stránku `/login/`. | | [ ] PASS<br>[ ] FAIL |
| 2 | Vyplnit přihlašovací formulář chybným heslem a kliknout na **Přihlásit se** | E-mail: `jan.novak@firma.cz`<br>Heslo: `spatneheslo` | Přihlášení se nezdaří, zobrazí se chybová hláška o neplatných údajích, uživatel zůstává na `/login/`. | | [ ] PASS<br>[ ] FAIL |

---

#### Formulář MT-02: Úspěšné přihlášení zaměstnance a správce
* **Cíl testu:** Ověřit rozlišení uživatelského rozhraní podle role (`is_staff`).
* **Vstupní podmínky:** Existují účty `jan.novak@firma.cz` a `admin@firma.cz`.

| Krok | Akce uživatele v prohlížeči | Vstupní data | Očekávaný výsledek v UI | Skutečný výsledek | Stav |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | Přihlásit se jako běžný zaměstnanec | `jan.novak@firma.cz`<br>`Zamestnanec123!` | Přesměrování na `/dashboard/`. V horní liště **není** tlačítko *Administrace*. | | [ ] PASS<br>[ ] FAIL |
| 2 | Kliknout na **Odhlásit se** a přihlásit se jako správce | `admin@firma.cz`<br>`AdminHeslo123!` | Přesměrování na `/dashboard/`. V navigaci je viditelné tlačítko **Administrace** (`/manage/`). | | [ ] PASS<br>[ ] FAIL |

---

### UC2: Rezervace parkovacího místa

#### Formulář MT-03: Vytvoření nové rezervace (Happy Path)
* **Cíl testu:** Ověřit kompletní průchod rezervací od výběru místa v mřížce po uložení.
* **Vstupní podmínky:** Přihlášený uživatel `jan.novak@firma.cz`, místo `A01` je na zítřejší datum volné.

| Krok | Akce uživatele v prohlížeči | Vstupní data | Očekávaný výsledek v UI | Skutečný výsledek | Stav |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | Na dashboardu kliknout na **Nová rezervace** (`/reservations/new/`) | — | Načte se formulář s vizuální mapou parkoviště. Pilíř a neaktivní místo `A04` nejdou vybrat. | | [ ] PASS<br>[ ] FAIL |
| 2 | Nastavit datum a časový interval | Datum: *zítřek*<br>Od: `08:00`, Do: `16:00` | Mapa parkoviště se dynamicky aktualizuje, místo `A01` je označeno jako volné. | | [ ] PASS<br>[ ] FAIL |
| 3 | Kliknout na buňku místa **`A01`** v mapě | Výběr: `A01` | Místo se zvýrazní jako vybrané (aktivuje se 5minutový zámek `PendingState`). | | [ ] PASS<br>[ ] FAIL |
| 4 | Kliknout na tlačítko **Potvrdit rezervaci** | — | Přesměrování na `/dashboard/`, zobrazí se zelená hláška *„Rezervace byla vytvořena.“* a záznam `A01` v seznamu se stavem **Aktivní**. | | [ ] PASS<br>[ ] FAIL |

---

#### Formulář MT-04: Souběh dvou uživatelů (Test dočasného zámku)
* **Cíl testu:** Ověřit ochranu proti dvojité rezervaci stejného místa ve stejnou chvíli.
* **Vstupní podmínky:** Otevřena dvě okna prohlížeče (běžné a anonymní). V 1. okně přihlášen `jan.novak@firma.cz`, ve 2. okně `petr.svoboda@firma.cz`.

| Krok | Akce uživatele v prohlížeči | Vstupní data | Očekávaný výsledek v UI | Skutečný výsledek | Stav |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | **Okno 1 (Jan):** Otevřít `/reservations/new/`, vybrat zítřek `08:00–16:00` a kliknout na volné místo **`A02`**, ale formulář **nepotvrzovat** | Místo: `A02` | Místo `A02` je v Okně 1 označeno jako vybrané. | | [ ] PASS<br>[ ] FAIL |
| 2 | **Okno 2 (Petr):** Otevřít `/reservations/new/` a nastavit stejný termín (zítřek `08:00–16:00`) | Datum: *zítřek*<br>Od: `08:00`, Do: `16:00` | Místo `A02` se Petrovi zobrazí jako blokované se štítkem **Vybráno jiným uživatelem** a nelze na něj kliknout. | | [ ] PASS<br>[ ] FAIL |
| 3 | **Okno 1 (Jan):** Zavřít záložku nebo zrušit výběr a v **Okně 2 (Petr)** po uplynutí 5 minut obnovit mřížku | Čekání > 5 min | Expirovaný zámek se automaticky smaže, místo `A02` se Petrovi opět zobrazí jako volné. | | [ ] PASS<br>[ ] FAIL |

---

#### Formulář MT-05: Validační chyby a přesun existující rezervace
* **Cíl testu:** Ověřit kontrolu časového intervalu a automatický přesun rezervace při výběru jiného místa.
* **Vstupní podmínky:** Přihlášený `jan.novak@firma.cz` má aktivní rezervaci na `A01` (zítřek `08:00–16:00`).

| Krok | Akce uživatele v prohlížeči | Vstupní data | Očekávaný výsledek v UI | Skutečný výsledek | Stav |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | Otevřít `/reservations/new/`, zadat konec dříve než začátek a odeslat | Od: `16:00`<br>Do: `08:00` | Formulář se neuloží, zobrazí se chyba *„Čas ‚Do‘ musí být později než ‚Od‘.“* | | [ ] PASS<br>[ ] FAIL |
| 2 | Nastavit zítřek `08:00–16:00`, kliknout na místo **`A03`** a potvrdit | Místo: `A03` | Na dashboardu má uživatel stále jen **jednu** aktivní rezervaci (přesunutou na `A03`); místo `A01` je opět volné. | | [ ] PASS<br>[ ] FAIL |

---

### UC3: Zrušení rezervace

#### Formulář MT-06: Zrušení vlastní rezervace zaměstnancem
* **Cíl testu:** Ověřit změnu stavu rezervace na *Zrušená* a opětovné uvolnění parkovacího místa.
* **Vstupní podmínky:** Přihlášený `jan.novak@firma.cz` má na `/dashboard/` aktivní budoucí rezervaci.

| Krok | Akce uživatele v prohlížeči | Vstupní data | Očekávaný výsledek v UI | Skutečný výsledek | Stav |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | Na `/dashboard/` kliknout u aktivní rezervace na tlačítko **Zrušit rezervaci** | — | Zobrazí se hláška *„Rezervace byla zrušena.“* Stav záznamu v tabulce se změní na **Zrušená** (záznam zůstává v historii). | | [ ] PASS<br>[ ] FAIL |
| 2 | Otevřít `/reservations/new/` pro stejný termín | Původní datum a čas | Původně rezervované místo je v mapě parkoviště opět zelené (volné). | | [ ] PASS<br>[ ] FAIL |

---

### UC4: Přidání zaměstnance

#### Formulář MT-07: Vytvoření účtu nového zaměstnance a vynucená změna hesla
* **Cíl testu:** Ověřit vygenerování dočasného hesla správcem a povinnost jeho změny při prvním přihlášení.
* **Vstupní podmínky:** Přihlášený správce `admin@firma.cz`.

| Krok | Akce uživatele v prohlížeči | Vstupní data | Očekávaný výsledek v UI | Skutečný výsledek | Stav |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | Přejít na `/manage/users/add/`, zadat existující e-mail a odeslat | `jan.novak@firma.cz` | Formulář zobrazí chybu *„Uživatel s tímto e-mailem již existuje.“* | | [ ] PASS<br>[ ] FAIL |
| 2 | Zadat nový firemní e-mail a kliknout na **Vytvořit zaměstnance** | `karel.dvorak@firma.cz` | Zobrazí se potvrzení s vygenerovaným 14znakovým dočasným heslem. | | [ ] PASS<br>[ ] FAIL |
| 3 | Odhlásit správce a přihlásit se jako `karel.dvorak@firma.cz` vygenerovaným heslem | `karel.dvorak@firma.cz`<br>*<dočasné heslo>* | Systém uživatele nepustí na dashboard, ale přesměruje ho na `/password/change/`. | | [ ] PASS<br>[ ] FAIL |
| 4 | Zadat nové vlastní heslo a potvrdit | `NoveBezpecneHeslo1!` | Zobrazí se hláška *„Heslo bylo změněno.“* a otevře se `/dashboard/`. | | [ ] PASS<br>[ ] FAIL |

---

### UC5: Odebrání zaměstnance

#### Formulář MT-08: Odstranění zaměstnance a uvolnění jeho rezervací
* **Cíl testu:** Ověřit ochranu proti smazání vlastního účtu správce a korektní smazání zaměstnance včetně jeho budoucích rezervací.
* **Vstupní podmínky:** Přihlášený správce `admin@firma.cz`. Zaměstnanec `karel.dvorak@firma.cz` má vytvořenou budoucí aktivní rezervaci na místo `A01`.

| Krok | Akce uživatele v prohlížeči | Vstupní data | Očekávaný výsledek v UI | Skutečný výsledek | Stav |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | Otevřít správu uživatelů `/manage/users/` | — | Zobrazí se seznam všech účtů včetně počtu jejich rezervací. U účtu přihlášeného správce není dostupné smazání sebe sama. | | [ ] PASS<br>[ ] FAIL |
| 2 | U uživatele `karel.dvorak@firma.cz` kliknout na **Odebrat** a potvrdit | — | Zobrazí se hláška *„Uživatel karel.dvorak@firma.cz byl odebrán.“*, účet zmizí ze seznamu. | | [ ] PASS<br>[ ] FAIL |
| 3 | Ověřit dostupnost místa `A01` v termínu smazaného uživatele | Původní termín | Místo `A01` je opět volné k rezervaci pro ostatní zaměstnance. | | [ ] PASS<br>[ ] FAIL |

---

### UC6: Správa všech rezervací

#### Formulář MT-09: Filtrování rezervací a nucené storno správcem
* **Cíl testu:** Ověřit přehled všech rezervací v administraci, filtrování a možnost zrušení cizí rezervace správcem.
* **Vstupní podmínky:** Přihlášený správce `admin@firma.cz`. Zaměstnanec `petr.svoboda@firma.cz` má aktivní rezervaci na místo `A02`.

| Krok | Akce uživatele v prohlížeči | Vstupní data | Očekávaný výsledek v UI | Skutečný výsledek | Stav |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | Otevřít `/manage/reservations/` a zadat filtr podle e-mailu a stavu | Hledat: `petr.svoboda`<br>Stav: `Aktivní` | V tabulce zůstanou vyfiltrované pouze aktivní rezervace Petra Svobody. | | [ ] PASS<br>[ ] FAIL |
| 2 | Kliknout na **Zrušit rezervaci** u vybraného záznamu | — | Zobrazí se hláška *„Rezervace byla zrušena a uživatel informován.“* Stav se změní na **Zrušená**. | | [ ] PASS<br>[ ] FAIL |
| 3 | Ověřit odchozí notifikaci (v konzoli serveru při `console.EmailBackend`) | — | V terminálu se vypíše odeslaný e-mail adresovaný na `petr.svoboda@firma.cz` s informací o zrušení místa `A02`. | | [ ] PASS<br>[ ] FAIL |

---

## 3. Souhrnný protokol o provedení UAT

* **Datum testování:** `____. ____. 2026`
* **Testoval:** `Pavel Michenka`
* **Prostředí:** `Ubuntu 24.04 / Python 3 / Django / Prohlížeč Firefox`
* **Celkový výsledek:** `[ ] Schváleno bez závad` / `[ ] Schváleno s drobnými výhradami`