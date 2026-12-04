from django.apps import AppConfig


class FleetConfig(AppConfig):
    name = 'fleet'

    def ready(self):
        # Inaunganisha signals za madeni ya serikali (TRA, Bima, Maegesho, Wrong Parking).
        from fleet import gov_debts  # noqa: F401
