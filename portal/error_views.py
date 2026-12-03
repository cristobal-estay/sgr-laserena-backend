"""Vistas de error 400/403/404/500 (plantillas propias del portal).

Bajo /api/ (Evaluación 4) responden en JSON con el formato de errores de la API.
"""
from django.shortcuts import render
from django.views.defaults import bad_request


def _es_api(request):
    return request.path.startswith("/api/")


def _json(codigo):
    from api.exceptions import respuesta_json

    return respuesta_json(codigo)


def error_400(request, exception=None):
    if _es_api(request):
        return _json(400)
    return bad_request(request, exception)


def error_403(request, exception=None):
    if _es_api(request):
        return _json(403)
    return render(request, "portal/403.html", status=403)


def error_404(request, exception=None):
    if _es_api(request):
        return _json(404)
    return render(request, "portal/404.html", status=404)


def error_500(request):
    if _es_api(request):
        return _json(500)
    return render(request, "portal/500.html", status=500)
