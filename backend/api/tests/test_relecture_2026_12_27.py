"""Relecture « services » du 2026-12-27 : espace personnel resté sous un ancien nom de
compte, et JWKS sans clé utilisable (refus, jamais une erreur 500)."""
import time
from types import SimpleNamespace
from unittest import mock

import jwt
from jwt import PyJWKClientError, PyJWKSetError

from api.authentication import KeycloakJWTAuthentication
from api.models import KnownUser, Share

from .test_contrat import _Contrat
from .test_file_content_view import _KEY


class EspaceOrphelinTests(_Contrat):
    def test_partage_ne_reprend_pas_les_fichiers_d_un_compte_renomme(self):
        self.assertEqual(self.upload('bob', 'secret.png', headers=self.as_('bob')).status_code, 201)
        # Compte renommé dans Keycloak : même courriel, autre preferred_username.
        renomme = jwt.encode({'preferred_username': 'robert', 'email': 'bob@example.org',
                              'azp': 'storage', 'groups': ['famille'],
                              'exp': int(time.time()) + 300}, _KEY, algorithm='RS256')
        self.assertEqual(self.client.get('/api/me/', **self.auth(renomme)).status_code, 200)
        self.assertFalse(KnownUser.objects.filter(username='bob').exists())
        r = self.client.post('/api/shares/', {'name': 'bob'}, format='json', **self.as_('mallory'))
        self.assertEqual(r.status_code, 400)
        self.assertIn('name', r.json())
        self.assertFalse(Share.objects.filter(name='bob').exists())
        self.assertIn(self.client.get('/api/files/bob/content/secret.png',
                                      **self.as_('mallory')).status_code, (403, 404))


class JwksTests(_Contrat):
    def _avec_erreur_jwks(self, exc):
        jwks = SimpleNamespace(get_signing_key_from_jwt=mock.Mock(side_effect=exc))
        with mock.patch.object(KeycloakJWTAuthentication, '_get_jwks_client', return_value=jwks):
            return self.client.get('/api/me/', **self.as_('alice'))

    def test_kid_inconnu_refuse_sans_500(self):
        r = self._avec_erreur_jwks(PyJWKClientError('Unable to find a signing key that matches: "x"'))
        self.assertIn(r.status_code, (401, 403))

    def test_jwks_sans_cle_utilisable_refuse_sans_500(self):
        r = self._avec_erreur_jwks(PyJWKSetError('The JWK Set did not contain any keys'))
        self.assertIn(r.status_code, (401, 403))

    def test_hs256_refuse(self):
        jeton = jwt.encode({'preferred_username': 'alice', 'azp': 'storage', 'groups': ['famille'],
                            'email': 'alice@example.org', 'exp': int(time.time()) + 300},
                           'x' * 32, algorithm='HS256')
        self.assertIn(self.client.get('/api/me/', **self.auth(jeton)).status_code, (401, 403))
