from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from rest_framework import status
from rest_framework.test import APITestCase
from django.urls import reverse


class UsuarioMeEndpointTests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="jefe-produccion-test",
            email="jefe-produccion-test@example.com",
            password="Safe-test-password-123!",
            first_name="Jefe",
            last_name="Prueba",
        )
        self.other_user = get_user_model().objects.create_user(
            username="otro-usuario-test",
            email="otro-usuario-test@example.com",
            password="Safe-test-password-123!",
        )
        self.group = Group.objects.get_or_create(name="Jefe de Producción")[0]
        self.user.groups.add(self.group)
        content_type = ContentType.objects.get_for_model(get_user_model())
        self.permission = Permission.objects.create(
            content_type=content_type,
            codename="test_operational_permission",
            name="Permiso operativo de prueba",
        )
        self.group.permissions.add(self.permission)
        self.url = reverse("usuario-me")

    def test_requires_authentication(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_returns_only_authenticated_users_profile_and_access(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.get(self.url, {"user_id": self.other_user.id})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["id"], self.user.id)
        self.assertEqual(response.data["username"], self.user.username)
        self.assertEqual(response.data["groups"], [{"id": self.group.id, "name": self.group.name}])
        self.assertIn(
            self.permission.codename,
            [permission["codename"] for permission in response.data["permissions"]],
        )
        self.assertNotIn("password", response.data)

    def test_user_list_remains_protected_from_operational_group(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.get(reverse("usuarios-list"))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
