"""Relecture « services » du 2026-12-13 : identité `service:` réservée, partage
auto-créé par préfixe jamais posé sur un espace personnel, envoi trop gros
refusé avant lecture du corps.

Même patron de jetons que test_file_content_view (vrais JWT RS256 signés par
une clé locale, seul le client JWKS est remplacé).
"""
from unittest import mock

from django.test import override_settings

from api.models import KnownUser, Share, StoredFile

from .test_contrat import SERVICES, _Contrat, service_token
from .test_file_content_view import PNG

REFUS = (401, 403)


@override_settings(**SERVICES)
class IdentiteServiceReserveeTests(_Contrat):
    def test_humain_nomme_service_n_herite_pas_des_partages_du_service(self):
        svc = self.auth(service_token('svc-admin'))
        self.assertEqual(self.upload('svc-bien-1', 'secret.png', headers=svc).status_code, 201)
        faux = self.as_('service:svc-admin')
        self.assertIn(self.client.get('/api/files/svc-bien-1/content/secret.png', **faux).status_code, REFUS)
        self.assertIn(self.client.get('/api/shares/svc-bien-1/members/', **faux).status_code, REFUS)
        self.assertFalse(KnownUser.objects.filter(username='service:svc-admin').exists())

    def test_compte_de_service_reel_inchange(self):
        svc = self.auth(service_token('svc-admin'))
        self.assertEqual(self.upload('svc-bien-1', 'a.png', headers=svc).status_code, 201)
        self.assertEqual(self.client.get('/api/files/svc-bien-1/content/a.png', **svc).status_code, 200)


@override_settings(**SERVICES)
class PartageAutoCreeSurEspacePersonnelTests(_Contrat):
    def test_prefixe_ne_cree_pas_de_partage_sur_un_compte_connu(self):
        self.client.get('/api/me/', **self.as_('svc-bob'))
        self.put('svc-bob', 'perso.png', PNG, 'image/png')
        svc = self.auth(service_token('svc-admin'))
        self.assertEqual(self.client.get('/api/files/svc-bob/content/perso.png', **svc).status_code, 403)
        self.assertEqual(self.client.get('/api/files/svc-bob/', **svc).status_code, 403)
        self.assertFalse(Share.objects.filter(name='svc-bob').exists())

    def test_prefixe_ne_reprend_pas_des_fichiers_sans_partage(self):
        self.put('svc-orphelin', 'perso.png', PNG, 'image/png')
        svc = self.auth(service_token('svc-admin'))
        self.assertEqual(self.client.get('/api/files/svc-orphelin/', **svc).status_code, 403)
        self.assertFalse(Share.objects.filter(name='svc-orphelin').exists())


class EnvoiTropGrosTests(_Contrat):
    @override_settings(MAX_UPLOAD_BYTES=10)
    def test_refuse_avant_lecture_du_corps(self):
        with mock.patch('django.http.multipartparser.MultiPartParser.parse',
                        side_effect=AssertionError('corps lu')) as parse:
            r = self.upload('alice', 'gros.bin', data=b'x' * (200 * 1024),
                            content_type='application/octet-stream')
        self.assertEqual(r.status_code, 400)
        self.assertEqual(list(r.json()), ['file'])
        parse.assert_not_called()
        self.assertFalse(StoredFile.objects.filter(namespace='alice').exists())

    @override_settings(MAX_UPLOAD_BYTES=10)
    def test_petit_depassement_toujours_refuse_apres_lecture(self):
        r = self.upload('alice', 'f.bin', data=b'x' * 11, content_type='application/octet-stream')
        self.assertEqual(r.status_code, 400)
        self.assertEqual(list(r.json()), ['file'])
