"""Relecture « services » du 2026-12-20 : refus propres (400/403) au lieu d'une erreur 500
ou d'un accès croisé entre un compte de service et un compte homonyme."""
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

from api.models import Share, ShareMember, StoredFile

from .test_contrat import SERVICES, _Contrat, service_token
from .test_file_content_view import PNG


@override_settings(**SERVICES)
class PartageExactSansPartageTests(_Contrat):
    def test_compte_nomme_comme_le_partage_d_un_service_n_y_entre_pas(self):
        svc = self.auth(service_token('appli-admin'))
        self.assertEqual(self.upload('appli', 'plat.png', headers=svc).status_code, 201)
        self.assertEqual(
            self.client.get('/api/files/appli/content/plat.png', **self.as_('appli')).status_code, 403)

    def test_le_service_n_entre_pas_dans_l_espace_d_un_compte_homonyme(self):
        self.client.get('/api/me/', **self.as_('appli'))
        self.put('appli', 'perso.png', PNG, 'image/png')
        svc = self.auth(service_token('appli-admin'))
        self.assertEqual(self.client.get('/api/files/appli/content/perso.png', **svc).status_code, 403)


class CaractereNulTests(_Contrat):
    # PostgreSQL (psycopg2) lève ValueError sur un NUL : 500 en service.
    # SQLite l'accepte : on vérifie donc que la requête est refusée AVANT la base.
    def test_nul_dans_l_adresse_ou_la_requete_400(self):
        self.upload('alice', 'a.png')
        for url in ('/api/files/alice/?prefix=a%00', '/api/files/al%00ice/',
                    '/api/files/alice/content/a%00.png', '/api/shares/x%00/members/'):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url, **self.as_()).status_code, 400)

    def test_nul_dans_un_champ_texte_400(self):
        r = self.client.post('/api/shares/', {'name': 'photos', 'parent': 'a\x00'}, format='json', **self.as_())
        self.assertEqual(r.status_code, 400)


class TypeTropLongTests(_Contrat):
    def test_type_declare_trop_long_ne_depasse_pas_la_colonne(self):
        long_type = 'image/' + 'a' * 300
        r = self.client.post('/api/files/alice/', {
            'file': SimpleUploadedFile('a.png', PNG, content_type=long_type),
            'relative_path': 'a.png',
        }, format='multipart', **self.as_())
        self.assertEqual(r.status_code, 201)
        self.assertLessEqual(len(StoredFile.objects.get(namespace='alice').content_type), 255)


class CourrielDeMembreTropLongTests(_Contrat):
    def test_courriel_trop_long_400(self):
        Share.objects.create(name='photos', owner_username='alice')
        r = self.client.post('/api/shares/photos/members/', {'member_email': 'b' * 250 + '@example.org'},
                             format='json', **self.as_())
        self.assertEqual(r.status_code, 400)
        self.assertFalse(ShareMember.objects.exists())
