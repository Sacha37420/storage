from django.http import JsonResponse


def refuse_nul(get_response):
    """Refuse (400) un caractère NUL dans le chemin ou les paramètres d'URL.

    PostgreSQL ne l'accepte dans aucune chaîne : psycopg2 lève ValueError,
    que rien n'attrape (500). Il ne désigne jamais un espace, un fichier, un
    partage ou un membre.
    """
    def middleware(request):
        if '\x00' in request.path_info or any(
            '\x00' in k or '\x00' in v for k, vs in request.GET.lists() for v in vs
        ):
            return JsonResponse({'detail': 'Caractère interdit.'}, status=400)
        return get_response(request)
    return middleware
