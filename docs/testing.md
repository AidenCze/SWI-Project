# Testování systému a testovací scénáře (ParkSys)



## 1. Metodika testování

Testování aplikace je postaveno na automatizované testovací sadě v souboru `src/rezervace/tests.py` s využitím vestavěného frameworku `django.test.TestCase`. Každý běh testů automaticky vytváří izolovanou in-memory testovací databázi, aplikuje migrace a po dokončení ji zničí.

Testovací sada kombinuje dvě úrovně ověření:
1. **Unit Tests:** Ověřují izolovanou byznys logiku doménových entit — přechody stavů (`PendingState`, `ActiveState`, `CancelledState`, `ExpiredState`),výpočet obsazenosti v `ParkingSpot.isAvailable()` apod.
2. **Integrační testy (End-to-End):** Simulují HTTP požadavky (`GET`, `POST`) prostřednictvím `django.test.Client` pro různé uživatelské role (anonymní uživatel, správce `is_staff=True`) včetně validace formulářů a race condition.

---

## 2. Testovací scénáře podle případů užití (UC1–UC6)

| ID | Use Case | Název testovacího scénáře | Vstupní podmínky (Preconditions) | Kroky provedení a testovací data | Očekávaný výsledek a stav v DB | Stav |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **TC-01** | **UC1:** Přihlášení do systému | Úspěšné přihlášení zaměstnance | Existuje aktivní účet `jan.novak@firma.cz`. | 1. Otevřít `/login/`.<br>2. Zadat platný e-mail a heslo.<br>3. Odeslat formulář (`POST`). | Uživatel je autentizován (`is_authenticated=True`), přesměrování na `/dashboard/` (`HTTP 302`). | **PASS** |
| **TC-02** | **UC1:** Přihlášení do systému | Neplatné heslo a přístup anonymního uživatele | Uživatel není přihlášen. | 1. Odeslat `POST /login/` s chybným heslem.<br>2. Pokusit se otevřít chráněné `/dashboard/`. | Přihlášení odmítnuto (`HTTP 200` s chybou); přímý přístup na `/dashboard/` přesměrován na `/login/` (`HTTP 302`). | **PASS** |
| **TC-03** | **UC1:** Přihlášení do systému | Vynucená změna dočasného hesla | Nově založený účet má `must_change_password=True`. | 1. Přihlásit se dočasným heslem.<br>2. Přejít na `/dashboard/`.<br>3. Vyplnit nové heslo na `/password/change/`. | První přístup přesměruje na `/password/change/`; po uložení se příznak nastaví na `False`. | **PASS** |
| **TC-04** | **UC2:** Rezervace parkovacího místa | Vytvoření a potvrzení rezervace (Happy Path) | Přihlášený zaměstnanec, volné místo `A01` na zítřek `08:00–16:00`. | 1. Vybrat místo (`POST /reservations/lock/`).<br>2. Potvrdit formulář (`POST /reservations/new/`). | V kroku 1 vznikne zámek v `PendingState` (`locked_until` +5 min). V kroku 2 přejde do `ActiveState`, zámek se vynuluje. | **PASS** |
| **TC-05** | **UC2:** Rezervace parkovacího místa | Souběh dvou uživatelů (Race Condition Lock) | Uživatel 1 drží zámek `PENDING` na místo `A01`. | 1. Uživatel 2 odešle požadavek na zamčení stejného místa `A01` ve stejném čase. | Server vrátí `HTTP 409 Conflict` (`occupied`), místo zůstává rezervováno pro Uživatele 1. | **PASS** |
| **TC-06** | **UC2:** Rezervace parkovacího místa | Validace neplatného času a přesun existující rezervace | Přihlášený zaměstnanec již má aktivní rezervaci na místo `A01` (`08:00–16:00`). | 1. Odeslat rezervaci s `Od=16:00, Do=08:00`.<br>2. Odeslat rezervaci na jiné místo `A02` ve stejném čase (`08:00–16:00`). | Neplatný čas vrátí validační chybu (`HTTP 200`). Výběr `A02` přesměruje (`HTTP 302`), přesune stávající rezervaci na `A02` a místo `A01` okamžitě uvolní. | **PASS** |
| **TC-07** | **UC2:** Rezervace parkovacího místa | Automatické uvolnění expirovaného zámku a archivace proběhlých rezervací | V DB existuje `PENDING` zámek starší 5 min a včerejší `ACTIVE` rezervace. | 1. Načíst `/dashboard/` nebo zavolat zámek nad místem. | Expirovaný `PENDING` draft se fyzicky smaže (Hard Delete); včerejší `ACTIVE` rezervace přejde do `ExpiredState`. | **PASS** |
| **TC-08** | **UC3:** Zrušení rezervace | Zrušení vlastní aktivní rezervace vs. ochrana cizí rezervace | Existuje aktivní rezervace uživatele `jan.novak@firma.cz`. | 1. Přihlásit se jako `petr.svoboda@firma.cz` a zavolat `POST /reservations/<id>/delete/`.<br>2. Přihlásit se jako vlastník a zavolat totéž. | Cizí uživatel dostane `HTTP 404`. Vlastník rezervaci zruší: stav přejde na `CancelledState` (Soft Delete), místo `A01` je opět volné. | **PASS** |
| **TC-09** | **UC4:** Přidání zaměstnance | Založení nového účtu správcem a odmítnutí duplicity | Přihlášený správce (`is_staff=True`). | 1. Odeslat `POST /manage/users/add/` s `new.employee@example.com`.<br>2. Znovu odeslat stejný e-mail. | Při 1. pokusu vznikne `User` s vygenerovaným 14znakovým heslem a `must_change_password=True`. Při 2. pokusu formulář vrátí chybu duplicity. | **PASS** |
| **TC-10** | **UC5:** Odebrání zaměstnance | Smazání zaměstnance s uvolněním budoucích rezervací | Zaměstnanec má budoucí `ACTIVE` rezervaci na místo `A01`. | 1. Správce odešle `POST /manage/users/<admin_id>/delete/`.<br>2. Správce odešle `POST /manage/users/<emp_id>/delete/`. | Smazání vlastního účtu správce je zamítnuto. Účet zaměstnance je odstraněn (`CASCADE`) a místo `A01` hlásí `isAvailable() == True`. | **PASS** |
| **TC-11** | **UC6:** Správa všech rezervací | Filtrování rezervací a nucené zrušení s notifikací | Přihlášený správce; v DB existuje aktivní rezervace zaměstnance. | 1. Otevřít `/manage/reservations/?q=jan.novak&state=ACTIVE`.<br>2. Zavolat `POST /manage/reservations/<id>/delete/`. | Přehled zobrazí filtrovaný záznam. Po zrušení přejde rezervace do `CancelledState` a odejde e-mail na adresu zaměstnance. | **PASS** |

---



## 3. Spuštění testů a protokol o výsledku

Testovací sadu lze spustit ze složky `src/` příkazem:

```bash
python3 manage.py test

Found 30 test(s).
Creating test database for alias 'default'...
System check identified no issues (0 silenced).
..............................
----------------------------------------------------------------------
Ran 30 tests in 29.354s

OK
Destroying test database for alias 'default'...

```
