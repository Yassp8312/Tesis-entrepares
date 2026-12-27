"""API012–019: perfil propio, catálogos y bolsa autorizada."""

from rest_framework import serializers
from rest_framework.permissions import AllowAny

from api.cases import CaseView, ListCreateView, PageView
from api.fields import ContactInput, StrictBooleanField, TextField
from api.serializers import JSONSerializer, PageQuerySerializer, QueryBooleanField
from application import profiles

INSTITUTION_KINDS = ("university", "research_center", "productive", "other")


class CatalogQuery(PageQuerySerializer):
    q = TextField(max_length=200, required=False)


class InstitutionInput(JSONSerializer):
    name = TextField(max_length=200)
    kind = serializers.ChoiceField(choices=INSTITUTION_KINDS)


class DisciplineInput(JSONSerializer):
    name = TextField(max_length=200)


class CatalogView(ListCreateView):
    """La consulta es pública; el alta declarada exige sesión."""

    query_serializer_class = CatalogQuery

    def get_permissions(self):
        return [AllowAny()] if self.request.method == "GET" else super().get_permissions()


class InstitutionsView(CatalogView):
    input_serializer_class = InstitutionInput

    def get(self, request):
        return self.run(profiles.institutions, **self.validated_query)

    def post(self, request):
        return self.run(profiles.add_institution, **self.validated_input)


class DisciplinesView(CatalogView):
    input_serializer_class = DisciplineInput

    def get(self, request):
        return self.run(profiles.disciplines, **self.validated_query)

    def post(self, request):
        return self.run(profiles.add_discipline, **self.validated_input)


class EducationInput(JSONSerializer):
    discipline_id = serializers.UUIDField()
    institution_id = serializers.UUIDField()
    condition = serializers.ChoiceField(choices=("student", "graduate"))


class ProfileContactInput(ContactInput):
    is_visible = StrictBooleanField()


class MeritInput(JSONSerializer):
    title = TextField(max_length=200)
    description = TextField(max_length=5000, allow_null=True)
    awarded_on = serializers.DateField(allow_null=True, input_formats=["iso-8601"])


class ProfileInput(JSONSerializer):
    full_name = TextField(max_length=200)
    bio = TextField(max_length=5000, allow_null=True)
    experience_summary = TextField(max_length=5000, allow_null=True)
    experience_years = serializers.RegexField(
        r"^(0|[1-9][0-9]{0,3})\.[0-9]$", max_length=6, allow_null=True
    )
    interests = TextField(max_length=5000, allow_null=True)
    expected_updated_at = serializers.DateTimeField(allow_null=True)
    educations = EducationInput(many=True, min_length=1, max_length=50)
    contacts = ProfileContactInput(many=True, min_length=1, max_length=50)
    merits = MeritInput(many=True, max_length=100)


class OwnProfileView(CaseView):
    input_serializer_class = ProfileInput

    def get(self, request):
        return self.run(profiles.own_profile)

    def put(self, request):
        return self.run(profiles.save_own_profile, **self.validated_input)


class DirectoryQuery(CatalogQuery):
    discipline_id = serializers.UUIDField(required=False)
    institution_id = serializers.UUIDField(required=False)
    condition = serializers.ChoiceField(choices=("student", "graduate"), required=False)
    researcher = QueryBooleanField(required=False)


class DirectoryView(PageView):
    query_serializer_class = DirectoryQuery

    def get(self, request):
        return self.run(
            profiles.search_directory,
            organization_id=self.organization_header(),
            **self.validated_query,
        )


class DirectoryProfileView(CaseView):
    # El detalle contiene contactos: se limita para impedir su recolección masiva.
    read_rate_flow = "directory_detail"

    def get(self, request, profile_id):
        return self.run(
            profiles.directory_profile,
            profile_id=profile_id,
            organization_id=self.organization_header(),
        )
