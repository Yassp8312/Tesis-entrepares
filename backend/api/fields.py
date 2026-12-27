"""Campos de entrada estrictos compartidos por los contratos de negocio."""

from rest_framework import serializers

from api.serializers import JSONSerializer
from core.contacts import KINDS


class TextField(serializers.CharField):
    """Cadena JSON real, no vacía; no convierte números ni booleanos."""

    def __init__(self, **kwargs):
        kwargs.setdefault("allow_blank", False)
        super().__init__(**kwargs)

    def to_internal_value(self, data):
        if type(data) is not str:
            self.fail("invalid")
        return super().to_internal_value(data)


class StrictBooleanField(serializers.BooleanField):
    def to_internal_value(self, data):
        if type(data) is not bool:
            self.fail("invalid", input=data)
        return data


class VersionField(serializers.IntegerField):
    def __init__(self, **kwargs):
        super().__init__(min_value=1, max_value=2_147_483_647, **kwargs)

    def to_internal_value(self, data):
        if type(data) is not int:
            self.fail("invalid")
        return super().to_internal_value(data)


class ContactInput(JSONSerializer):
    kind = serializers.ChoiceField(choices=KINDS)
    value = TextField(max_length=320)
    label = TextField(max_length=80, allow_null=True)


class ReasonInput(JSONSerializer):
    reason = TextField(max_length=5000)


class ReviewDecisionInput(JSONSerializer):
    decision = serializers.ChoiceField(choices=("approved", "rejected"))
    reason = TextField(max_length=5000)
    evidence_reference = TextField(max_length=5000, allow_null=True, required=False, default=None)


class VersionInput(JSONSerializer):
    expected_version = VersionField()
