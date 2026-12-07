from django.core.management import call_command
from django.core.management.base import BaseCommand

from inventory.models import User


class Command(BaseCommand):
    help = "Create sample users (stock1/123, cashier1/123) and import the Expirivent dataset."

    def handle(self, *args, **options):
        for username, role in (("stock1", User.Role.STOCKING), ("cashier1", User.Role.CASHIER)):
            user, created = User.objects.get_or_create(username=username, defaults={"role": role})
            user.role = role
            user.set_password("123")
            user.save()
            self.stdout.write(f"{'Created' if created else 'Updated'} user {username} ({role})")
        call_command("import_expirivent_dataset")
