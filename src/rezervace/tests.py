from datetime import date, time, timedelta

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase
from django.utils import timezone

from .models import (
    ActiveState,
    CancelledState,
    ExpiredState,
    ParkingLot,
    ParkingSpot,
    PendingState,
    Reservation,
)


class ReservationStateTests(TestCase):
    """Unit testy návrhového vzoru State a jeho přechodů."""

    def setUp(self):
        self.user = User.objects.create_user(username='employee', password='test-password')
        lot = ParkingLot.objects.create(name='Main lot', floor=0)
        self.spot = ParkingSpot.objects.create(lot=lot, number='A1')

    def create_reservation(self, state_code=Reservation.State.PENDING):
        return Reservation.objects.create(
            user=self.user,
            spot=self.spot,
            date=date.today(),
            start_time=time(8),
            end_time=time(16),
            state_code=state_code,
            locked_until=timezone.now() + timedelta(minutes=5),
        )

    def test_pending_reservation_can_be_confirmed(self):
        reservation = self.create_reservation()

        self.assertIsInstance(reservation.getState(), PendingState)
        self.assertTrue(reservation.confirm())
        reservation.refresh_from_db()
        self.assertIsInstance(reservation.getState(), ActiveState)
        self.assertIsNone(reservation.locked_until)

    def test_active_reservation_can_be_cancelled(self):
        reservation = self.create_reservation(Reservation.State.ACTIVE)

        self.assertTrue(reservation.cancel())
        reservation.refresh_from_db()
        self.assertIsInstance(reservation.getState(), CancelledState)

    def test_active_reservation_can_expire(self):
        reservation = self.create_reservation(Reservation.State.ACTIVE)

        self.assertTrue(reservation.expire())
        reservation.refresh_from_db()
        self.assertIsInstance(reservation.getState(), ExpiredState)

    def test_pending_reservation_cancel_deletes_reservation(self):
        reservation = self.create_reservation()

        self.assertTrue(reservation.cancel())
        self.assertFalse(Reservation.objects.filter(pk=reservation.pk).exists())

    def test_cancelled_state_rejects_transitions(self):
        reservation = self.create_reservation(Reservation.State.CANCELLED)

        self.assertFalse(reservation.confirm())
        self.assertFalse(reservation.cancel())
        self.assertFalse(reservation.expire())

    def test_expired_state_rejects_transitions(self):
        reservation = self.create_reservation(Reservation.State.EXPIRED)

        self.assertFalse(reservation.confirm())
        self.assertFalse(reservation.cancel())
        self.assertFalse(reservation.expire())


class ParkingAvailabilityTests(TestCase):
    """Unit testy doménové logiky obsazenosti parkovacích míst."""

    def setUp(self):
        self.user = User.objects.create_user(username='employee', password='test-password')
        self.lot = ParkingLot.objects.create(name='Main lot', floor=0)
        self.spot = ParkingSpot.objects.create(lot=self.lot, number='A1')

    def test_overlapping_active_reservation_blocks_spot(self):
        Reservation.objects.create(
            user=self.user,
            spot=self.spot,
            date=date.today(),
            start_time=time(9),
            end_time=time(11),
            state_code=Reservation.State.ACTIVE,
        )

        self.assertFalse(self.spot.isAvailable(date.today(), time(10), time(12)))

    def test_cancelled_reservation_does_not_block_spot(self):
        Reservation.objects.create(
            user=self.user,
            spot=self.spot,
            date=date.today(),
            start_time=time(9),
            end_time=time(11),
            state_code=Reservation.State.CANCELLED,
        )

        self.assertTrue(self.spot.isAvailable(date.today(), time(10), time(12)))

    def test_pillar_and_empty_cells_are_not_reservable(self):
        pillar = ParkingSpot.objects.create(
            lot=self.lot,
            number='',
            cell_kind=ParkingSpot.CellKind.PILLAR,
            layout_row=2,
            layout_column=2,
        )
        empty = ParkingSpot.objects.create(
            lot=self.lot,
            number='',
            cell_kind=ParkingSpot.CellKind.EMPTY,
            layout_row=2,
            layout_column=3,
        )

        self.assertFalse(pillar.isAvailable(date.today(), time(8), time(16)))
        self.assertFalse(empty.isAvailable(date.today(), time(8), time(16)))


class ReservationExpirationTests(TestCase):
    def test_past_active_reservation_is_expired_from_dashboard(self):
        user = User.objects.create_user(
            username='expired-user',
            password='test-password',
        )
        lot = ParkingLot.objects.create(name='Lot', floor=0)
        spot = ParkingSpot.objects.create(lot=lot, number='E1')
        reservation = Reservation.objects.create(
            user=user,
            spot=spot,
            date=date.today() - timedelta(days=1),
            start_time=time(8),
            end_time=time(16),
            state_code=Reservation.State.ACTIVE,
        )

        self.client.login(username='expired-user', password='test-password')
        response = self.client.get('/dashboard/')

        self.assertEqual(response.status_code, 200)
        reservation.refresh_from_db()
        self.assertEqual(reservation.state_code, Reservation.State.EXPIRED)
        self.assertIsInstance(reservation.getState(), ExpiredState)


class ReservationLockTests(TestCase):
    def setUp(self):
        self.first_user = User.objects.create_user(
            username='first',
            email='first@example.com',
            password='test-password',
        )
        self.second_user = User.objects.create_user(
            username='second',
            email='second@example.com',
            password='test-password',
        )
        lot = ParkingLot.objects.create(name='Main lot', floor=0)
        self.spot = ParkingSpot.objects.create(lot=lot, number='A1')

    def lock_payload(self):
        return {
            'spot': self.spot.id,
            'date': date.today().isoformat(),
            'start_time': '08:00',
            'end_time': '16:00',
        }

    def test_first_user_lock_is_visible_to_second_user(self):
        self.client.login(username='first', password='test-password')
        lock_response = self.client.post('/reservations/lock/', self.lock_payload())
        self.assertEqual(lock_response.status_code, 200)

        self.client.login(username='second', password='test-password')
        fragment_response = self.client.get(
            '/reservations/new/grid/',
            {
                'date': date.today().isoformat(),
                'start_time': '08:00',
                'end_time': '16:00',
            },
        )
        self.assertContains(fragment_response, 'Vybráno jiným uživatelem')

    def test_second_user_cannot_take_currently_locked_spot(self):
        self.client.login(username='first', password='test-password')
        self.assertEqual(
            self.client.post('/reservations/lock/', self.lock_payload()).status_code,
            200,
        )

        self.client.login(username='second', password='test-password')
        response = self.client.post('/reservations/lock/', self.lock_payload())
        self.assertEqual(response.status_code, 409)

    def test_expired_pending_reservation_releases_spot(self):
        lock = Reservation.objects.create(
            user=self.first_user,
            spot=self.spot,
            date=date.today(),
            start_time=time(8),
            end_time=time(16),
            state_code=Reservation.State.PENDING,
            locked_until=timezone.now() - timedelta(minutes=1),
        )

        self.client.login(username='second', password='test-password')
        response = self.client.post('/reservations/lock/', self.lock_payload())

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Reservation.objects.filter(pk=lock.pk).exists())


class AdministrationTests(TestCase):
    def setUp(self):
        self.employee = User.objects.create_user(
            username='employee',
            email='employee@example.com',
            password='test-password',
        )
        self.admin = User.objects.create_user(
            username='admin',
            email='admin@example.com',
            password='test-password',
            is_staff=True,
        )

    def test_employee_cannot_open_admin_dashboard(self):
        self.client.login(username='employee', password='test-password')

        response = self.client.get('/manage/')

        self.assertEqual(response.status_code, 302)

    def test_staff_can_open_admin_dashboard(self):
        self.client.login(username='admin', password='test-password')

        response = self.client.get('/manage/')

        self.assertEqual(response.status_code, 200)

    def test_admin_access_button_is_visible_for_staff(self):
        self.client.login(username='admin', password='test-password')

        response = self.client.get('/dashboard/')

        self.assertContains(response, 'Administrace')
        self.assertContains(response, '/manage/')

    def test_dashboard_contains_theme_and_password_controls(self):
        self.client.login(username='employee', password='test-password')

        response = self.client.get('/dashboard/')

        self.assertContains(response, 'id="themeToggle"')
        self.assertContains(response, 'parksys-theme')
        self.assertContains(response, 'Změnit heslo')

    def test_staff_can_create_employee(self):
        self.client.login(username='admin', password='test-password')

        response = self.client.post('/manage/users/add/', {
            'email': 'new.employee@example.com',
        })

        self.assertEqual(response.status_code, 200)
        user = User.objects.get(email='new.employee@example.com')
        self.assertEqual(user.username, 'new.employee@example.com')
        self.assertContains(response, 'Účet byl vytvořen')
        self.assertContains(response, 'new.employee@example.com')
        self.assertContains(response, 'Dočasné heslo:')
        self.assertTrue(user.parksys_profile.must_change_password)

    def test_new_employee_is_forced_to_change_password(self):
        user = User.objects.create_user(
            username='forced',
            email='forced@example.com',
            password='Temporary123!',
        )
        user.parksys_profile.must_change_password = True
        user.parksys_profile.save()
        self.client.login(username='forced', password='Temporary123!')

        response = self.client.get('/dashboard/')

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, '/password/change/')

    def test_user_can_change_password(self):
        user = User.objects.create_user(
            username='changing',
            email='changing@example.com',
            password='Temporary123!',
        )
        self.client.login(username='changing', password='Temporary123!')

        response = self.client.post('/password/change/', {
            'old_password': 'Temporary123!',
            'new_password1': 'Permanent-Password-456!',
            'new_password2': 'Permanent-Password-456!',
        })

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, '/dashboard/')
        user.refresh_from_db()
        self.assertTrue(user.check_password('Permanent-Password-456!'))
        self.assertFalse(user.parksys_profile.must_change_password)

    def test_staff_can_create_lot_and_spots_with_layout(self):
        self.client.login(username='admin', password='test-password')

        lot_response = self.client.post('/manage/lots/add/', {
            'name': 'Nadzemní parkoviště',
            'floor': 1,
            'layout_rows': 3,
            'layout_columns': 5,
        })

        lot = ParkingLot.objects.get(name='Nadzemní parkoviště')
        spot_response = self.client.post(f'/manage/lots/{lot.id}/spots/add/', {
            'number': 'N01',
            'cell_kind': 'SPOT',
            'spot_type': 'NORMAL',
            'is_active': 'on',
            'layout_row': 2,
            'layout_column': 4,
        })

        self.assertEqual(lot_response.status_code, 302)
        self.assertEqual(spot_response.status_code, 302)
        spot = ParkingSpot.objects.get(lot=lot, number='N01')
        self.assertEqual((spot.layout_row, spot.layout_column), (2, 4))

    def test_staff_can_bulk_create_spots(self):
        self.client.login(username='admin', password='test-password')
        lot = ParkingLot.objects.create(
            name='Hromadné parkoviště',
            floor=0,
            layout_rows=4,
            layout_columns=5,
        )

        response = self.client.post(
            f'/manage/lots/{lot.id}/spots/bulk/',
            {
                'prefix': 'A',
                'start_number': 1,
                'count': 12,
                'spot_type': 'NORMAL',
                'is_active': 'on',
                'start_row': 1,
                'start_column': 1,
                'direction': 'ROW',
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(lot.spots.count(), 12)
        self.assertTrue(lot.spots.filter(number='A01', layout_row=1, layout_column=1).exists())
        self.assertTrue(lot.spots.filter(number='A12', layout_row=3, layout_column=2).exists())


class UseCaseEndToEndTests(TestCase):
    """Integrační testy pokrývající všechny případy užití (UC1–UC6)."""

    def setUp(self):
        self.employee = User.objects.create_user(
            username='jan.novak@firma.cz',
            email='jan.novak@firma.cz',
            password='ValidPassword123!',
        )
        self.other_employee = User.objects.create_user(
            username='petr.svoboda@firma.cz',
            email='petr.svoboda@firma.cz',
            password='ValidPassword123!',
        )
        self.admin = User.objects.create_user(
            username='admin@firma.cz',
            email='admin@firma.cz',
            password='AdminPassword123!',
            is_staff=True,
        )
        self.lot = ParkingLot.objects.create(name='Severní parkoviště', floor=0)
        self.spot_a1 = ParkingSpot.objects.create(lot=self.lot, number='A01', layout_row=1, layout_column=1)
        self.spot_a2 = ParkingSpot.objects.create(lot=self.lot, number='A02', layout_row=1, layout_column=2)
        self.target_date = date.today() + timedelta(days=1)

    # --- UC1: Přihlášení do systému ---
    def test_uc1_login_success_and_invalid_credentials(self):
        # Neúspěšné přihlášení se špatným heslem
        bad_response = self.client.post('/login/', {
            'username': 'jan.novak@firma.cz',
            'password': 'WrongPassword',
        })
        self.assertEqual(bad_response.status_code, 200)
        self.assertFalse(bad_response.wsgi_request.user.is_authenticated)

        # Úspěšné přihlášení
        ok_response = self.client.post('/login/', {
            'username': 'jan.novak@firma.cz',
            'password': 'ValidPassword123!',
        })
        self.assertEqual(ok_response.status_code, 302)
        self.assertTrue(ok_response.wsgi_request.user.is_authenticated)

    def test_uc1_anonymous_user_redirected_to_login(self):
        response = self.client.get('/dashboard/')
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login/', response.url)

    # --- UC2: Rezervace parkovacího místa ---
    def test_uc2_create_reservation_end_to_end(self):
        self.client.login(username='jan.novak@firma.cz', password='ValidPassword123!')

        # Krok 1: Dočasný zámek místa (PendingState)
        lock_res = self.client.post('/reservations/lock/', {
            'spot': self.spot_a1.id,
            'date': self.target_date.isoformat(),
            'start_time': '08:00',
            'end_time': '16:00',
        })
        self.assertEqual(lock_res.status_code, 200)
        self.assertEqual(Reservation.objects.filter(state_code=Reservation.State.PENDING).count(), 1)

        # Krok 2: Potvrzení formuláře (přechod do ActiveState)
        create_res = self.client.post('/reservations/new/', {
            'date': self.target_date.isoformat(),
            'start_time': '08:00',
            'end_time': '16:00',
            'spot': self.spot_a1.id,
        })
        self.assertEqual(create_res.status_code, 302)
        self.assertEqual(create_res.url, '/dashboard/')

        reservation = Reservation.objects.get(user=self.employee, spot=self.spot_a1)
        self.assertEqual(reservation.state_code, Reservation.State.ACTIVE)
        self.assertIsInstance(reservation.getState(), ActiveState)
        self.assertIsNone(reservation.locked_until)

    def test_uc2_reject_invalid_time_range_and_move_existing_user_reservation(self):
        self.client.login(username='jan.novak@firma.cz', password='ValidPassword123!')

        # 1. Neplatný časový rozsah (Od >= Do) -> vrátí formulář s chybou (200)
        invalid_time = self.client.post('/reservations/new/', {
            'date': self.target_date.isoformat(),
            'start_time': '16:00',
            'end_time': '08:00',
            'spot': self.spot_a1.id,
        })
        self.assertEqual(invalid_time.status_code, 200)
        self.assertEqual(Reservation.objects.count(), 0)

        # 2. Platná první rezervace na místo A01
        existing = Reservation.objects.create(
            user=self.employee,
            spot=self.spot_a1,
            date=self.target_date,
            start_time=time(8, 0),
            end_time=time(16, 0),
            state_code=Reservation.State.ACTIVE,
        )

        # 3. Výběr jiného místa A02 ve stejném čase -> přesune stávající rezervaci (302)
        move_res = self.client.post('/reservations/new/', {
            'date': self.target_date.isoformat(),
            'start_time': '08:00',
            'end_time': '16:00',
            'spot': self.spot_a2.id,
        })
        self.assertEqual(move_res.status_code, 302)
        self.assertEqual(Reservation.objects.filter(user=self.employee).count(), 1)
        existing.refresh_from_db()
        self.assertEqual(existing.spot, self.spot_a2)
        self.assertTrue(self.spot_a1.isAvailable(self.target_date, time(8, 0), time(16, 0)))

    # --- UC3: Zrušení rezervace ---
    def test_uc3_employee_can_cancel_own_reservation_but_not_others(self):
        reservation = Reservation.objects.create(
            user=self.employee,
            spot=self.spot_a1,
            date=self.target_date,
            start_time=time(8, 0),
            end_time=time(16, 0),
            state_code=Reservation.State.ACTIVE,
        )

        # Cizí uživatel nesmí rezervaci zrušit (404)
        self.client.login(username='petr.svoboda@firma.cz', password='ValidPassword123!')
        forbidden_res = self.client.post(f'/reservations/{reservation.id}/delete/')
        self.assertEqual(forbidden_res.status_code, 404)
        reservation.refresh_from_db()
        self.assertEqual(reservation.state_code, Reservation.State.ACTIVE)

        # Vlastník rezervaci úspěšně zruší (Soft Delete -> CancelledState)
        self.client.login(username='jan.novak@firma.cz', password='ValidPassword123!')
        ok_res = self.client.post(f'/reservations/{reservation.id}/delete/')
        self.assertEqual(ok_res.status_code, 302)
        reservation.refresh_from_db()
        self.assertEqual(reservation.state_code, Reservation.State.CANCELLED)
        self.assertIsInstance(reservation.getState(), CancelledState)

    # --- UC4: Přidání zaměstnance ---
    def test_uc4_reject_duplicate_email_and_non_staff_access(self):
        # Běžný zaměstnanec nemá přístup
        self.client.login(username='jan.novak@firma.cz', password='ValidPassword123!')
        denied = self.client.post('/manage/users/add/', {'email': 'novy@firma.cz'})
        self.assertEqual(denied.status_code, 302)

        # Správce zadá duplicitní e-mail
        self.client.login(username='admin@firma.cz', password='AdminPassword123!')
        duplicate = self.client.post('/manage/users/add/', {'email': 'jan.novak@firma.cz'})
        self.assertEqual(duplicate.status_code, 200)
        self.assertEqual(User.objects.filter(email='jan.novak@firma.cz').count(), 1)

    # --- UC5: Odebrání zaměstnance ---
    def test_uc5_admin_deletes_employee_and_releases_future_reservations(self):
        future_res = Reservation.objects.create(
            user=self.employee,
            spot=self.spot_a1,
            date=self.target_date,
            start_time=time(8, 0),
            end_time=time(16, 0),
            state_code=Reservation.State.ACTIVE,
        )
        self.client.login(username='admin@firma.cz', password='AdminPassword123!')

        # Správce nemůže smazat sám sebe
        self_delete = self.client.post(f'/manage/users/{self.admin.id}/delete/')
        self.assertEqual(self_delete.status_code, 302)
        self.assertTrue(User.objects.filter(pk=self.admin.id).exists())

        # Správce odebere zaměstnance -> účet zmizí a budoucí rezervace jsou uvolněny
        delete_res = self.client.post(f'/manage/users/{self.employee.id}/delete/')
        self.assertEqual(delete_res.status_code, 302)
        self.assertFalse(User.objects.filter(pk=self.employee.id).exists())
        self.assertFalse(Reservation.objects.filter(pk=future_res.id).exists())
        self.assertTrue(self.spot_a1.isAvailable(self.target_date, time(8, 0), time(16, 0)))

    # --- UC6: Správa všech rezervací ---
    def test_uc6_admin_filters_and_cancels_any_reservation_with_email(self):
        reservation = Reservation.objects.create(
            user=self.employee,
            spot=self.spot_a1,
            date=self.target_date,
            start_time=time(8, 0),
            end_time=time(16, 0),
            state_code=Reservation.State.ACTIVE,
        )
        self.client.login(username='admin@firma.cz', password='AdminPassword123!')

        # Filtrování v přehledu všech rezervací
        list_res = self.client.get('/manage/reservations/', {
            'q': 'jan.novak',
            'state': Reservation.State.ACTIVE,
        })
        self.assertEqual(list_res.status_code, 200)
        self.assertContains(list_res, 'A01')

        # Zrušení rezervace správcem a kontrola odchozího e-mailu
        cancel_res = self.client.post(f'/manage/reservations/{reservation.id}/delete/')
        self.assertEqual(cancel_res.status_code, 302)

        reservation.refresh_from_db()
        self.assertEqual(reservation.state_code, Reservation.State.CANCELLED)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['jan.novak@firma.cz'])
        self.assertIn('A01', mail.outbox[0].body)