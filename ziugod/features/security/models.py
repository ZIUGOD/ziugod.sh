from django.db import models


class LoginFailure(models.Model):
    """Recent failed sign-ins of one address, or of one address trying one name.

    Kept in the database so every server process sees the same count, and it
    survives a restart. Only a hash of the address and name is stored.
    """

    key = models.CharField(max_length=64, unique=True)
    count = models.PositiveIntegerField(default=0)
    last = models.DateTimeField(db_index=True)

    class Meta:
        db_table = "login_failures"

    def __str__(self):
        return f"{self.key[:12]}: {self.count}"
