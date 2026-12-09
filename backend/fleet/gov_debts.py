"""Madeni ya serikali ndani ya Madeni Yangu.

TRA: makadirio ya mwaka yanagawanywa robo 4. Robo ikiisha bila kulipwa, deni lake linaonekana.
Bima: ukiweka bima, deni la bima ijayo linatengenezwa na linaonekana mwaka ukiisha.
Maegesho: ushuru wa kawaida TSh 500 kwa siku unakua yenyewe hadi ulipe. Awamu zinaruhusiwa.
  Si kila siku unatozwa, kwa hiyo deni halisi unaweza kulisahihisha kwa mkono (adjust).
Wrong Parking na faini nyingine za serikali hulipwa lote kwa kawaida; Maegesho huruhusu awamu.
Police Fine: inalipwa papo hapo. Deni linawekwa kwa mkono tu ikitokea.

Malipo kwenye fomu ya Payment au Insurance yanafunga deni husika kiotomatiki (kuanzia deni la zamani zaidi).
"""
import calendar
from datetime import date, timedelta

from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver
from rest_framework.exceptions import ValidationError

from fleet.models import InsuranceRecord, PaymentRecord
from fleet.personal_debts import DebtPayment, PersonalDebt

# Aina ya malipo kwenye fomu ya Payment -> aina ya deni la serikali.
PAYMENT_TO_GOV = {
    "TRA": "tra",
    "maegesho": "maegesho",
    "wrong_parking": "wrong_parking",
    "police": "police",
}
QUARTER_ENDS = [(3, 31), (6, 30), (9, 30), (12, 31)]
MAEGESHO_RATE = 500  # TSh kwa siku


def add_months(d: date, n: int) -> date:
    m = d.month - 1 + n
    y = d.year + m // 12
    m = m % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def open_debts(vehicle, gov_type, exclude_ids=None):
    """Madeni ya serikali yenye salio kwa gari hili, la zamani zaidi kwanza."""
    qs = PersonalDebt.objects.select_for_update().filter(owner=vehicle.owner, vehicle=vehicle, gov_type=gov_type)
    if exclude_ids:
        qs = qs.exclude(pk__in=exclude_ids)
    debts = [d for d in qs if d.balance > 0]
    debts.sort(key=lambda d: (d.active_from or d.date_incurred, d.id))
    return debts


def apply_payment(vehicle, gov_type, amount, paid_on, note, exclude_debt_ids=None, **link) -> int:
    """Inagawa malipo kwenye madeni yaliyo wazi bila kuruhusu malipo ya pamoja kuzidisha salio."""
    with transaction.atomic():
        left = amount
        for debt in open_debts(vehicle, gov_type, exclude_ids=exclude_debt_ids):
            if left <= 0:
                break
            balance = debt.balance
            if debt.allow_partial:
                pay = min(left, balance)
            elif left >= balance:
                pay = balance
            else:
                continue
            if pay > 0:
                DebtPayment.objects.create(debt=debt, amount=pay, paid_on=paid_on, note=note, **link)
                left -= pay
        return amount - left


def _new_debt(vehicle, **fields):
    return PersonalDebt.objects.create(
        owner=vehicle.owner,
        vehicle=vehicle,
        vehicle_plate=vehicle.name,
        category="serikali",
        **fields,
    )


@transaction.atomic
def create_tra_plan(vehicle, year: int, annual_amount: int):
    """Makadirio ya mwaka -> robo 4. Madeni ya robo yanaonekana siku inayofuata baada ya robo kuisha."""
    if PersonalDebt.objects.filter(owner=vehicle.owner, vehicle=vehicle, gov_type="tra",
                                   date_incurred__year=year).exists():
        raise ValidationError({"year": f"Makadirio ya TRA ya {year} kwa gari hili yameshawekwa."})
    base = annual_amount // 4
    amounts = [base, base, base, annual_amount - 3 * base]
    created = []
    for i, (month, day) in enumerate(QUARTER_ENDS):
        end = date(year, month, day)
        created.append(_new_debt(
            vehicle,
            creditor="TRA",
            gov_type="tra",
            description=f"TRA Q{i + 1} {year}",
            amount=amounts[i],
            date_incurred=end,
            due_date=end,
            active_from=end + timedelta(days=1),
            allow_partial=False,
        ))
    # Malipo ya TRA ya mwaka huu yaliyokwisha andikwa yanafunga robo za mwanzo.
    old = PaymentRecord.objects.filter(vehicle=vehicle, payment_type="TRA", is_paid=True, day__year=year,
                                       debt_payments__isnull=True).order_by("day", "id")
    for p in old:
        apply_payment(vehicle, "tra", p.amount, p.day, p.note or "Malipo ya TRA", payment_record=p)
    return created


@transaction.atomic
def create_maegesho_debt(vehicle, start: date, rate: int = MAEGESHO_RATE, current_debt=None):
    """Ushuru wa kila siku unaanza kuhesabiwa tarehe `start`.
    Kama `current_debt` imetolewa, deni la sasa linawekwa sawa na kiasi hicho."""
    if PersonalDebt.objects.filter(owner=vehicle.owner, vehicle=vehicle, gov_type="maegesho",
                                   daily_rate__isnull=False).exists():
        raise ValidationError({"vehicle": "Maegesho ya gari hili yameshaanza kuhesabiwa."})
    debt = _new_debt(
        vehicle,
        creditor="Maegesho",
        gov_type="maegesho",
        description=f"Ushuru wa kila siku TSh {rate:,} tangu {start.strftime('%d-%m-%Y')}",
        amount=0,
        date_incurred=start,
        daily_rate=rate,
        accrue_from=start,
        allow_partial=True,
    )
    old = PaymentRecord.objects.filter(vehicle=vehicle, payment_type="maegesho", is_paid=True, day__gte=start,
                                       debt_payments__isnull=True).order_by("day", "id")
    for p in old:
        apply_payment(vehicle, "maegesho", p.amount, p.day, p.note or "Malipo ya Maegesho", payment_record=p)
    if current_debt is not None:
        set_current_debt(debt, current_debt)
    return [debt]


@transaction.atomic
def set_current_debt(debt, current_debt: int):
    """Inasahihisha deni linalokua kila siku ili salio la sasa liwe `current_debt`.
    Kuanzia hapo linaendelea kukua kawaida kila siku."""
    debt = PersonalDebt.objects.select_for_update().get(pk=debt.pk)
    raw = debt.accrued + debt.adjustment - debt.paid_total
    debt.adjustment += current_debt - raw
    debt.save(update_fields=["adjustment"])


# ------------------------------------------------------------------ signals

@receiver(post_save, sender=PaymentRecord)
@transaction.atomic
def _payment_closes_debt(sender, instance, created, update_fields=None, **kwargs):
    # Kuthibitisha rekodi (confirmed_at) hakubadilishi madeni.
    if update_fields and not ({"amount", "day", "payment_type", "vehicle", "is_paid"} & set(update_fields)):
        return
    linked_debt_ids = list(instance.debt_payments.values_list("debt_id", flat=True))
    list(PersonalDebt.objects.select_for_update().filter(pk__in=linked_debt_ids))
    instance.debt_payments.all().delete()  # hariri: hesabu upya
    gov_type = PAYMENT_TO_GOV.get(instance.payment_type)
    if gov_type and instance.is_paid:
        apply_payment(instance.vehicle, gov_type, instance.amount, instance.day,
                      instance.note or instance.get_payment_type_display(), payment_record=instance)


@receiver(post_save, sender=InsuranceRecord)
def _insurance_logic(sender, instance, created, update_fields=None, **kwargs):
    """Bima ikibadilishwa, malipo yaliyohusishwa na deni na deni la upya huunganishwa tena."""
    if update_fields and not ({"amount", "day", "months", "vehicle"} & set(update_fields)):
        return
    with transaction.atomic():
        vehicle = instance.vehicle
        generated = list(PersonalDebt.objects.select_for_update().filter(source_insurance=instance))
        if not created:
            linked_debt_ids = list(DebtPayment.objects.filter(insurance_record=instance).values_list("debt_id", flat=True))
            list(PersonalDebt.objects.select_for_update().filter(pk__in=linked_debt_ids))
            DebtPayment.objects.filter(insurance_record=instance).delete()
        if instance.amount > 0:
            apply_payment(
                vehicle, "bima", instance.amount, instance.day, "Bima imelipwa",
                exclude_debt_ids=[debt.pk for debt in generated],
                insurance_record=instance,
            )
        if not instance.amount or instance.months <= 0:
            for debt in generated:
                if debt.payments.exists():
                    debt.amount = max(debt.paid_total, 0)
                    debt.save(update_fields=["amount"])
                else:
                    debt.delete()
            return

        expiry = add_months(instance.day, instance.months)
        if generated:
            debt = generated[0]
            debt.amount = max(instance.amount, debt.paid_total)
            debt.date_incurred = expiry
            debt.due_date = expiry
            debt.active_from = expiry
            debt.description = f"Bima mpya, bima ya sasa inaisha {expiry.strftime('%d-%m-%Y')}"
            debt.save(update_fields=["amount", "date_incurred", "due_date", "active_from", "description"])
        else:
            _new_debt(
                vehicle,
                creditor="Bima",
                gov_type="bima",
                description=f"Bima mpya, bima ya sasa inaisha {expiry.strftime('%d-%m-%Y')}",
                amount=instance.amount,
                date_incurred=expiry,
                due_date=expiry,
                active_from=expiry,
                allow_partial=False,
                source_insurance=instance,
            )
