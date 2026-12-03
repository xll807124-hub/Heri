from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from identity.models import PhoneCode
from identity.phone import local_code, normalized, secret_digest


class Command(BaseCommand):
    help = "Inspect the active local test SMS code from a trusted development terminal"

    def add_arguments(self, parser):
        parser.add_argument("phone")
        parser.add_argument("--purpose", choices=["LOGIN", "SET_PASSWORD"], default="LOGIN")

    def handle(self, *args, **options):
        if settings.APP_ENV != "development":
            raise CommandError("Local SMS inspection is disabled outside development")
        phone = normalized(options["phone"])
        if not phone:
            raise CommandError("Invalid phone")
        challenge = PhoneCode.objects.filter(phone_hash=secret_digest(phone), purpose=options["purpose"],
            delivery_state="SENT", consumed_at__isnull=True, expires_at__gt=timezone.now()).order_by("-created_at").first()
        if not challenge:
            raise CommandError("No active local code")
        self.stdout.write(local_code(challenge.challenge_id))
