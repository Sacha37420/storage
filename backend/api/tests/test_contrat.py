"""Tests de contrat de l'API existante (lot 3 de la feuille de route).

Ces tests figent ce dont dépendent les apps consommatrices (README § 1 et
§ 3, « Les apps qui consomment l'API ») : formes des objets, codes HTTP,
remplacement au POST, `?prefix=`, partages, membres, hiérarchie, comptes de
service par partage et par préfixe. Un test qui rougit ici signale un
changement d'interface : prévenir les apps avant de toucher au test.

Même patron de jetons que test_file_content_view : vrais JWT RS256, seul le
client JWKS est remplacé.
"""
import os
from io import StringIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings

from api.models import KnownUser, Share, ShareMember, StoredFile

from .test_file_content_view import PNG, _Base, make_token

FICHIER = {'namespace', 'relative_path', 'size', 'content_type', 'uploaded_by_email',
           'created_at', 'updated_at'}
PARTAGE = {'name', 'owner_username', 'required_groups', 'parent', 'created_at'}
MEMBRE = {'member_email', 'role', 'added_at'}

# Comptes de service des tests : un par préfixe (patron conciergerie, tdfc,
# arbre-genealogique, atelier-3d, pro-domicile), un par partage exact
# (patron restauration).
SERVICES = dict(
    KEYCLOAK_SERVICE_WRITE_PREFIXES={'svc-admin': 'svc-'},
    KEYCLOAK_SERVICE_WRITE_SHARES={'appli-admin': 'appli'},
    KEYCLOAK_TRUSTED_CLIENTS={'storage', 'autre-app', 'svc-admin', 'appli-admin'},
)


def service_token(client_id):
    # Jeton client_credentials : ni courriel, ni groupes.
    return make_token(f'service-account-{client_id}', azp=client_id, groups=(), email=False)


class _Contrat(_Base):
    def auth(self, token):
        return {'HTTP_AUTHORIZATION': f'Bearer {token}'}

    def as_(self, username='alice', **kw):
        return self.auth(make_token(username, **kw))

    def upload(self, namespace, path, data=PNG, content_type='image/png', headers=None):
        return self.client.post(f'/api/files/{namespace}/', {
            'file': SimpleUploadedFile(path.rsplit('/', 1)[-1], data, content_type=content_type),
            'relative_path': path,
        }, format='multipart', **(headers or self.as_()))


# ── GET /api/me/ ──────────────────────────────────────────────────────────────

class MeContractTests(_Contrat):
    def test_forme(self):
        r = self.client.get('/api/me/', **self.as_('alice', groups=('famille', 'amis')))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {'email': 'alice@example.org', 'username': 'alice',
                                    'groups': ['famille', 'amis']})

    def test_enregistre_le_compte_connu(self):
        self.client.get('/api/me/', **self.as_('alice'))
        self.assertTrue(KnownUser.objects.filter(username='alice', email='alice@example.org').exists())


# ── Fichiers : liste et dépôt ─────────────────────────────────────────────────

class FileListUploadContractTests(_Contrat):
    def test_depot_201_et_forme(self):
        r = self.upload('alice', 'docs/a.png')
        self.assertEqual(r.status_code, 201)
        body = r.json()
        self.assertEqual(set(body), FICHIER)
        self.assertEqual(body['namespace'], 'alice')
        self.assertEqual(body['relative_path'], 'docs/a.png')
        self.assertEqual(body['size'], len(PNG))
        self.assertEqual(body['content_type'], 'image/png')
        self.assertEqual(body['uploaded_by_email'], 'alice@example.org')

    def test_depot_au_meme_chemin_remplace(self):
        self.upload('alice', 'a.txt', b'v1', 'text/plain')
        ancien_blob = StoredFile.objects.get(namespace='alice', relative_path='a.txt').content.name
        r = self.upload('alice', 'a.txt', b'version 2', 'text/plain')
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()['size'], len(b'version 2'))
        self.assertEqual(StoredFile.objects.filter(namespace='alice', relative_path='a.txt').count(), 1)
        stored = StoredFile.objects.get(namespace='alice', relative_path='a.txt')
        self.assertNotEqual(stored.content.name, ancien_blob)
        lu = self.client.get('/api/files/alice/content/a.txt', **self.as_())
        self.assertEqual(self.body(lu), b'version 2')

    def test_type_devine_du_nom_si_absent(self):
        r = self.client.post('/api/files/alice/', {
            'file': SimpleUploadedFile('x', b'%PDF-1.4', content_type=''),
            'relative_path': 'facture.pdf',
        }, format='multipart', **self.as_())
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()['content_type'], 'application/pdf')

    def test_depot_sans_fichier_400(self):
        r = self.client.post('/api/files/alice/', {'relative_path': 'a.png'},
                             format='multipart', **self.as_())
        self.assertEqual(r.status_code, 400)
        self.assertIn('file', r.json())

    def test_depot_chemin_invalide_400(self):
        for chemin in ('', '/a.png', 'a/', 'a//b', '../a', 'a/./b'):
            with self.subTest(chemin=chemin):
                r = self.client.post('/api/files/alice/', {
                    'file': SimpleUploadedFile('a.png', PNG, content_type='image/png'),
                    'relative_path': chemin,
                }, format='multipart', **self.as_())
                self.assertEqual(r.status_code, 400)
                self.assertIn('relative_path', r.json())
        self.assertFalse(StoredFile.objects.exists())

    @override_settings(MAX_UPLOAD_BYTES=10)
    def test_depot_trop_volumineux_400(self):
        r = self.upload('alice', 'gros.bin', b'x' * 11, 'application/octet-stream')
        self.assertEqual(r.status_code, 400)
        self.assertIn('file', r.json())
        self.assertEqual(self.upload('alice', 'ok.bin', b'x' * 10, 'application/octet-stream').status_code, 201)

    def test_liste_forme_et_prefixe(self):
        for chemin in ('docs/a.png', 'docs/b.png', 'photos/c.png'):
            self.upload('alice', chemin)
        r = self.client.get('/api/files/alice/', **self.as_())
        self.assertEqual(r.status_code, 200)
        self.assertEqual([f['relative_path'] for f in r.json()], ['docs/a.png', 'docs/b.png', 'photos/c.png'])
        self.assertTrue(all(set(f) == FICHIER for f in r.json()))
        r = self.client.get('/api/files/alice/?prefix=docs/', **self.as_())
        self.assertEqual([f['relative_path'] for f in r.json()], ['docs/a.png', 'docs/b.png'])

    def test_liste_vide(self):
        r = self.client.get('/api/files/alice/', **self.as_())
        self.assertEqual((r.status_code, r.json()), (200, []))

    def test_espace_inconnu_404(self):
        self.assertEqual(self.client.get('/api/files/inconnu/', **self.as_()).status_code, 404)
        self.assertEqual(self.upload('inconnu', 'a.png').status_code, 404)

    def test_partage_lecture_seule_refuse_le_depot(self):
        share = Share.objects.create(name='photos', owner_username='bob')
        ShareMember.objects.create(share=share, member_email='alice@example.org', role='read')
        self.assertEqual(self.client.get('/api/files/photos/', **self.as_()).status_code, 200)
        self.assertEqual(self.upload('photos', 'a.png').status_code, 403)

    def test_depot_dans_un_partage_rattache_le_fichier(self):
        share = Share.objects.create(name='photos', owner_username='bob')
        ShareMember.objects.create(share=share, member_email='alice@example.org', role='write')
        self.assertEqual(self.upload('photos', 'a.png').status_code, 201)
        self.assertEqual(StoredFile.objects.get(namespace='photos').share, share)

    def test_suppression_204_puis_404(self):
        self.upload('alice', 'a.png')
        url = '/api/files/alice/content/a.png'
        self.assertEqual(self.client.delete(url, **self.as_()).status_code, 204)
        self.assertEqual(self.client.delete(url, **self.as_()).status_code, 404)
        self.assertEqual(self.client.get(url, **self.as_()).status_code, 404)


# ── Partages ──────────────────────────────────────────────────────────────────

class ShareContractTests(_Contrat):
    def test_creation_201_et_forme(self):
        r = self.client.post('/api/shares/', {'name': 'Vacances'}, format='json', **self.as_())
        self.assertEqual(r.status_code, 201)
        body = r.json()
        self.assertEqual(set(body), PARTAGE)
        self.assertEqual(body['name'], 'vacances')  # mis en minuscules
        self.assertEqual(body['owner_username'], 'alice')
        self.assertEqual(body['required_groups'], '')
        self.assertIsNone(body['parent'])

    def test_nom_deja_pris_400(self):
        # Le README annonçait un 500 constaté par une app : c'est bien un 400.
        Share.objects.create(name='vacances', owner_username='bob')
        r = self.client.post('/api/shares/', {'name': 'vacances'}, format='json', **self.as_())
        self.assertEqual(r.status_code, 400)
        self.assertIn('name', r.json())
        self.assertEqual(Share.objects.get(name='vacances').owner_username, 'bob')

    def test_champ_non_textuel_400(self):
        # Un nombre, une liste ou un corps qui n'est pas un objet : refus 400,
        # jamais une erreur 500 (`.strip()` sur autre chose qu'une chaîne).
        for corps in ({'name': 123}, {'name': ['a']}, {'name': 'ok', 'parent': 5}, ['ok']):
            with self.subTest(corps=corps):
                r = self.client.post('/api/shares/', corps, format='json', **self.as_())
                self.assertEqual(r.status_code, 400)
        self.assertFalse(Share.objects.filter(name='ok').exists())
        Share.objects.create(name='vacances', owner_username='alice')
        r = self.client.post('/api/shares/vacances/members/', {'member_email': 42},
                             format='json', **self.as_())
        self.assertEqual(r.status_code, 400)
        r = self.client.patch('/api/shares/vacances/', {'parent': ['x']}, format='json', **self.as_())
        self.assertEqual(r.status_code, 400)
        r = self.client.patch('/api/shares/vacances/', ['parent'], format='json', **self.as_())
        self.assertEqual(r.status_code, 400)

    def test_nom_invalide_400(self):
        for nom in ('', '-abc', 'abc-', 'a_b', 'a b', 'x' * 65):
            with self.subTest(nom=nom):
                r = self.client.post('/api/shares/', {'name': nom}, format='json', **self.as_())
                self.assertEqual(r.status_code, 400)

    def test_longueur_du_nom_1_a_64(self):
        # Le message d'erreur dit « 2 à 64 », mais un seul caractère passe : c'est le comportement figé.
        for nom in ('z', 'x' * 64):
            with self.subTest(nom=nom):
                r = self.client.post('/api/shares/', {'name': nom}, format='json', **self.as_())
                self.assertEqual(r.status_code, 201)

    def test_nom_d_un_compte_connu_400(self):
        KnownUser.objects.create(email='bob@example.org', username='bob')
        for nom in ('bob', 'alice'):
            with self.subTest(nom=nom):
                r = self.client.post('/api/shares/', {'name': nom}, format='json', **self.as_())
                self.assertEqual(r.status_code, 400)
        self.assertFalse(Share.objects.exists())

    def test_creation_sous_un_parent(self):
        Share.objects.create(name='famille', owner_username='alice')
        Share.objects.create(name='autrui', owner_username='bob')
        r = self.client.post('/api/shares/', {'name': 'noel', 'parent': 'famille'}, format='json', **self.as_())
        self.assertEqual((r.status_code, r.json()['parent']), (201, 'famille'))
        for parent in ('autrui', 'absent'):
            with self.subTest(parent=parent):
                r = self.client.post('/api/shares/', {'name': f'x-{parent}', 'parent': parent},
                                     format='json', **self.as_())
                self.assertEqual(r.status_code, 400)
                self.assertIn('parent', r.json())

    def test_liste_owned_member_of_tree(self):
        Share.objects.create(name='a-moi', owner_username='alice')
        autre = Share.objects.create(name='chez-bob', owner_username='bob')
        Share.objects.create(name='invisible', owner_username='bob')
        ShareMember.objects.create(share=autre, member_email='alice@example.org', role='write')
        r = self.client.get('/api/shares/', **self.as_())
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(set(body), {'owned', 'member_of', 'tree'})
        self.assertEqual([s['name'] for s in body['owned']], ['a-moi'])
        self.assertEqual([s['name'] for s in body['member_of']], ['chez-bob'])
        self.assertTrue(all(set(s) == PARTAGE for s in body['owned'] + body['member_of']))
        noeuds = {n['name']: n for n in body['tree']}
        self.assertEqual(set(noeuds), {'a-moi', 'chez-bob'})
        self.assertEqual((noeuds['a-moi']['access'], noeuds['a-moi']['can_write']), ('owner', True))
        self.assertEqual((noeuds['chez-bob']['access'], noeuds['chez-bob']['can_write']), ('member', True))

    def test_suppression_efface_les_fichiers(self):
        share = Share.objects.create(name='photos', owner_username='alice')
        stored = self.put('photos', 'a.png', PNG, 'image/png', share=share)
        blob = stored.content.path
        r = self.client.delete('/api/shares/photos/', **self.as_())
        self.assertEqual(r.status_code, 204)
        self.assertFalse(Share.objects.filter(name='photos').exists())
        self.assertFalse(StoredFile.objects.filter(namespace='photos').exists())
        self.assertFalse(os.path.exists(blob))

    def test_suppression_refusee_avec_enfants_400(self):
        parent = Share.objects.create(name='famille', owner_username='alice')
        Share.objects.create(name='noel', owner_username='alice', parent=parent)
        self.assertEqual(self.client.delete('/api/shares/famille/', **self.as_()).status_code, 400)
        self.assertTrue(Share.objects.filter(name='famille').exists())

    def test_reserve_au_proprietaire_403_et_inconnu_404(self):
        share = Share.objects.create(name='photos', owner_username='bob')
        ShareMember.objects.create(share=share, member_email='alice@example.org', role='write')
        for methode, url, data in (
            ('delete', '/api/shares/photos/', None),
            ('patch', '/api/shares/photos/', {'parent': None}),
            ('get', '/api/shares/photos/members/', None),
            ('post', '/api/shares/photos/members/', {'member_email': 'c@example.org'}),
            ('delete', '/api/shares/photos/members/alice@example.org/', None),
        ):
            with self.subTest(methode=methode, url=url):
                appel = getattr(self.client, methode)
                kw = {'format': 'json'} if data is not None else {}
                self.assertEqual(appel(url, data, **kw, **self.as_()).status_code, 403)
                self.assertEqual(appel(url.replace('photos', 'absent'), data, **kw, **self.as_()).status_code, 404)
        self.assertTrue(Share.objects.filter(name='photos').exists())


class ShareMembersContractTests(_Contrat):
    def setUp(self):
        super().setUp()
        self.share = Share.objects.create(name='photos', owner_username='alice')
        self.url = '/api/shares/photos/members/'

    def test_ajout_201_lecture_par_defaut_et_forme(self):
        r = self.client.post(self.url, {'member_email': ' Bob@Example.org '}, format='json', **self.as_())
        self.assertEqual(r.status_code, 201)
        self.assertEqual(set(r.json()), MEMBRE)
        self.assertEqual((r.json()['member_email'], r.json()['role']), ('bob@example.org', 'read'))

    def test_ajout_d_un_membre_existant_met_a_jour_le_role_201(self):
        self.client.post(self.url, {'member_email': 'bob@example.org'}, format='json', **self.as_())
        r = self.client.post(self.url, {'member_email': 'bob@example.org', 'role': 'write'},
                             format='json', **self.as_())
        self.assertEqual((r.status_code, r.json()['role']), (201, 'write'))
        self.assertEqual(ShareMember.objects.filter(share=self.share).count(), 1)

    def test_ajout_invalide_400(self):
        self.assertEqual(self.client.post(self.url, {}, format='json', **self.as_()).status_code, 400)
        r = self.client.post(self.url, {'member_email': 'bob@example.org', 'role': 'admin'},
                             format='json', **self.as_())
        self.assertEqual(r.status_code, 400)
        self.assertFalse(ShareMember.objects.exists())

    def test_liste(self):
        ShareMember.objects.create(share=self.share, member_email='zoe@example.org', role='write')
        ShareMember.objects.create(share=self.share, member_email='bob@example.org')
        r = self.client.get(self.url, **self.as_())
        self.assertEqual(r.status_code, 200)
        self.assertEqual([(m['member_email'], m['role']) for m in r.json()],
                         [('bob@example.org', 'read'), ('zoe@example.org', 'write')])

    def test_retrait_204_puis_404(self):
        ShareMember.objects.create(share=self.share, member_email='bob@example.org')
        url = self.url + 'bob@example.org/'
        self.assertEqual(self.client.delete(url, **self.as_()).status_code, 204)
        self.assertEqual(self.client.delete(url, **self.as_()).status_code, 404)

    def test_retrait_insensible_a_la_casse(self):
        # L'ajout met l'adresse en minuscules : le retrait doit la retrouver
        # quelle que soit la casse de l'URL.
        self.client.post(self.url, {'member_email': 'Bob@Example.org'}, format='json', **self.as_())
        r = self.client.delete(self.url + 'Bob@Example.org/', **self.as_())
        self.assertEqual(r.status_code, 204)
        self.assertFalse(ShareMember.objects.filter(share=self.share).exists())

    def test_le_membre_retire_perd_l_acces(self):
        ShareMember.objects.create(share=self.share, member_email='bob@example.org')
        self.put('photos', 'a.png', PNG, 'image/png', share=self.share)
        lire = lambda: self.client.get('/api/files/photos/', **self.as_('bob')).status_code  # noqa: E731
        self.assertEqual(lire(), 200)
        self.client.delete(self.url + 'bob@example.org/', **self.as_())
        self.assertEqual(lire(), 403)


# ── Hiérarchie : organisation pure, et son « override » d'administration ──────

class HierarchyContractTests(_Contrat):
    def setUp(self):
        super().setUp()
        self.famille = Share.objects.create(name='famille', owner_username='alice')
        self.noel = Share.objects.create(name='noel', owner_username='alice')

    def patch(self, name, parent, **kw):
        return self.client.patch(f'/api/shares/{name}/', {'parent': parent}, format='json',
                                 **(kw or self.as_()))

    def test_rattacher_et_detacher(self):
        r = self.patch('noel', 'famille')
        self.assertEqual((r.status_code, r.json()['parent']), (200, 'famille'))
        self.assertEqual(set(r.json()), PARTAGE)
        for detache in (None, ''):
            with self.subTest(detache=detache):
                self.patch('noel', 'famille')
                r = self.patch('noel', detache)
                self.assertEqual((r.status_code, r.json()['parent']), (200, None))

    def test_parent_requis_400(self):
        r = self.client.patch('/api/shares/noel/', {}, format='json', **self.as_())
        self.assertEqual(r.status_code, 400)

    def test_refus_400(self):
        Share.objects.create(name='autrui', owner_username='bob')
        self.patch('noel', 'famille')
        for name, parent in (('noel', 'noel'), ('famille', 'noel'), ('noel', 'autrui'), ('noel', 'absent')):
            with self.subTest(name=name, parent=parent):
                r = self.patch(name, parent)
                self.assertEqual(r.status_code, 400)
                self.assertIn('parent', r.json())

    def test_aucun_heritage_de_droits(self):
        # Membre du parent : n'a rien sur l'enfant. Membre de l'enfant : voit
        # le parent dans `tree` (accessible: false) sans pouvoir l'ouvrir.
        self.patch('noel', 'famille')
        ShareMember.objects.create(share=self.famille, member_email='bob@example.org', role='write')
        self.assertEqual(self.client.get('/api/files/noel/', **self.as_('bob')).status_code, 403)

        ShareMember.objects.filter(share=self.famille).delete()
        Share.objects.create(name='voisin', owner_username='alice', parent=self.famille)
        ShareMember.objects.create(share=self.noel, member_email='bob@example.org')
        self.assertEqual(self.client.get('/api/files/famille/', **self.as_('bob')).status_code, 403)
        tree = self.client.get('/api/shares/', **self.as_('bob')).json()['tree']
        self.assertEqual(len(tree), 1)
        racine = tree[0]
        self.assertEqual(set(racine), {'name', 'owner_username', 'accessible', 'children'})
        self.assertEqual((racine['name'], racine['accessible']), ('famille', False))
        self.assertEqual([c['name'] for c in racine['children']], ['noel'])  # pas « voisin »
        self.assertEqual((racine['children'][0]['access'], racine['children'][0]['can_write']), ('member', False))

    def test_override_set_share_parent_deroge_au_proprietaire(self):
        Share.objects.create(name='autrui', owner_username='bob')
        call_command('set_share_parent', 'noel', '--parent', 'autrui', stdout=StringIO())
        self.assertEqual(Share.objects.get(name='noel').parent_id, 'autrui')
        # … mais garde l'anti-cycle et l'existence du parent.
        with self.assertRaises(CommandError):
            call_command('set_share_parent', 'autrui', '--parent', 'noel', stdout=StringIO())
        with self.assertRaises(CommandError):
            call_command('set_share_parent', 'noel', '--parent', 'absent', stdout=StringIO())
        call_command('set_share_parent', 'noel', '--detach', stdout=StringIO())
        self.assertIsNone(Share.objects.get(name='noel').parent_id)


# ── Comptes de service ────────────────────────────────────────────────────────

@override_settings(**SERVICES)
class ServicePrefixContractTests(_Contrat):
    """KEYCLOAK_SERVICE_WRITE_PREFIXES (conciergerie, tdfc, arbre, atelier, pro-domicile)."""

    def setUp(self):
        super().setUp()
        self.svc = self.auth(service_token('svc-admin'))

    def test_depot_cree_le_partage_au_premier_usage(self):
        r = self.upload('svc-bien-1', 'facture.pdf', b'%PDF-1.4', 'application/pdf', headers=self.svc)
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()['uploaded_by_email'], 'svc-admin@service.local')
        share = Share.objects.get(name='svc-bien-1')
        self.assertEqual(share.owner_username, 'service:svc-admin')
        self.assertEqual(StoredFile.objects.get(namespace='svc-bien-1').share, share)

    def test_simple_lecture_de_liste_cree_aussi_le_partage(self):
        # Piège documenté (sso-lab#32) : ne pas sonder un nom qui ne doit pas exister.
        r = self.client.get('/api/files/svc-sonde/', **self.svc)
        self.assertEqual((r.status_code, r.json()), (200, []))
        self.assertTrue(Share.objects.filter(name='svc-sonde', owner_username='service:svc-admin').exists())

    def test_lecture_et_suppression(self):
        self.upload('svc-bien-1', 'a.png', headers=self.svc)
        url = '/api/files/svc-bien-1/content/a.png'
        self.assertEqual(self.client.get(url, **self.svc).status_code, 200)
        self.assertEqual(self.client.delete(url, **self.svc).status_code, 204)

    def test_hors_prefixe_403(self):
        Share.objects.create(name='photos', owner_username='alice')
        for espace in ('photos', 'alice', 'svc', 'autre-svc-1', 'inconnu'):
            with self.subTest(espace=espace):
                self.assertEqual(self.upload(espace, 'a.png', headers=self.svc).status_code, 403)
        self.assertFalse(Share.objects.filter(name__in=('svc', 'autre-svc-1', 'inconnu')).exists())

    def test_partage_existant_sous_le_prefixe_est_accessible(self):
        # Créé par un humain avant le compte de service : le préfixe y donne accès.
        Share.objects.create(name='svc-ancien', owner_username='alice')
        self.assertEqual(self.upload('svc-ancien', 'a.png', headers=self.svc).status_code, 201)
        self.assertEqual(Share.objects.get(name='svc-ancien').owner_username, 'alice')

    def test_conteneur_puis_partages_rattaches_et_membres(self):
        # Patron ensure_container() + ensure_share() + add_member() des apps.
        r = self.client.post('/api/shares/', {'name': 'svc'}, format='json', **self.svc)
        self.assertEqual((r.status_code, r.json()['owner_username']), (201, 'service:svc-admin'))
        r = self.client.post('/api/shares/', {'name': 'svc-bien-2', 'parent': 'svc'}, format='json', **self.svc)
        self.assertEqual((r.status_code, r.json()['parent']), (201, 'svc'))
        # Un partage auto-créé se rattache ensuite par PATCH.
        self.upload('svc-bien-3', 'a.png', headers=self.svc)
        r = self.client.patch('/api/shares/svc-bien-3/', {'parent': 'svc'}, format='json', **self.svc)
        self.assertEqual((r.status_code, r.json()['parent']), (200, 'svc'))
        owned = self.client.get('/api/shares/', **self.svc).json()['owned']
        self.assertEqual({s['name']: s['parent'] for s in owned},
                         {'svc': None, 'svc-bien-2': 'svc', 'svc-bien-3': 'svc'})

        url = '/api/shares/svc-bien-2/members/'
        r = self.client.post(url, {'member_email': 'bob@example.org', 'role': 'read'}, format='json', **self.svc)
        self.assertEqual(r.status_code, 201)
        self.assertEqual(self.client.get(url, **self.svc).status_code, 200)
        # Le membre lit directement, sans écrire.
        self.upload('svc-bien-2', 'f.png', headers=self.svc)
        self.assertEqual(self.client.get('/api/files/svc-bien-2/content/f.png', **self.as_('bob')).status_code, 200)
        self.assertEqual(self.upload('svc-bien-2', 'g.png', headers=self.as_('bob')).status_code, 403)
        self.assertEqual(self.client.delete(url + 'bob@example.org/', **self.svc).status_code, 204)

    def test_suppression_d_un_partage_du_service(self):
        self.upload('svc-bien-1', 'a.png', headers=self.svc)
        self.assertEqual(self.client.delete('/api/shares/svc-bien-1/', **self.svc).status_code, 204)
        self.assertFalse(StoredFile.objects.filter(namespace='svc-bien-1').exists())

    def test_pas_de_gestion_des_partages_d_autrui(self):
        Share.objects.create(name='svc-humain', owner_username='alice')
        self.assertEqual(self.client.get('/api/shares/svc-humain/members/', **self.svc).status_code, 403)
        self.assertEqual(self.client.delete('/api/shares/svc-humain/', **self.svc).status_code, 403)

    def test_prefixe_vaut_liste_de_confiance(self):
        # settings.py ajoute d'office les clients à préfixe à la liste de confiance ;
        # ici, retiré de la liste : refusé.
        with self.settings(KEYCLOAK_TRUSTED_CLIENTS={'storage'}):
            self.assertIn(self.upload('svc-bien-1', 'a.png', headers=self.svc).status_code, (401, 403))


@override_settings(**SERVICES)
class ServiceShareContractTests(_Contrat):
    """KEYCLOAK_SERVICE_WRITE_SHARES (restauration, conteneur pro-domicile)."""

    def setUp(self):
        super().setUp()
        self.svc = self.auth(service_token('appli-admin'))

    def test_partage_exact_non_cree_automatiquement(self):
        r = self.upload('appli', 'plat.png', headers=self.svc)
        # Le partage n'existe pas : le fichier est déposé sans partage rattaché.
        # Les apps créent le partage d'abord (create_group_share ou POST /api/shares/).
        self.assertEqual(r.status_code, 201)
        self.assertFalse(Share.objects.filter(name='appli').exists())

    def test_partage_exact_lecture_ecriture(self):
        share = Share.objects.create(name='appli', owner_username='alice', required_groups='famille')
        self.assertEqual(self.upload('appli', 'plat.png', headers=self.svc).status_code, 201)
        self.assertEqual(StoredFile.objects.get(namespace='appli').share, share)
        url = '/api/files/appli/content/plat.png'
        self.assertEqual(self.client.get(url, **self.svc).status_code, 200)
        self.assertEqual(self.client.delete(url, **self.svc).status_code, 204)

    def test_autres_espaces_403(self):
        Share.objects.create(name='appli', owner_username='alice')
        for espace in ('appli-2', 'alice', 'photos'):
            with self.subTest(espace=espace):
                self.assertEqual(self.upload(espace, 'a.png', headers=self.svc).status_code, 403)
