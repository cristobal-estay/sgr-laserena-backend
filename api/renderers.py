"""Renderer JSON que declara la codificación UTF-8.

JSON es UTF-8 por norma, pero algunos clientes (por ejemplo Windows
PowerShell 5.1 con Invoke-RestMethod) asumen otra codificación si la
cabecera no la indica, y muestran "histÃ³rico" en vez de "histórico".
"""
from rest_framework.renderers import JSONRenderer


class JSONUTF8Renderer(JSONRenderer):
    charset = "utf-8"
