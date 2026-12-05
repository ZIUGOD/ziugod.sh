from django.conf import settings
from django.db import models, transaction
from django.views.decorators.debug import sensitive_variables

from . import crypto

_PROOF = b"ziugod"


class Vault(models.Model):
    """The key of a user's private notes, locked twice: by their password and
    by their recovery code. The key itself is never stored."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="vault"
    )
    password_lock = models.BinaryField()
    recovery_lock = models.BinaryField()
    # Something encrypted with the key, to tell whether a key is this vault's.
    proof = models.BinaryField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "vaults"

    def __str__(self):
        return f"vault #{self.pk}"

    def _context(self, purpose: str) -> str:
        return f"ziugod:vault:{purpose}:{self.user_id}"

    @classmethod
    @sensitive_variables()
    def create(cls, user, password: str) -> tuple["Vault", bytes, str]:
        """A new vault, its key and the recovery code to show once."""
        key = crypto.new_key()
        vault = cls(user=user)
        vault.proof = crypto.encrypt(key, _PROOF, vault._context("proof"))
        vault.lock_with_password(key, password)
        code = vault.new_recovery_code(key)
        # In a block of its own: if the user got a vault meanwhile, the
        # IntegrityError leaves the surrounding transaction usable.
        with transaction.atomic():
            vault.save(force_insert=True)
        return vault, key, code

    @sensitive_variables()
    def open_with_password(self, password: str) -> bytes | None:
        return crypto.open_lock(password, self.password_lock, self._context("password"))

    @sensitive_variables()
    def open_with_code(self, code: str) -> bytes | None:
        return crypto.open_lock(
            crypto.normalize_code(code), self.recovery_lock, self._context("recovery")
        )

    @sensitive_variables()
    def lock_with_password(self, key: bytes, password: str) -> None:
        self.password_lock = crypto.make_lock(password, key, self._context("password"))

    @sensitive_variables()
    def new_recovery_code(self, key: bytes) -> str:
        """Replaces the recovery lock; the previous code stops working."""
        code = crypto.new_recovery_code()
        self.recovery_lock = crypto.make_lock(
            crypto.normalize_code(code), key, self._context("recovery")
        )
        return code

    @sensitive_variables()
    def holds(self, key: bytes | None) -> bool:
        if key is None:
            return False
        try:
            return crypto.decrypt(key, self.proof, self._context("proof")) == _PROOF
        except crypto.Unreadable:
            return False


class AssignedPassword(models.Model):
    """Marks a password somebody else chose for the user (in the admin). A vault
    cannot be set up with it: whoever chose it could open the vault."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="assigned_password",
    )

    class Meta:
        db_table = "assigned_passwords"

    def __str__(self):
        return f"password set for user #{self.user_id}"
