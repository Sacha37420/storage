import mimetypes

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from django.http import FileResponse
from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError as DRFValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from .content_safety import apply_serving_headers, serving_policy
from .discovery import build_share_forest
from .models import KnownUser, Share, ShareMember, StoredFile
from .permissions import get_owned_share, require_write, resolve_namespace, validate_new_parent
from .serializers import ShareMemberSerializer, ShareSerializer, StoredFileSerializer
from .validators import validate_namespace_slug, validate_relative_path


class MeView(APIView):
    """GET /api/me/ — identité de l'utilisateur authentifié."""

    def get(self, request):
        return Response({
            'email': request.user.email,
            'username': request.user.username,
            'groups': request.user.claims.get('groups', []),
        })


def _text(request, key: str) -> str:
    """Champ texte du corps : absent ou null ⇒ '' ; autre chose qu'une chaîne
    (nombre, liste, objet, ou corps qui n'est pas un objet) ⇒ 400, pas 500."""
    data = request.data if hasattr(request.data, 'get') else {}
    value = data.get(key)
    if value is None:
        return ''
    if not isinstance(value, str):
        raise DRFValidationError({key: ['Doit être une chaîne.']})
    if '\x00' in value:
        raise DRFValidationError({key: ['Caractère interdit.']})
    return value


def _reserved_for_caller(name: str, user) -> bool:
    """Vrai si `name` est le partage ou sous le préfixe du compte de service appelant."""
    if not getattr(user, 'is_service_account', False):
        return False
    return name == user.write_share or bool(user.write_prefix and name.startswith(user.write_prefix))


class ShareListCreateView(APIView):
    """
    GET  /api/shares/ — partages dont je suis propriétaire + dont je suis
         membre (comportement historique, conservé tel quel), PLUS `tree` :
         l'arborescence complète des partages qui me sont visibles — les
         miens/ceux dont je suis membre, et les ancêtres nécessaires pour
         naviguer jusqu'à eux (accessible=False, détails minimaux — voir
         api/discovery.py pour la décision de sécurité documentée).
    POST /api/shares/ — {name, parent?} → crée un partage dont je deviens
         propriétaire, optionnellement rattaché sous un partage que je
         possède déjà (voir api.permissions.validate_new_parent : le parent
         doit m'appartenir, self-service oblige).
    """

    def get(self, request):
        owned = Share.objects.filter(owner_username=request.user.username)
        member_of = (
            Share.objects.filter(members__member_email=request.user.email)
            .exclude(owner_username=request.user.username)
        )
        return Response({
            'owned': ShareSerializer(owned, many=True).data,
            'member_of': ShareSerializer(member_of, many=True).data,
            'tree': build_share_forest(request.user),
        })

    def post(self, request):
        name = _text(request, 'name').strip().lower()
        try:
            validate_namespace_slug(name)
        except DjangoValidationError as exc:
            raise DRFValidationError({'name': exc.messages})

        # Le nom de partage partage le même espace d'adressage que les
        # namespaces personnels (usernames) : une collision rendrait
        # <namespace>/<chemin> ambigu.
        if name == request.user.username or KnownUser.objects.filter(username=name).exists():
            raise DRFValidationError({'name': ["Ce nom est déjà utilisé comme identifiant de compte."]})
        # Fichiers personnels restés sous ce nom (compte renommé dans Keycloak : KnownUser a
        # suivi le nouveau username, pas les fichiers) : le propriétaire du partage les lirait.
        if not _reserved_for_caller(name, request.user) and StoredFile.objects.filter(
            namespace=name, share__isnull=True
        ).exists():
            raise DRFValidationError({'name': ["Ce nom est déjà utilisé comme identifiant de compte."]})

        # Les noms promis à un compte de service (son partage, son préfixe) ne
        # se prennent pas par self-service : le compte de service écrirait
        # ensuite dans le partage d'un autre, qui en lirait tout le contenu.
        if not _reserved_for_caller(name, request.user) and (
            name in settings.KEYCLOAK_SERVICE_WRITE_SHARES.values()
            or any(name.startswith(p) for p in settings.KEYCLOAK_SERVICE_WRITE_PREFIXES.values() if p)
        ):
            raise DRFValidationError({'name': ["Ce nom est réservé à une app du lab."]})

        share = Share(name=name, owner_username=request.user.username)

        parent_name = _text(request, 'parent').strip().lower()
        if parent_name:
            share.parent = validate_new_parent(share, parent_name, enforce_same_owner=True)

        try:
            share.full_clean()
            share.save()
        except DjangoValidationError as exc:
            # full_clean() valide l'unicité de `name` en base AVANT le save() —
            # une collision est donc levée ici, pas par l'IntegrityError ci-dessous
            # (qui ne couvre plus qu'une éventuelle course concurrentielle).
            raise DRFValidationError(getattr(exc, 'message_dict', {'name': exc.messages}))
        except IntegrityError:
            raise DRFValidationError({'name': ['Ce nom de partage est déjà pris.']})
        return Response(ShareSerializer(share).data, status=status.HTTP_201_CREATED)


class ShareDetailView(APIView):
    """
    DELETE /api/shares/<name>/ — propriétaire uniquement, cascade sur les
           fichiers du partage. Refuse (400) s'il reste des enfants — voir
           Share.parent (on_delete=PROTECT) : il faut les détacher ou les
           supprimer explicitement d'abord, jamais de suppression en cascade
           silencieuse d'un sous-partage qui peut appartenir à quelqu'un
           d'autre.
    PATCH  /api/shares/<name>/ — {parent} → rattache (nom d'un partage que je
           possède déjà) ou détache (null/"") ce partage dans la hiérarchie.
           Propriétaire uniquement ; voir api.permissions.validate_new_parent
           pour les contrôles (existence, anti-cycle, même-propriétaire).
    """

    def patch(self, request, name):
        share = get_owned_share(request.user, name)
        if not hasattr(request.data, 'get') or 'parent' not in request.data:
            raise DRFValidationError({'parent': ['Requis (nom de partage, ou null/"" pour détacher).']})
        parent_name = _text(request, 'parent')
        share.parent = validate_new_parent(share, parent_name.strip().lower(), enforce_same_owner=True)
        share.save(update_fields=['parent'])
        return Response(ShareSerializer(share).data)

    def delete(self, request, name):
        share = get_owned_share(request.user, name)
        if share.children.exists():
            raise DRFValidationError({
                'detail': ["Ce partage a des enfants : détachez-les ou supprimez-les d'abord."],
            })
        for stored in share.files.all():
            stored.content.delete(save=False)
        share.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ShareMembersView(APIView):
    """GET/POST /api/shares/<name>/members/ — propriétaire uniquement."""

    def get(self, request, name):
        share = get_owned_share(request.user, name)
        return Response(ShareMemberSerializer(share.members.all(), many=True).data)

    def post(self, request, name):
        share = get_owned_share(request.user, name)
        email = _text(request, 'member_email').strip().lower()
        if not email:
            raise DRFValidationError({'member_email': ['Requis.']})
        if len(email) > ShareMember._meta.get_field('member_email').max_length:
            # Colonne de 254 caractères : PostgreSQL refuserait l'écriture (500).
            raise DRFValidationError({'member_email': ['Trop long.']})
        role = request.data.get('role', 'read')
        if role not in ('read', 'write'):
            raise DRFValidationError({'role': ["Doit être 'read' ou 'write'."]})
        member, created = ShareMember.objects.get_or_create(
            share=share, member_email=email, defaults={'role': role},
        )
        if not created and member.role != role:
            member.role = role
            member.save(update_fields=['role'])
        return Response(ShareMemberSerializer(member).data, status=status.HTTP_201_CREATED)


class ShareMemberDetailView(APIView):
    """DELETE /api/shares/<name>/members/<email>/ — propriétaire uniquement."""

    def delete(self, request, name, email):
        share = get_owned_share(request.user, name)
        # Stocké en minuscules à l'ajout (POST) : même normalisation ici.
        deleted, _ = ShareMember.objects.filter(share=share, member_email=email.strip().lower()).delete()
        if not deleted:
            raise NotFound(f"'{email}' n'est pas membre de '{name}'.")
        return Response(status=status.HTTP_204_NO_CONTENT)


# Marge pour l'enveloppe multipart (limites, en-têtes de partie, relative_path).
_MULTIPART_OVERHEAD = 64 * 1024


class FileListUploadView(APIView):
    """
    GET  /api/files/<namespace>/ — liste (option ?prefix=).
    POST /api/files/<namespace>/ — upload multipart (file, relative_path).
    """

    def get(self, request, namespace):
        resolve_namespace(namespace, request.user)  # 404/403 si accès refusé
        qs = StoredFile.objects.filter(namespace=namespace)
        prefix = request.query_params.get('prefix', '')
        if prefix:
            qs = qs.filter(relative_path__startswith=prefix)
        return Response(StoredFileSerializer(qs, many=True).data)

    def post(self, request, namespace):
        access = resolve_namespace(namespace, request.user)
        require_write(access)

        # Refus AVANT de lire le corps : sinon Django écrit tout l'envoi dans
        # un fichier temporaire, quelle que soit sa taille, avant le contrôle
        # de upload.size ci-dessous. La marge couvre l'enveloppe multipart.
        try:
            length = int(request.META.get('CONTENT_LENGTH') or 0)
        except ValueError:
            length = 0
        if length > settings.MAX_UPLOAD_BYTES + _MULTIPART_OVERHEAD:
            raise DRFValidationError(
                {'file': [f'Fichier trop volumineux (max {settings.MAX_UPLOAD_BYTES} octets).']}
            )

        upload = request.FILES.get('file')
        relative_path = _text(request, 'relative_path').strip()
        if not upload:
            raise DRFValidationError({'file': ['Requis.']})
        try:
            validate_relative_path(relative_path)
        except DjangoValidationError as exc:
            raise DRFValidationError({'relative_path': exc.messages})

        if upload.size > settings.MAX_UPLOAD_BYTES:
            raise DRFValidationError(
                {'file': [f'Fichier trop volumineux (max {settings.MAX_UPLOAD_BYTES} octets).']}
            )

        content_type = upload.content_type or mimetypes.guess_type(relative_path)[0] or ''
        if len(content_type) > StoredFile._meta.get_field('content_type').max_length:
            # Illisible pour content_safety de toute façon ; PostgreSQL refuserait (500).
            content_type = mimetypes.guess_type(relative_path)[0] or ''

        existing = StoredFile.objects.filter(namespace=namespace, relative_path=relative_path).first()
        if existing:
            existing.content.delete(save=False)  # purge l'ancien blob, jamais réutilisé
            existing.content = upload
            existing.size = upload.size
            existing.content_type = content_type
            existing.uploaded_by_email = request.user.email
            existing.share = access.share
            existing.save()
            stored = existing
        else:
            stored = StoredFile.objects.create(
                namespace=namespace,
                share=access.share,
                relative_path=relative_path,
                content=upload,
                size=upload.size,
                content_type=content_type,
                uploaded_by_email=request.user.email,
            )
        return Response(StoredFileSerializer(stored).data, status=status.HTTP_201_CREATED)


class FileContentView(APIView):
    """GET/DELETE /api/files/<namespace>/content/<path:relative_path>."""

    def get(self, request, namespace, relative_path):
        resolve_namespace(namespace, request.user)
        stored = _get_stored_file(namespace, relative_path)
        # Le type déclaré par le déposant ne décide de rien : type émis,
        # inline/attachment, nosniff et CSP viennent tous de
        # api.content_safety (listes blanches) — voir sa docstring avant de
        # toucher à ces en-têtes, un contenu actif servi ici s'exécute sur
        # l'origine commune à toutes les apps du lab.
        policy = serving_policy(stored.content_type)
        response = FileResponse(stored.content.open('rb'), content_type=policy.content_type)
        apply_serving_headers(response, stored.content_type, stored.relative_path.rsplit('/', 1)[-1])
        return response

    def delete(self, request, namespace, relative_path):
        access = resolve_namespace(namespace, request.user)
        require_write(access)
        stored = _get_stored_file(namespace, relative_path)
        stored.content.delete(save=False)
        stored.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def _get_stored_file(namespace: str, relative_path: str) -> StoredFile:
    try:
        return StoredFile.objects.get(namespace=namespace, relative_path=relative_path)
    except StoredFile.DoesNotExist:
        raise NotFound(f"Fichier '{relative_path}' introuvable dans '{namespace}'.")
